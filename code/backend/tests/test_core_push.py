"""Cumplimiento (sin modo collector para usuarios) y "Pagar desde este cel" (push CoDi a SU celular registrado)."""
import itertools
import json

import pytest

from handlers import api, webhook, wiring
from tanda_core.pey_client import PeyError, PeyUnknownOutcome
from tanda_core.service import PUSH_UNKNOWN_COOLDOWN_SECONDS, TandaError, TandaService
from .conftest import SECRET, clabe_n, make_event
from .test_service import PHONES, build

APP = "app-secret-test"
T0 = 1_797_000_000


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def prod(repo, fake):
    """Servicio como en producción: allow_collector por defecto (False) y reloj controlable."""
    clock = Clock(T0)
    ids = (f"id{i:04d}" for i in itertools.count(1))
    svc = TandaService(repo, fake, clock=clock, id_factory=lambda: next(ids))
    wiring.set_service(svc, {"PEY_API_KEY": "k", "PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    yield svc, clock
    wiring.set_service(None, None)


def call(method, path, body=None, headers=None, ip="200.1.1.1"):
    r = api.lambda_handler({"httpMethod": method, "path": path, "headers": headers or {},
                            "body": json.dumps(body) if body is not None else None,
                            "requestContext": {"identity": {"sourceIp": ip}}})
    return r["statusCode"], json.loads(r["body"])


def hdr(tok):
    return {"x-member-id": tok["memberId"], "x-member-token": tok["memberToken"]}


def started_tanda(svc, fake, n=3, amount=100):
    st, body = call("POST", "/tandas", {"name": "Tanda Push", "contributionMxn": amount, "frequency": "weekly", "maxMembers": n})
    assert st == 201, body
    tid = body["id"]
    toks = []
    for i in range(n):
        st, tok = call("POST", f"/tandas/{tid}/members",
                       {"name": f"Persona {i} Apellido", "phone": PHONES[i] if i < 3 else f"55444444{i:02d}",
                        "clabe": clabe_n(i), "consent": True})
        assert st == 201, tok
        toks.append(tok)
    fake.bank_status = "ACTIVE"
    svc.sync_bank_accounts(tid)
    assert call("POST", f"/tandas/{tid}/start", {"startDate": "2026-12-20"}, hdr(toks[0]))[0] == 200
    return tid, toks


# ------------------------------------------------------------------ cumplimiento: sin collector
def test_api_rejects_collector_mode(prod):
    st, body = call("POST", "/tandas", {"name": "Tanda C", "contributionMxn": 100, "frequency": "weekly",
                                        "maxMembers": 3, "mode": "collector"})
    assert st == 400 and body["error"] == "mode_not_allowed"
    assert "CLABE" in body["message"]
    assert prod[0].repo.list_tandas(("open",)) == []


def test_api_default_mode_is_direct(prod):
    st, body = call("POST", "/tandas", {"name": "Tanda D", "contributionMxn": 100, "frequency": "weekly", "maxMembers": 3})
    assert st == 201
    assert call("GET", f"/tandas/{body['id']}")[1]["tanda"]["mode"] == "direct"
    st, body = call("POST", "/tandas", {"name": "Tanda E", "contributionMxn": 100, "frequency": "weekly", "maxMembers": 3, "mode": "direct"})
    assert st == 201
    st, body = call("POST", "/tandas", {"name": "Tanda F", "contributionMxn": 100, "frequency": "weekly", "maxMembers": 3, "mode": "otro"})
    assert st == 400 and body["error"] == "bad_mode"


def test_service_default_disallows_collector(repo, fake):
    svc = TandaService(repo, fake)
    assert svc.allow_collector is False
    with pytest.raises(TandaError) as e:
        svc.create_tanda(name="Tanda C", contribution_mxn=100, frequency="weekly", max_members=3, mode="collector")
    assert e.value.code == "mode_not_allowed" and e.value.http_status == 400
    # solo un True explícito lo habilita (no valores "truthy" que pudieran venir de configuración)
    assert TandaService(repo, fake, allow_collector="yes").allow_collector is False


def test_legacy_collector_tanda_cannot_charge_in_production(svc, fake):
    """Una tanda collector creada antes del cambio ya no genera cobros ni push si el servicio no lo permite."""
    t, ms, _ = build(svc, fake, mode="collector")
    svc.allow_collector = False
    for fn in (svc.create_charge, svc.send_push):
        with pytest.raises(TandaError) as e:
            fn(t.id, 1, ms[1].id)
        assert e.value.code == "mode_not_allowed"
    fake.calls.clear()
    assert svc.run_reminders(today=__import__("datetime").date(2026, 12, 20)) == []
    assert not [c for c in fake.calls if c[0] in ("qr", "push")]


def test_wiring_builds_service_without_collector(monkeypatch):
    import boto3
    monkeypatch.setenv("TABLE_NAME", "t")
    monkeypatch.setattr(boto3, "resource", lambda *a, **k: type("R", (), {"Table": lambda self, n: object()})())
    wiring.set_service(None, {"PEY_API_KEY": "", "PEY_WEBHOOK_SECRET": "", "APP_SECRET": ""})
    try:
        assert wiring.get_service().allow_collector is False
    finally:
        wiring.set_service(None, None)


# ------------------------------------------------------------------ push "Pagar desde este cel"
def test_push_goes_to_registered_phone_with_recipient_account(prod, fake):
    svc, _ = prod
    tid, toks = started_tanda(svc, fake)
    # aunque el cuerpo traiga otro número, se usa el registrado
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", {"phone": "5599999999", "phoneNumber": "5599999999"}, hdr(toks[1]))
    assert st == 200, body
    assert body == {"sent": True, "phoneLast4": PHONES[1][-4:], "amountMxn": 100.0, "expiresInSeconds": 600}
    push = [c for c in fake.calls if c[0] == "push"][-1]
    _, amount, phone, kw = push
    recipient = svc.repo.get_member(tid, toks[0]["memberId"])
    assert amount == 100.0 and phone == PHONES[1]
    assert kw["bank_account_id"] == recipient.bank_account_id
    assert kw["metadata"] == {"tandaId": tid, "round": 1, "memberId": toks[1]["memberId"], "slot": 2, "kind": "cuota"}
    assert len(kw["num_ref"]) == 7 and kw["expiration"] >= 360
    # evento público sin PII
    evs = call("GET", f"/tandas/{tid}/events")[1]
    ps = [e for e in evs if e["type"] == "push_sent"]
    assert ps and ps[-1]["data"] == {"round": 1, "slot": 2}
    dump = json.dumps(evs) + json.dumps(call("GET", f"/tandas/{tid}")[1])
    for p in PHONES:
        assert p not in dump


def test_push_requires_auth_and_validations(prod, fake):
    svc, _ = prod
    tid, toks = started_tanda(svc, fake)
    assert call("POST", f"/tandas/{tid}/rounds/1/push", None)[0] == 401
    assert call("POST", f"/tandas/{tid}/rounds/1/push", None, {"x-member-id": toks[1]["memberId"], "x-member-token": "v1.1.0.x"})[0] == 401
    # quien recibe no paga cuota
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[0]))
    assert st == 404 and body["error"] == "contribution_not_found"
    # ronda futura: aún no hay cuota
    assert call("POST", f"/tandas/{tid}/rounds/2/push", None, hdr(toks[1]))[1]["error"] == "contribution_not_found"
    # cuota ya pagada (por QR) -> 409 already_paid y sin push
    h, b = make_event(fake, tx_id="TXQ", amount=100.0, tanda_id=tid, rnd=1, member_id=toks[2]["memberId"])
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"
    fake.calls.clear()
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[2]))
    assert st == 409 and body["error"] == "already_paid"
    # ronda en disputa: ya no cobra
    assert call("POST", f"/tandas/{tid}/rounds/1/dispute", {"note": "x"}, hdr(toks[0]))[0] == 200
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))
    assert st == 409 and body["error"] == "round_not_collecting"
    assert not [c for c in fake.calls if c[0] == "push"]


