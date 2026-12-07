"""Carreras e idempotencia de webhooks/confirmaciones, y manejo de errores de Pey."""
import json
import time

import pytest

from handlers import api, webhook, wiring
from tanda_core import webhooks
from tanda_core.pey_client import PeyError, PeyUnknownOutcome
from tanda_core.service import CONTRIB_PAID, TandaError, UNKNOWN_OUTCOME_COOLDOWN_SECONDS
from tanda_core.webhooks import WebhookVerificationError
from .conftest import SECRET, make_event
from .test_service import build

APP = "app-secret-test"


def ev(fake, t, m, tx, amount=100.0, rnd=1):
    return make_event(fake, tx_id=tx, amount=amount, tanda_id=t.id, rnd=rnd, member_id=m.id)


def events_of(svc, t, kind):
    return [e for e in svc.public_events(t.id) if e["type"] == kind]


def test_same_webhook_repeated_many_times(svc, fake):
    t, ms, _ = build(svc, fake)
    h, b = ev(fake, t, ms[1], "TX1")
    results = [svc.handle_webhook(h, b, SECRET)["status"] for _ in range(5)]
    assert results == ["paid"] + ["duplicate"] * 4
    assert len(events_of(svc, t, "contribution_paid")) == 1


def test_same_transaction_cannot_pay_two_contributions(svc, fake):
    t, ms, _ = build(svc, fake)
    assert svc.handle_webhook(*ev(fake, t, ms[1], "TXS"), SECRET)["status"] == "paid"
    h, b = ev(fake, t, ms[2], "TXS")  # mismo transactionId, otra cuota (metadata alterada antes de firmar)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "duplicate_other"
    assert svc.repo.get_contribution(t.id, 1, ms[2].id).status == "pending"


class StaleRead:
    """Envuelve el repo: la PRIMERA lectura de la contribución devuelve una foto vieja (simula que dos Lambdas
    leyeron 'pending' a la vez). Las escrituras condicionales deben resolver la carrera."""

    def __init__(self, repo, snapshot):
        self._repo, self._snap, self._used = repo, snapshot, False

    def get_contribution(self, tid, n, mid):
        if not self._used and (tid, n, mid) == (self._snap.tanda_id, self._snap.round, self._snap.member_id):
            self._used = True
            return self._snap
        return self._repo.get_contribution(tid, n, mid)

    def __getattr__(self, name):
        return getattr(self._repo, name)


def test_two_concurrent_webhooks_same_contribution_different_tx(svc, fake):
    """La persona pagó dos veces (dos tx distintas) y los webhooks llegan a la vez: solo una acredita."""
    t, ms, _ = build(svc, fake)
    stale = svc.repo.get_contribution(t.id, 1, ms[1].id)
    assert svc.handle_webhook(*ev(fake, t, ms[1], "TXA"), SECRET)["status"] == "paid"
    real = svc.repo
    svc.repo = StaleRead(real, stale)
    try:
        res = svc.handle_webhook(*ev(fake, t, ms[1], "TXB"), SECRET)
    finally:
        svc.repo = real
    assert res["status"] == "double_payment"
    c = real.get_contribution(t.id, 1, ms[1].id)
    assert c.status == CONTRIB_PAID and c.transaction_id == "TXA"
    assert len(events_of(svc, t, "contribution_paid")) == 1 and len(events_of(svc, t, "double_payment")) == 1
    # reintento del mismo webhook de TXB: no duplica el evento
    assert svc.handle_webhook(*ev(fake, t, ms[1], "TXB"), SECRET)["status"] in ("double_payment", "duplicate_other")
    assert len(events_of(svc, t, "double_payment")) == 1


def test_two_concurrent_webhooks_same_tx(svc, fake):
    """Pey entrega el mismo pago dos veces en paralelo (webhook-id distinto): la segunda es duplicado."""
    t, ms, _ = build(svc, fake)
    stale = svc.repo.get_contribution(t.id, 1, ms[1].id)
    h, b = ev(fake, t, ms[1], "TXC")
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"
    real = svc.repo
    svc.repo = StaleRead(real, stale)
    ts = int(time.time())
    h2 = {"webhook-id": "otro-id", "webhook-timestamp": str(ts), "webhook-signature": webhooks.sign(SECRET, "otro-id", ts, b)}
    try:
        assert svc.handle_webhook(h2, b, SECRET)["status"] == "duplicate"
    finally:
        svc.repo = real
    assert len(events_of(svc, t, "contribution_paid")) == 1


def test_round_funded_only_once_under_race(svc, fake):
    t, ms, _ = build(svc, fake)
    svc.handle_webhook(*ev(fake, t, ms[1], "TX1"), SECRET)
    svc.handle_webhook(*ev(fake, t, ms[2], "TX2"), SECRET)
    assert svc.repo.get_round(t.id, 1).status == "funded"
    svc._maybe_fund_round(t.id, 1)  # segundo "último pago" tardío
    assert len(events_of(svc, t, "round_funded")) == 1


