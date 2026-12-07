"""Agente G: pruebas adversas de seguridad (webhooks, idempotencia, auth, IDOR, PII, cuerpos raros).

Corren en memoria y en DynamoDB (moto) vía el fixture `repo` de conftest. Ver docs/15-revision-seguridad.md.
"""
import base64
import hashlib
import hmac
import itertools
import json
import time

import pytest

from handlers import api, webhook, wiring
from orders_core.service import OrdersService, store_token
from tanda_core import security, webhooks
from tanda_core.models import CONTRIB_PAID, CONTRIB_PENDING
from tanda_core.pey_client import _path_id
from tanda_core.service import TandaError, TandaService
from tanda_core.webhooks import WebhookVerificationError

from .conftest import SECRET, clabe_n, make_event
from .test_service import PHONES, build

APP = "app-secret-test-g"
OTHER_SECRET = "whsec_" + base64.b64encode(b"otro-secreto-de-16-bytes").decode()
PAYER_CLABE = "646180157000000004"  # CLABE sintética del "pagador" que Pey manda en metadata.clabe


def signed(body: str, secret: str = SECRET, *, ts=None, msg_id="msg_g"):
    ts = int(time.time()) if ts is None else ts
    return {"webhook-id": msg_id, "webhook-timestamp": str(ts), "webhook-signature": webhooks.sign(secret, msg_id, ts, body)}


def with_body(b: str, **changes) -> str:
    d = json.loads(b)
    for k, v in changes.items():
        if k == "ext":
            d["metadata"]["externalMetadata"] = v
        elif k == "payer_clabe":
            d["metadata"]["clabe"] = v
        else:
            d[k] = v
    return json.dumps(d)