def test_push_recipient_account_not_active(prod, fake):
    svc, _ = prod
    tid, toks = started_tanda(svc, fake)
    rec = svc.repo.get_member(tid, toks[0]["memberId"])
    rec.bank_status = "PENDING"
    svc.repo.put_member(rec)
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))
    assert st == 409 and body["error"] == "recipient_account_not_active"


def test_push_rate_limit_per_member(prod, fake):
    svc, _ = prod
    tid, toks = started_tanda(svc, fake)
    for _ in range(3):
        assert call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))[0] == 200
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))
    assert st == 429 and body["error"] == "rate_limited"
    # otro integrante no se ve afectado
    assert call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[2]))[0] == 200
    assert len([c for c in fake.calls if c[0] == "push"]) == 4


def test_push_unknown_outcome_never_retries_blindly(prod, fake, monkeypatch):
    svc, clock = prod
    tid, toks = started_tanda(svc, fake)
    tries = []

    def boom(*a, **k):
        tries.append(1)
        raise PeyUnknownOutcome("timeout")
    monkeypatch.setattr(fake, "create_push", boom)
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))
    assert st == 503 and body["error"] == "pey_unknown_outcome" and len(tries) == 1
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))
    assert st == 503 and body["error"] == "push_in_doubt" and body["retryAfterSeconds"] > 0
    assert len(tries) == 1  # no se volvió a llamar a Pey
    # el QR sigue disponible como alternativa
    assert call("POST", f"/tandas/{tid}/rounds/1/charge", None, hdr(toks[1]))[0] == 200
    clock.t += PUSH_UNKNOWN_COOLDOWN_SECONDS + 1
    monkeypatch.undo()
    assert call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))[0] == 200