def test_amount_mismatch_then_correct_payment(svc, fake):
    t, ms, _ = build(svc, fake)
    res = svc.handle_webhook(*ev(fake, t, ms[1], "TXM", amount=99.99), SECRET)
    assert res == {"status": "mismatch", "expected": 10000, "got": 9999, "webhookId": "msg_TXM"}
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status == "mismatch"
    assert svc.handle_webhook(*ev(fake, t, ms[1], "TXM2"), SECRET)["status"] == "paid"
    # un pago de monto distinto que llega DESPUÉS de pagado no pisa la cuota pagada
    assert svc.handle_webhook(*ev(fake, t, ms[1], "TXM3", amount=1.0), SECRET)["status"] == "double_payment"
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status == CONTRIB_PAID


def test_api_says_amount_differs_not_confirmed(svc, fake):
    t, ms, _ = build(svc, fake)
    h, b = ev(fake, t, ms[1], "TXZ")
    fake.transactions["TXZ"]["amount"] = 1.0  # la fuente de verdad no coincide con el webhook
    assert svc.handle_webhook(h, b, SECRET)["status"] == "not_confirmed"
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status == "pending"


def test_double_confirmation(svc, fake):
    t, ms, _ = build(svc, fake)
    svc.handle_webhook(*ev(fake, t, ms[1], "TX1"), SECRET)
    svc.handle_webhook(*ev(fake, t, ms[2], "TX2"), SECRET)
    svc.confirm_receipt(t.id, 1, ms[0].id)
    with pytest.raises(TandaError) as e:
        svc.confirm_receipt(t.id, 1, ms[0].id)
    assert e.value.code == "already_confirmed" and e.value.http_status == 409
    assert len(events_of(svc, t, "round_opened")) == 2 and svc.repo.get_tanda(t.id).current_round == 2
    # carrera: dos confirmaciones leyeron "funded" a la vez -> solo una cierra
    r1 = svc.repo.get_round(t.id, 1)
    r1.status = "funded"
    assert svc.repo.put_round(r1, expected_status="funded") is False


def test_bad_signature_and_old_timestamp(svc, fake):
    t, ms, _ = build(svc, fake)
    h, b = ev(fake, t, ms[1], "TXS")
    with pytest.raises(WebhookVerificationError):
        svc.handle_webhook({**h, "webhook-signature": "v1,AAAA"}, b, SECRET)
    with pytest.raises(WebhookVerificationError):
        svc.handle_webhook(h, b, SECRET, now=time.time() + 301)
    with pytest.raises(WebhookVerificationError):
        svc.handle_webhook(h, b, "whsec_" + "b3Ryby1zZWNyZXRv")
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status == "pending"


