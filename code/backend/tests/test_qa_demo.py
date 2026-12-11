"""QA adversario previo a la grabación de la demo (11 dic 2026): cuenta de la API key, recordatorios con QR vigente,
datePaid en milisegundos y firmas de webhook con bytes no ASCII."""
import itertools
import json
import time
from datetime import date, datetime

import pytest

from handlers import webhook, wiring
from tanda_core import peyfields as pf
from tanda_core import webhooks
from tanda_core.service import CHARGE_EXPIRATION_SECONDS, MX_TZ, TandaService
from .conftest import SECRET, clabe_n, make_event
from .test_service import PHONES

KEY_CLABE = clabe_n(77)
T0 = int(datetime(2026, 12, 20, 12, tzinfo=MX_TZ).timestamp())


def _svc(repo, fake, now, clabes=(KEY_CLABE,)):
    ids = (f"id{i:04d}" for i in itertools.count(1))
    return TandaService(repo, fake, clock=lambda: now["t"], id_factory=lambda: next(ids), api_key_account_clabes=clabes)


def _started(svc, fake, clabes):
    t = svc.create_tanda(name="Tanda Demo", contribution_mxn=1, frequency="weekly", max_members=3)
    ms = [svc.add_member(t.id, name=f"Persona {i} Apellido", phone=PHONES[i], clabe=c, consent=True)
          for i, c in enumerate(clabes)]
    svc.start_tanda(t.id, start_date=date(2026, 12, 20), allow_pending_accounts=True)
    return t, ms


def _pay(svc, fake, t, rnd, m, tx):
    c = svc.repo.get_contribution(t.id, rnd, m.id)
    h, b = make_event(fake, tx_id=tx, amount=1, tanda_id=t.id, rnd=rnd, member_id=m.id)
    if c.qr_id:
        fake.transactions[tx].update({"payableType": "API_CODI_QR", "payableId": c.qr_id})
    return svc.handle_webhook(h, b, SECRET)


def test_clabe_de_la_api_key_con_espacios_o_guiones_se_reconoce(repo, fake):
    spaced = " ".join(KEY_CLABE[i:i + 3] for i in range(0, 18, 3))
    dashed = KEY_CLABE[:3] + "-" + KEY_CLABE[3:]
    svc = _svc(repo, fake, {"t": T0}, clabes=[spaced, "012180015826225710"])  # la 2a: dígito verificador malo
    assert svc.api_key_account_clabes == frozenset({KEY_CLABE})
    t = svc.create_tanda(name="Tanda Demo", contribution_mxn=1, frequency="weekly", max_members=3)
    m = svc.add_member(t.id, name="Ana Pérez", phone=PHONES[0], clabe=dashed, consent=True)
    assert m.bank_status == "ACTIVE" and m.bank_account_id is None
    assert not [c for c in fake.calls if c[0] == "register"]


def test_wiring_lee_clabes_con_espacios(monkeypatch):
    import boto3
    monkeypatch.setenv("TABLE_NAME", "t")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("API_KEY_ACCOUNT_CLABES", f" {KEY_CLABE[:6]} {KEY_CLABE[6:]} , ,x")
    monkeypatch.setattr(boto3, "resource", lambda *a, **k: type("R", (), {"Table": lambda self, n: object()})())
    wiring.set_service(None, {"PEY_API_KEY": "", "PEY_WEBHOOK_SECRET": "", "APP_SECRET": ""})
    try:
        assert wiring.get_service().api_key_account_clabes == frozenset({KEY_CLABE})
    finally:
        wiring.set_service(None, None)