def test_push_pey_rejection_maps_to_422(prod, fake, monkeypatch):
    svc, _ = prod
    tid, toks = started_tanda(svc, fake)

    def rej(*a, **k):
        raise PeyError(400, "INVALID_PHONE", "bad")
    monkeypatch.setattr(fake, "create_push", rej)
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))
    assert st == 422 and body["error"] == "pey_push_failed"
    assert PHONES[1] not in json.dumps(body)


def test_push_respects_qr_charge_in_doubt(prod, fake, monkeypatch):
    svc, _ = prod
    tid, toks = started_tanda(svc, fake)
    monkeypatch.setattr(fake, "create_qr", lambda *a, **k: (_ for _ in ()).throw(PeyUnknownOutcome("t")))
    assert call("POST", f"/tandas/{tid}/rounds/1/charge", None, hdr(toks[1]))[1]["error"] == "pey_unknown_outcome"
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))
    assert st == 503 and body["error"] == "charge_in_doubt"


def test_pn_webhook_credits_push_payment(prod, fake):
    """codi.pn.payment_received con la metadata de la push acredita igual que el QR (y vía el handler HTTP)."""
    svc, _ = prod
    tid, toks = started_tanda(svc, fake)
    assert call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))[0] == 200
    h, b = make_event(fake, tx_id="PNTX1", amount=100.0, tanda_id=tid, rnd=1, member_id=toks[1]["memberId"],
                      etype="codi.pn.payment_received", tracking="TRKPN1")
    res = webhook.lambda_handler({"headers": h, "body": b})
    assert res["statusCode"] == 200 and json.loads(res["body"])["status"] == "paid"
    led = call("GET", f"/tandas/{tid}")[1]
    c = [x for x in led["rounds"][0]["contributions"] if x["slot"] == 2][0]
    assert c["status"] == "paid" and c["trackingKey"] == "TRKPN1"
    # ya pagada: otra push -> 409
    st, body = call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))
    assert st == 409 and body["error"] == "already_paid"


def test_pn_webhook_with_push_payable_and_qr_on_record(prod, fake):
    """Si la cuota tiene un QR guardado pero se pagó por push, el amarre por payableId (solo API_CODI_QR) no la bloquea;
    un payableId de QR AJENO sí se rechaza."""
    svc, _ = prod
    tid, toks = started_tanda(svc, fake)
    mid = toks[1]["memberId"]
    assert call("POST", f"/tandas/{tid}/rounds/1/charge", None, hdr(toks[1]))[0] == 200
    h, b = make_event(fake, tx_id="PNTX2", amount=100.0, tanda_id=tid, rnd=1, member_id=mid, etype="codi.pn.payment_received")
    fake.transactions["PNTX2"]["payableType"] = "API_CODI_QR"
    fake.transactions["PNTX2"]["payableId"] = "qr-ajeno"
    assert svc.handle_webhook(h, b, SECRET)["status"] == "not_confirmed"
    h, b = make_event(fake, tx_id="PNTX3", amount=100.0, tanda_id=tid, rnd=1, member_id=mid, etype="codi.pn.payment_received")
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"


def test_push_logs_have_no_phone(prod, fake, capsys):
    svc, _ = prod
    tid, toks = started_tanda(svc, fake)
    capsys.readouterr()
    assert call("POST", f"/tandas/{tid}/rounds/1/push", None, hdr(toks[1]))[0] == 200
    out = capsys.readouterr().out
    assert "push_sent" in out
    for p in PHONES:
        assert p not in out