@pytest.fixture
def wired(svc, fake):
    wiring.set_service(svc, {"PEY_API_KEY": "k", "PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    yield svc
    wiring.set_service(None, None)


def test_webhook_handler_codes_for_old_timestamp_and_pey_down(wired, fake):
    t, ms, _ = build(wired, fake)
    h, b = ev(fake, t, ms[1], "TXH")
    old = int(time.time()) - 3600
    h_old = {"webhook-id": "m-old", "webhook-timestamp": str(old), "webhook-signature": webhooks.sign(SECRET, "m-old", old, b)}
    assert webhook.lambda_handler({"headers": h_old, "body": b})["statusCode"] == 401
    assert webhook.lambda_handler({"headers": h, "body": "x" * (300 * 1024)})["statusCode"] == 413
    assert webhook.lambda_handler({"headers": h, "body": "%%%", "isBase64Encoded": True})["statusCode"] == 400
    fake.fail_get_tx = True
    assert webhook.lambda_handler({"headers": h, "body": b})["statusCode"] == 500  # Pey reintenta
    fake.fail_get_tx = False
    assert json.loads(webhook.lambda_handler({"headers": h, "body": b})["body"])["status"] == "paid"


# ------------------------------------------------------------- errores de Pey
def _auth_headers(svc, t, m):
    return {"x-member-id": m.id, "x-member-token": svc.issue_member_token(t.id, m.id, APP)["memberToken"]}


def charge(svc, t, m):
    r = api.lambda_handler({"httpMethod": "POST", "path": f"/tandas/{t.id}/rounds/1/charge", "headers": _auth_headers(svc, t, m)})
    return r["statusCode"], json.loads(r["body"]), r["headers"]


@pytest.mark.parametrize("exc,status,code", [
    (PeyError(503, "SERVICE_UNAVAILABLE"), 503, "pey_unavailable"),
    (PeyError(0, "NETWORK"), 503, "pey_unavailable"),
    (PeyError(429, "TOO_MANY"), 503, "pey_rate_limited"),
    (PeyError(401, "UNAUTHORIZED"), 502, "pey_auth_failed"),
    (PeyError(400, "INVALID_AMOUNT", "monto"), 422, "pey_charge_failed"),
    (ValueError("tope"), 422, "charge_not_allowed"),
])
def test_charge_maps_pey_errors(wired, fake, exc, status, code):
    t, ms, _ = build(wired, fake)

    def boom(*a, **k):
        raise exc
    fake.create_qr = boom
    st, body, headers = charge(wired, t, ms[1])
    assert st == status and body["error"] == code
    if status == 503:
        assert int(headers["retry-after"]) > 0
    if code == "pey_charge_failed":
        assert body["peyType"] == "INVALID_AMOUNT"


def test_charge_unknown_outcome_does_not_retry_blindly(wired, fake):
    t, ms, _ = build(wired, fake)
    calls = []

    def timeout(*a, **k):
        calls.append(1)
        raise PeyUnknownOutcome("timeout")
    original = fake.create_qr
    fake.create_qr = timeout
    st, body, _ = charge(wired, t, ms[1])
    assert st == 503 and body["error"] == "pey_unknown_outcome" and body["retryAfterSeconds"] == UNKNOWN_OUTCOME_COOLDOWN_SECONDS
    # reintento inmediato: NO se vuelve a llamar a POST /codi/qr
    st, body, _ = charge(wired, t, ms[1])
    assert st == 503 and body["error"] == "charge_in_doubt" and len(calls) == 1
    # pasado el enfriamiento se permite crear un QR nuevo (el anterior nadie lo vio, no puede pagarse)
    fake.create_qr = original
    real_clock = wired.clock
    wired.clock = lambda: real_clock() + UNKNOWN_OUTCOME_COOLDOWN_SECONDS + 1
    try:
        st, body, _ = charge(wired, t, ms[1])
    finally:
        wired.clock = real_clock
    assert st == 200 and body["qrString"] and body["expiresAt"] > 0


def test_charge_reconciles_previous_qr_before_creating_another(wired, fake):
    t, ms, _ = build(wired, fake)
    st, first, _ = charge(wired, t, ms[1])
    assert st == 200
    # el pago llegó pero el webhook se perdió: el siguiente "cobrar" concilia por GET y no crea otro QR
    fake.transactions["TXR"] = {"id": "TXR", "status": "PAID", "amount": 100.0, "datePaid": int(time.time())}
    fake.qr_transactions[first["qrId"]] = [{"id": "TXP", "status": "PENDING", "amount": 100.0},
                                           {"id": "TXR", "status": "PAID", "amount": 100.0, "datePaid": int(time.time())}]
    n_qr = sum(1 for c in fake.calls if c[0] == "qr")
    st, body, _ = charge(wired, t, ms[1])
    assert st == 409 and body["error"] == "already_paid"
    assert sum(1 for c in fake.calls if c[0] == "qr") == n_qr
    assert wired.repo.get_contribution(t.id, 1, ms[1].id).transaction_id == "TXR"


def test_join_maps_pey_bank_errors(wired, fake):
    t = wired.create_tanda(name="Tanda Pey", contribution_mxn=100, frequency="weekly", max_members=3)

    def rej(*a, **k):
        raise PeyError(400, "INVALID_CLABE", "banco sin CoDi")
    fake.register_bank_account = rej
    from .conftest import clabe_n
    r = api.lambda_handler({"httpMethod": "POST", "path": f"/tandas/{t.id}/members",
                            "body": json.dumps({"name": "Ana", "phone": "5511111111", "clabe": clabe_n(1), "consent": True})})
    body = json.loads(r["body"])
    assert r["statusCode"] == 422 and body["error"] == "pey_bank_account_failed" and body["peyType"] == "INVALID_CLABE"

    def unk(*a, **k):
        raise PeyUnknownOutcome("timeout")
    fake.register_bank_account = unk
    r = api.lambda_handler({"httpMethod": "POST", "path": f"/tandas/{t.id}/members",
                            "body": json.dumps({"name": "Ana", "phone": "5511111111", "clabe": clabe_n(1), "consent": True})})
    assert r["statusCode"] == 503 and json.loads(r["body"])["error"] == "pey_unknown_outcome"
    assert wired.repo.list_members(t.id) == []


def test_reminders_survive_pey_errors(svc, fake):
    from datetime import date
    t, ms, _ = build(svc, fake, start=date(2026, 12, 20))

    def boom(*a, **k):
        raise PeyError(503, "DOWN")
    fake.create_push = boom
    assert svc.run_reminders(today=date(2026, 12, 19)) == []
    fake.list_qr_transactions = boom
    svc.create_charge(t.id, 1, ms[1].id)
    assert svc.reconcile_round(t.id, 1) == 0