def test_cuenta_api_key_recibe_en_ronda_2_push_recordatorio_y_sync(repo, fake):
    """El de la API key recibe en una ronda que no es la primera y comparte CLABE con otro integrante."""
    now = {"t": T0}
    svc = _svc(repo, fake, now)
    t, ms = _started(svc, fake, [clabe_n(1), KEY_CLABE, KEY_CLABE])
    assert [m.bank_status for m in ms] == ["PENDING", "ACTIVE", "ACTIVE"]
    # ronda 1: recibe el lugar 1 (PENDING) -> no se puede cobrar todavía
    with pytest.raises(Exception) as ei:
        svc.create_charge(t.id, 1, ms[1].id, generate_image=False)
    assert getattr(ei.value, "code", "") == "recipient_account_not_active"
    # sondeo: solo consulta la cuenta registrada, nunca la de la API key (no tiene id)
    fake.calls.clear()
    assert svc.sync_bank_accounts() == 1
    assert [c for c in fake.calls if c[0] == "get_bank"] == [("get_bank", ms[0].bank_account_id)]
    # webhook bank.account.updated de otra cuenta no toca a los de la API key
    body = json.dumps({"type": "bank.account.updated", "bankAccountId": "OTRA", "codiStatus": "ACTIVE"})
    ts = int(time.time())
    h = {"webhook-id": "msg_bank", "webhook-timestamp": str(ts), "webhook-signature": webhooks.sign(SECRET, "msg_bank", ts, body)}
    assert svc.handle_webhook(h, body, SECRET)["synced"] == 0
    assert svc.repo.get_member(t.id, ms[1].id).bank_status == "ACTIVE"
    for i, m in enumerate(ms[1:]):
        svc.create_charge(t.id, 1, m.id, generate_image=False)
        assert _pay(svc, fake, t, 1, m, f"TX1{i}")["status"] == "paid"
    svc.confirm_receipt(t.id, 1, ms[0].id)
    # ronda 2: recibe el lugar 2 (cuenta de la API key): QR, push y recordatorio salen sin bankAccountId
    fake.calls.clear()
    svc.create_charge(t.id, 2, ms[0].id, generate_image=False)
    svc.send_push(t.id, 2, ms[2].id)
    now["t"] += 7 * 86400
    sent = svc.run_reminders(today=date(2026, 12, 27))
    assert [s["slot"] for s in sent] == [1, 3]  # el QR del lugar 1 ya expiró; la push del 3 también
    for c in fake.calls:
        if c[0] in ("qr", "push"):
            assert c[-1]["bank_account_id"] is None
    assert _pay(svc, fake, t, 2, ms[0], "TX20")["status"] == "paid"
    assert _pay(svc, fake, t, 2, ms[2], "TX22")["status"] == "paid"
    assert svc.confirm_receipt(t.id, 2, ms[1].id).status == "closed"
    led = json.dumps(svc.public_ledger(t.id)) + json.dumps(svc.public_events(t.id))
    assert KEY_CLABE not in led and KEY_CLABE[-4:] not in led and PHONES[1] not in led


def test_recordatorio_no_manda_push_si_hay_qr_vigente(repo, fake):
    """Doble cobro: la persona está pagando el QR y el recordatorio le mandaba además una push de cobro."""
    now = {"t": T0}
    svc = _svc(repo, fake, now)
    t, ms = _started(svc, fake, [KEY_CLABE, clabe_n(1), clabe_n(2)])
    svc.create_charge(t.id, 1, ms[1].id, generate_image=False)
    fake.calls.clear()
    sent = svc.run_reminders(today=date(2026, 12, 20))
    assert [s["slot"] for s in sent] == [3]
    now["t"] += CHARGE_EXPIRATION_SECONDS + 1  # el QR expiró: ya se le puede recordar
    assert [s["slot"] for s in svc.run_reminders(today=date(2026, 12, 20))] == [2]


def test_date_paid_en_milisegundos_se_normaliza(repo, fake):
    assert pf.tx_date_paid({"datePaid": 1797789600}) == 1797789600
    assert pf.tx_date_paid({"datePaid": 1797789600123}) == 1797789600
    assert pf.tx_date_paid({"datePaid": float("inf")}) is None
    now = {"t": T0}
    svc = _svc(repo, fake, now)
    t, ms = _started(svc, fake, [KEY_CLABE, clabe_n(1), clabe_n(2)])
    svc.create_charge(t.id, 1, ms[1].id, generate_image=False)
    c = svc.repo.get_contribution(t.id, 1, ms[1].id)
    h, b = make_event(fake, tx_id="TXMS", amount=1, tanda_id=t.id, rnd=1, member_id=ms[1].id, date_paid=T0)
    fake.transactions["TXMS"].update({"datePaid": T0 * 1000, "payableType": "API_CODI_QR", "payableId": c.qr_id})
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"
    c = svc.repo.get_contribution(t.id, 1, ms[1].id)
    assert c.paid_at == T0 and c.paid_on_time is True


@pytest.mark.parametrize("sig", ["v1,ñ", "v1,\udcff", "v1,🙂 v1,abc"])
def test_firma_no_ascii_es_401_no_500(sig):
    ts = int(time.time())
    with pytest.raises(webhooks.WebhookVerificationError):
        webhooks.verify(SECRET, {"webhook-id": "x", "webhook-timestamp": str(ts), "webhook-signature": sig}, b"{}")
    wiring.set_service(TandaService(None, None), {"PEY_WEBHOOK_SECRET": SECRET})
    try:
        r = webhook.lambda_handler({"body": "{}", "headers": {"webhook-id": "x", "webhook-timestamp": str(ts),
                                                               "webhook-signature": sig}})
        assert r["statusCode"] == 401
    finally:
        wiring.set_service(None, None)