@pytest.fixture
def wired(svc, fake):
    wiring.set_service(svc, {"PEY_API_KEY": "k", "PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    ids = (f"ord{i}" for i in itertools.count(1))
    wiring.set_orders(OrdersService(svc.repo, fake, id_factory=lambda: next(ids), sleep=lambda s: None))
    yield svc
    wiring.set_service(None, None)
    wiring.set_orders(None)


def http(method, path, body=None, headers=None, raw=None, ip="200.9.9.9"):
    ev = {"httpMethod": method, "path": path, "headers": headers or {},
          "body": raw if raw is not None else (json.dumps(body) if body is not None else None),
          "requestContext": {"identity": {"sourceIp": ip}, "requestId": "g"}}
    r = api.lambda_handler(ev)
    return r["statusCode"], json.loads(r["body"]) if r.get("body") else {}


def hook(headers, body):
    r = webhook.lambda_handler({"headers": headers, "body": body})
    return r["statusCode"], json.loads(r["body"])


# ------------------------------------------------------------------ firma / replay
def test_replay_same_webhook_credits_once(svc, fake):
    t, ms, _ = build(svc, fake)
    h, b = make_event(fake, tx_id="TXR", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"
    for _ in range(3):
        assert svc.handle_webhook(h, b, SECRET)["status"] == "duplicate"
    paid_events = [e for e in svc.repo.list_events(t.id) if e.type == "contribution_paid"]
    assert len(paid_events) == 1


@pytest.mark.parametrize("attack", ["other_secret", "body_modified", "old_ts", "future_ts", "no_headers",
                                    "v2_scheme", "truncated_sig", "empty_sig"])
def test_bad_signatures_rejected(svc, fake, attack):
    t, ms, _ = build(svc, fake)
    _, b = make_event(fake, tx_id="TXS", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    now = int(time.time())
    h, body = signed(b), b
    if attack == "other_secret":
        h = signed(b, OTHER_SECRET)
    elif attack == "body_modified":
        body = with_body(b, amount=1.0)  # firmado el original, se manda otro monto
    elif attack == "old_ts":
        h = signed(b, ts=now - webhooks.TOLERANCE_SECONDS - 5)
    elif attack == "future_ts":
        h = signed(b, ts=now + webhooks.TOLERANCE_SECONDS + 5)
    elif attack == "no_headers":
        h = {}
    elif attack == "v2_scheme":
        h["webhook-signature"] = h["webhook-signature"].replace("v1,", "v2,")
    elif attack == "truncated_sig":
        h["webhook-signature"] = h["webhook-signature"][:-4]
    elif attack == "empty_sig":
        h["webhook-signature"] = "v1,"
    with pytest.raises(WebhookVerificationError):
        svc.handle_webhook(h, body, SECRET)
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status == CONTRIB_PENDING


def test_one_valid_signature_among_several_is_accepted(svc, fake):
    t, ms, _ = build(svc, fake)
    h, b = make_event(fake, tx_id="TXM", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    h["webhook-signature"] = "v1,AAAA " + h["webhook-signature"]  # rotación de secretos en Pey
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"


def test_empty_or_placeholder_webhook_secret_is_never_accepted():
    """Hallazgo G-1: con secreto vacío la llave HMAC era b"" y cualquiera podía firmar."""
    body = json.dumps({"type": "codi.qr.payment_received"})
    ts = int(time.time())
    sig = "v1," + base64.b64encode(hmac.new(b"", f"m.{ts}.".encode() + body.encode(), hashlib.sha256).digest()).decode()
    with pytest.raises(WebhookVerificationError):
        webhooks.verify("", {"webhook-id": "m", "webhook-timestamp": str(ts), "webhook-signature": sig}, body)
    for placeholder in ("CAMBIAR", "whsec_...", "whsec_"):
        with pytest.raises(WebhookVerificationError):
            webhooks.verify(placeholder, signed(body, "whsec_" + base64.b64encode(b"x" * 24).decode()), body)


def test_placeholder_secrets_from_env_fail_closed(monkeypatch, capsys):
    """Hallazgo G-1: el CDK siembra "CAMBIAR" (público en el repo). El loader debe tratarlo como no configurado."""
    monkeypatch.delenv("PEY_SECRET_ARN", raising=False)
    monkeypatch.setenv("APP_SECRET", "CAMBIAR")
    monkeypatch.setenv("PEY_WEBHOOK_SECRET", "CAMBIAR")
    monkeypatch.setenv("PEY_API_KEY", "CAMBIAR")
    wiring.set_service(None, None)
    try:
        sec = wiring.get_secrets()
        assert sec["APP_SECRET"] == "" and sec["PEY_WEBHOOK_SECRET"] == "" and sec["PEY_API_KEY"] == ""
        out = capsys.readouterr().out
        assert "secret_not_configured" in out and "CAMBIAR" not in out
    finally:
        wiring.set_service(None, None)
    good_app = "x" * 40
    good_wh = "whsec_" + base64.b64encode(b"k" * 24).decode()
    monkeypatch.setenv("APP_SECRET", good_app)
    monkeypatch.setenv("PEY_WEBHOOK_SECRET", good_wh)
    try:
        sec = wiring.get_secrets()
        assert sec["APP_SECRET"] == good_app and sec["PEY_WEBHOOK_SECRET"] == good_wh
    finally:
        wiring.set_service(None, None)


def test_placeholder_app_secret_cannot_mint_or_accept_tokens(svc, fake):
    """Con APP_SECRET de marcador, nadie (ni un atacante que lo lee del repo) obtiene ni falsifica tokens."""
    t, ms, _ = build(svc, fake, mode="collector")
    forged_sig = hmac.new(b"CAMBIAR", f"member-token|v1|{t.id}|{ms[1].id}|{2 ** 40}|0".encode(), hashlib.sha256).hexdigest()
    forged = f"v1.{2 ** 40}.0.{forged_sig}"
    wiring.set_service(svc, {"PEY_API_KEY": "k", "PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": "CAMBIAR"})
    try:
        code, body = http("POST", f"/tandas/{t.id}/rounds/1/charge", headers={"x-member-id": ms[1].id, "x-member-token": forged})
        assert code == 503 and body["error"] == "server_misconfigured"
        code, body = http("POST", "/orders", {"amountMxn": 1, "reference": "R1"},
                          headers={"x-store-id": "tienda1", "x-store-token": store_token("CAMBIAR", "tienda1")})
        assert code == 503 and body["error"] == "server_misconfigured"
        assert http("GET", f"/tandas/{t.id}")[0] == 200  # lo público sigue funcionando
    finally:
        wiring.set_service(None, None)
    with pytest.raises(ValueError):
        security.make_member_token("CAMBIAR", t.id, ms[1].id, now=0)
    assert not security.check_member_token("CAMBIAR", t.id, ms[1].id, forged, now=0, current_gen=0).ok


# ------------------------------------------------------------- montos / transacciones
def test_amount_mismatch_never_credits_and_retries_do_not_duplicate_events(svc, fake):
    t, ms, _ = build(svc, fake)
    h, b = make_event(fake, tx_id="TXMM", amount=99.99, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    for _ in range(3):  # Pey reintenta el mismo webhook
        assert svc.handle_webhook(h, b, SECRET)["status"] in ("mismatch", "duplicate")
    c = svc.repo.get_contribution(t.id, 1, ms[1].id)
    assert c.status != CONTRIB_PAID
    assert len([e for e in svc.repo.list_events(t.id) if e.type == "payment_mismatch"]) == 1
    # después llega el pago correcto (otra transacción): ahora sí se acredita
    h2, b2 = make_event(fake, tx_id="TXOK", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    assert svc.handle_webhook(h2, b2, SECRET)["status"] == "paid"


def test_same_transaction_cannot_pay_two_contributions(svc, fake):
    t, ms, _ = build(svc, fake)
    h, b = make_event(fake, tx_id="TXDUP", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"
    b2 = with_body(b, ext={"tandaId": t.id, "round": "1", "memberId": ms[2].id})
    assert svc.handle_webhook(signed(b2, msg_id="msg_other"), b2, SECRET)["status"] == "duplicate_other"
    assert svc.repo.get_contribution(t.id, 1, ms[2].id).status == CONTRIB_PENDING


def test_same_transaction_cannot_pay_tanda_and_order(wired, fake):
    t, ms, _ = build(wired, fake)
    h, b = make_event(fake, tx_id="TXBOTH", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    assert hook(h, b) == (200, {"status": "paid", "transactionId": "TXBOTH", "round": 1, "webhookId": "msg_TXBOTH"})
    o = wiring.get_orders().create_order("tienda1", 100, "WC-1")
    b2 = with_body(b, ext={"orderId": o["orderId"], "storeId": "tienda1"})
    code, res = hook(signed(b2, msg_id="msg_o"), b2)
    assert code == 200 and res["status"] != "paid"
    assert wiring.get_orders().get_order("tienda1", o["orderId"], reconcile=False)["status"] == "pending"


@pytest.mark.parametrize("api_tx", [{"status": "PENDING"}, {"amount": 10.0}, {"status": "paid ", "amount": 100.0}])
def test_transaction_not_paid_or_other_amount_in_api(svc, fake, api_tx):
    t, ms, _ = build(svc, fake)
    h, b = make_event(fake, tx_id="TXAPI", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    fake.transactions["TXAPI"].update(api_tx)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "not_confirmed"
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status == CONTRIB_PENDING


def test_transaction_metadata_must_match_contribution(svc, fake):
    """Hallazgo G-3 (defensa en profundidad): un tx real PAGADO de OTRA cuota no se acredita aquí aunque el webhook
    (firmado con un whsec filtrado) diga lo contrario."""
    t, ms, _ = build(svc, fake)
    h, b = make_event(fake, tx_id="TXBIND", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    fake.transactions["TXBIND"]["metadata"] = {"externalMetadata": {"tandaId": t.id, "round": "1", "memberId": ms[2].id}}
    assert svc.handle_webhook(h, b, SECRET)["status"] == "not_confirmed"
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status == CONTRIB_PENDING
    # el mismo tx, con metadata coherente en la API, sí se acredita a quien corresponde
    b2 = with_body(b, ext={"tandaId": t.id, "round": "1", "memberId": ms[2].id})
    assert svc.handle_webhook(signed(b2, msg_id="msg_b2"), b2, SECRET)["status"] == "paid"


def test_order_transaction_metadata_must_match_order(repo, fake):
    s = OrdersService(repo, fake, id_factory=iter(["oA", "oB"]).__next__, sleep=lambda x: None)
    a = s.create_order("tienda1", 250, "A")
    s.create_order("tienda2", 250, "B")
    h, b = make_event(fake, tx_id="TXO", amount=250.0, tanda_id="x", rnd=1, member_id="m")
    fake.transactions["TXO"]["metadata"] = {"externalMetadata": {"orderId": "oB", "storeId": "tienda2"}}
    b = with_body(b, ext={"orderId": a["orderId"]})
    assert s.handle_webhook(signed(b), b, SECRET)["status"] == "not_confirmed"
    assert s.get_order("tienda1", "oA", reconcile=False)["status"] == "pending"


def test_without_pey_client_payments_are_not_credited(svc, fake):
    """Hallazgo G-4: sin PEY_API_KEY (pey=None) el webhook solo NO basta: fail-closed."""
    t, ms, _ = build(svc, fake, mode="collector")
    blind = TandaService(svc.repo, None)
    h, b = make_event(fake, tx_id="TXNP", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    assert blind.handle_webhook(h, b, SECRET)["status"] == "not_confirmed"
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status == CONTRIB_PENDING


@pytest.mark.parametrize("ext", [
    {"tandaId": "no-existe", "round": "1", "memberId": "x"},
    {"tandaId": "../../etc", "round": "1", "memberId": "x"},
    {"tandaId": "T", "round": "abc", "memberId": "M"},
    {"tandaId": "T", "round": "99", "memberId": "M"},
    {"tandaId": "T", "round": "1", "memberId": "M#CONTRIB"},
    {"tandaId": "T", "round": "1"},
    {},
])
def test_metadata_pointing_elsewhere_is_unmatched(svc, fake, ext):
    t, ms, _ = build(svc, fake)
    ext = {k: (t.id if v == "T" else ms[1].id if v == "M" else v) for k, v in ext.items()}
    h, b = make_event(fake, tx_id="TXE", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    b = with_body(b, ext=ext)
    assert svc.handle_webhook(signed(b), b, SECRET)["status"] == "unmatched"
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status == CONTRIB_PENDING


def test_recipient_has_no_contribution_to_pay(svc, fake):
    t, ms, _ = build(svc, fake)  # ms[0] recibe la ronda 1
    h, b = make_event(fake, tx_id="TXREC", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[0].id)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "unmatched"


def test_late_payment_after_qr_expiry_is_recorded_as_late(svc, fake):
    t, ms, _ = build(svc, fake)
    late = int(time.mktime((2027, 3, 1, 12, 0, 0, 0, 0, -1)))
    h, b = make_event(fake, tx_id="TXLATE", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id, date_paid=late)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"
    c = svc.repo.get_contribution(t.id, 1, ms[1].id)
    assert c.status == CONTRIB_PAID and c.paid_on_time is False


# ---------------------------------------------------------------- ruteo del webhook
def test_tanda_named_orderid_is_not_misrouted(wired, fake):
    """Hallazgo G-2: el ruteo buscaba b"orderId" en el cuerpo crudo; el concepto lleva el nombre de la tanda."""
    t = wired.create_tanda(name="orderId club", contribution_mxn=100, frequency="weekly", max_members=3, mode="collector")
    ms = [wired.add_member(t.id, name=f"Persona {i}", phone=PHONES[i], clabe=None, consent=True) for i in range(3)]
    from datetime import date
    wired.start_tanda(t.id, start_date=date.fromtimestamp(time.time()), allow_pending_accounts=True)
    h, b = make_event(fake, tx_id="TXN", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    b = with_body(b, concept=f"Tanda {t.name}")
    code, res = hook(signed(b), b)
    assert code == 200 and res["status"] == "paid"


def test_injected_orderid_cannot_hijack_order(wired, fake):
    """Un webhook de tanda con orderId inyectado (p.ej. en otro campo) no toca órdenes."""
    t, ms, _ = build(wired, fake)
    o = wiring.get_orders().create_order("tienda1", 100, "WC-9")
    h, b = make_event(fake, tx_id="TXINJ", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    b = with_body(b, concept=f"orderId {o['orderId']}", description=json.dumps({"orderId": o["orderId"]}))
    code, res = hook(signed(b), b)
    assert code == 200 and res["status"] == "paid"
    assert wiring.get_orders().get_order("tienda1", o["orderId"], reconcile=False)["status"] == "pending"


# ------------------------------------------------------------------ auth / IDOR
def _join_three(tag="A"):
    tid = http("POST", "/tandas", {"name": f"Tanda {tag}", "contributionMxn": 100, "frequency": "weekly",
                                   "maxMembers": 3, "mode": "collector"})[1]["id"]
    toks = [http("POST", f"/tandas/{tid}/members", {"name": f"Persona {tag}{i}", "phone": f"55{ord(tag):02d}0000{i:02d}",
                                                    "consent": True})[1] for i in range(3)]
    return tid, toks


def H(tok, mid=None):
    return {"x-member-id": mid or tok["memberId"], "x-member-token": tok["memberToken"]}


def test_member_token_idor_across_tandas_and_members(wired, fake):
    ta, A = _join_three("A")
    tb, B = _join_three("B")
    from datetime import date
    today = date.fromtimestamp(time.time()).isoformat()
    assert http("POST", f"/tandas/{ta}/start", {"startDate": today, "allowPendingAccounts": True}, H(A[0]))[0] == 200
    assert http("POST", f"/tandas/{tb}/start", {"startDate": today, "allowPendingAccounts": True}, H(B[0]))[0] == 200
    # token de la tanda A usado en la tanda B (con el memberId de A o de B)
    assert http("POST", f"/tandas/{tb}/rounds/1/charge", None, H(A[1]))[0] == 401
    assert http("POST", f"/tandas/{tb}/rounds/1/charge", None, H(A[1], B[1]["memberId"]))[0] == 401
    # token de un miembro usado con el id de otro miembro de la misma tanda
    assert http("POST", f"/tandas/{ta}/rounds/1/charge", None, H(A[1], A[2]["memberId"]))[0] == 401
    # confirmar / disputar: solo quien recibe (A[0] en la ronda 1)
    code, body = http("POST", f"/tandas/{ta}/rounds/1/confirm", None, H(A[1]))
    assert code == 403 and body["error"] == "not_recipient"
    assert http("POST", f"/tandas/{ta}/rounds/1/dispute", {"note": "x"}, H(A[2]))[0] == 403
    # rotar el token de otro
    assert http("POST", f"/tandas/{ta}/members/{A[2]['memberId']}/token", None, H(A[1]))[0] == 401


def test_orders_idor_other_store(wired, fake):
    h1 = {"x-store-id": "tienda1", "x-store-token": store_token(APP, "tienda1")}
    h2 = {"x-store-id": "tienda2", "x-store-token": store_token(APP, "tienda2")}
    code, o = http("POST", "/orders", {"amountMxn": 10, "reference": "WC-1"}, h1)
    assert code == 201
    assert http("GET", f"/orders/{o['orderId']}", headers=h2)[0] == 404
    assert http("GET", f"/orders/{o['orderId']}", headers={**h2, "x-store-id": "tienda1"})[0] == 401
    assert all(x["orderId"] != o["orderId"] for x in http("GET", "/orders", headers=h2)[1]["orders"])
    # misma referencia en otra tienda: orden distinta, no reutiliza la de tienda1
    code, o2 = http("POST", "/orders", {"amountMxn": 10, "reference": "WC-1"}, h2)
    assert code == 201 and o2["orderId"] != o["orderId"]


def test_auth_bruteforce_is_rate_limited(wired, fake):
    tid, toks = _join_three("C")
    codes = [http("POST", f"/tandas/{tid}/rounds/1/charge", None,
                  {"x-member-id": toks[1]["memberId"], "x-member-token": f"v1.9999999999.0.{i:064x}"})[0] for i in range(15)]
    assert 429 in codes and codes[0] == 401


# ------------------------------------------------------------------ cuerpos raros
def test_weird_and_huge_bodies(wired, fake):
    assert http("POST", "/tandas", raw="x" * 20000)[0] == 413
    code, body = http("POST", "/tandas", raw="[" * 8000 + "]" * 8000)
    assert code == 400 and body["error"] == "bad_json"
    assert http("POST", "/tandas", raw='{"name": NaN}')[0] == 400
    assert http("POST", "/tandas", raw="\"texto\"")[0] == 400
    assert http("POST", "/tandas", raw="\udcff")[0] in (400,)
    # webhooks: enorme, no-JSON firmado, arreglo firmado, JSON profundo firmado
    big = "{" + " " * (300 * 1024) + "}"
    assert hook(signed(big), big)[0] == 413
    assert hook(signed("no json"), "no json")[0] == 400
    assert hook(signed("[1,2]"), "[1,2]") == (200, {"status": "ignored", "reason": "cuerpo no es objeto", "webhookId": "msg_g"})
    deep = "[" * 5000 + "]" * 5000
    assert hook(signed(deep), deep)[0] in (200, 400)


@pytest.mark.parametrize("path", ["/tandas/..", "/tandas/../orders", "/tandas/%2e%2e", "/tandas/a/b/c",
                                  "/tandas/" + "a" * 65, "/orders/../../x"])
def test_path_traversal_ids(wired, path):
    code, _ = http("GET", path, headers={"x-store-id": "tienda1", "x-store-token": store_token(APP, "tienda1")})
    assert code in (401, 404)


@pytest.mark.parametrize("bad", ["", ".", "..", None])
def test_pey_client_rejects_dot_segments(bad):
    with pytest.raises(ValueError):
        _path_id(bad)
    assert _path_id("a/../b") == "a%2F..%2Fb"


# ---------------------------------------------------------------------- PII
def test_public_views_and_logs_leak_no_pii(wired, fake, capsys):
    t, ms, _ = build(wired, fake)
    h, b = make_event(fake, tx_id="TXPII", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    b = with_body(b, payer_clabe=PAYER_CLABE)
    assert hook(signed(b), b)[1]["status"] == "paid"
    tok = wired.issue_member_token(t.id, ms[1].id, APP)["memberToken"]
    code, ledger = http("GET", f"/tandas/{t.id}")
    code2, events = http("GET", f"/tandas/{t.id}/events")
    assert code == code2 == 200
    public = json.dumps(ledger) + json.dumps(events)
    secrets_ = [*PHONES, PAYER_CLABE, tok, APP, SECRET, *[clabe_n(i) for i in range(3)], *[m.id for m in ms],
                *[m.bank_account_id for m in ms], "Apellido"]
    for s in secrets_:
        assert s not in public, s
    logs = capsys.readouterr().out
    for s in [*PHONES, PAYER_CLABE, tok, APP, SECRET, *[clabe_n(i) for i in range(3)]]:
        assert s not in logs, s


def test_error_responses_do_not_echo_input(wired):
    code, body = http("POST", "/tandas", {"name": "<script>alert(1)</script>", "contributionMxn": 1,
                                          "frequency": "weekly", "maxMembers": 3})
    assert code == 400 and "<script>" not in json.dumps(body)
    tid = http("POST", "/tandas", {"name": "Tanda X", "contributionMxn": 1, "frequency": "weekly", "maxMembers": 3,
                                   "mode": "collector"})[1]["id"]
    code, body = http("POST", f"/tandas/{tid}/members", {"name": "Ana", "phone": "55123456789", "consent": True})
    assert code == 400 and "55123456789" not in json.dumps(body)


def test_tanda_service_errors_are_tandaerror(svc, fake):
    t, ms, _ = build(svc, fake)
    with pytest.raises(TandaError) as e:
        svc.confirm_receipt(t.id, 1, ms[1].id)
    assert e.value.code == "not_recipient"
