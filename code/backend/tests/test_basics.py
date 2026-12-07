import base64
import json
import time

import pytest
from standardwebhooks import Webhook

from tanda_core import webhooks
from tanda_core.clabe import check_digit, is_valid_clabe
from tanda_core.models import to_cents, to_pesos
from tanda_core.pey_client import PeyClient, PeyError, PeyUnknownOutcome
from tanda_core.service import add_months, due_date_for
from datetime import date

SECRET = "whsec_" + base64.b64encode(b"super-secret-key-1234567890").decode()


def test_clabe_test_account_valid():
    assert is_valid_clabe("012180015826225713")
    assert not is_valid_clabe("012180015826225714")
    assert not is_valid_clabe("1234")
    assert not is_valid_clabe("01218001582622571X")


def test_money_conversions_no_float_errors():
    assert to_cents(0.1 + 0.2) == 30
    assert to_cents("150.005") == 15001
    assert to_pesos(15000) == 150.0


# ---------------------------------------------------------------- webhooks
def test_webhook_matches_official_library_both_ways():
    body = json.dumps({"type": "codi.qr.payment_received", "amount": 150})
    ts = int(time.time())
    # nuestra firma verificada por la librería oficial
    sig = webhooks.sign(SECRET, "msg_1", ts, body)
    Webhook(SECRET).verify(body, {"webhook-id": "msg_1", "webhook-timestamp": str(ts), "webhook-signature": sig})
    # firma oficial verificada por nosotros
    from datetime import datetime, timezone
    official = Webhook(SECRET).sign("msg_2", datetime.fromtimestamp(ts, timezone.utc), body)
    out = webhooks.verify(SECRET, {"Webhook-Id": "msg_2", "Webhook-Timestamp": str(ts), "Webhook-Signature": official}, body)
    assert out["event"]["amount"] == 150 and out["id"] == "msg_2"


def test_webhook_rejects_tampering_old_timestamp_and_missing_headers():
    body = '{"a":1}'
    ts = int(time.time())
    h = {"webhook-id": "m", "webhook-timestamp": str(ts), "webhook-signature": webhooks.sign(SECRET, "m", ts, body)}
    webhooks.verify(SECRET, h, body)
    with pytest.raises(webhooks.WebhookVerificationError):
        webhooks.verify(SECRET, h, '{"a":2}')            # cuerpo alterado
    with pytest.raises(webhooks.WebhookVerificationError):
        webhooks.verify(SECRET, h, body, now=ts + 301)   # timestamp viejo
    with pytest.raises(webhooks.WebhookVerificationError):
        webhooks.verify(SECRET, {}, body)                # sin headers
    with pytest.raises(webhooks.WebhookVerificationError):
        webhooks.verify("whsec_" + base64.b64encode(b"otro").decode(), h, body)  # secreto distinto


def test_webhook_accepts_multiple_signatures():
    body = '{"a":1}'
    ts = int(time.time())
    good = webhooks.sign(SECRET, "m", ts, body)
    h = {"webhook-id": "m", "webhook-timestamp": str(ts), "webhook-signature": f"v1,AAAA {good}"}
    assert webhooks.verify(SECRET, h, body)["event"] == {"a": 1}


# ---------------------------------------------------------------- Pey client
class Rec:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, json.loads(body) if body else None))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def client(responses, **kw):
    t = Rec(responses)
    return PeyClient("k", transport=t, sleep=lambda s: None, **kw), t


def test_create_qr_validations_and_body():
    c, t = client([(201, {"id": "x", "qrString": "q"})])
    c.create_qr(1.5, concept="Hola", expiration=3600, num_ref="1234567", bank_account_id="B1", metadata={"a": 1, "b": True})
    m, url, body = t.calls[0]
    assert (m, url) == ("POST", "https://api.pey.mx/codi/qr")
    assert body == {"amount": 1.5, "expiration": 3600, "numRef": "1234567", "concept": "Hola", "bankAccountId": "B1", "metadata": {"a": "1", "b": "True"}}
    for bad in (dict(expiration=100), dict(num_ref="12345678"), dict(num_ref="ab"), dict(concept="x" * 41), dict(metadata={"k" * 41: 1}),
                dict(metadata={"k": "v" * 501}), dict(metadata={"k": {"nested": 1}})):
        with pytest.raises(ValueError):
            c.create_qr(1, **bad)


def test_push_validations():
    c, _ = client([])
    for kwargs in (dict(amount=0, phone_number="5512345678"), dict(amount=1, phone_number="123"), dict(amount=2_000_000, phone_number="5512345678"),
                   dict(amount=1, phone_number="5512345678", expiration=10)):
        with pytest.raises(ValueError):
            c.create_push(**kwargs)


def test_safety_cap_blocks_big_amounts():
    c, t = client([], max_amount_mxn=1.0)
    with pytest.raises(ValueError):
        c.create_qr(100)
    assert not t.calls


def test_bank_account_validation_and_error_mapping():
    c, _ = client([(400, {"error": {"type": "INVALID_CLABE", "message": "mal", "requestId": "r1"}})])
    with pytest.raises(ValueError):
        c.register_bank_account("a", "n", "123")
    with pytest.raises(PeyError) as e:
        c.register_bank_account("a", "Nombre Legal", "012180015826225713")
    assert e.value.type == "INVALID_CLABE" and e.value.request_id == "r1"


def test_get_retries_but_post_does_not():
    c, t = client([(503, {}), (200, {"status": "PAID"})])
    assert c.get_transaction("T")["status"] == "PAID" and len(t.calls) == 2
    c, t = client([TimeoutError()])
    with pytest.raises(PeyUnknownOutcome):
        c.create_qr(1)
    assert len(t.calls) == 1  # no se reintentó el POST
    c, t = client([(503, {}), (201, {"id": "x", "qrString": "q"})])
    assert c.create_qr(1)["id"] == "x" and len(t.calls) == 2  # 503 = no procesado -> 1 reintento permitido
    c, t = client([(400, {"error": {"type": "INVALID_AMOUNT"}})])
    with pytest.raises(PeyError):
        c.create_qr(1)
    assert len(t.calls) == 1


def test_repr_hides_key():
    assert "k" not in repr(PeyClient("secret-key-123")).replace("PeyClient", "").replace("api_key", "").replace("base_url", "")
    assert "secret-key-123" not in repr(PeyClient("secret-key-123"))


def test_due_dates():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert due_date_for(date(2026, 12, 15), "weekly", 2) == date(2026, 12, 29)
    assert due_date_for(date(2026, 12, 15), "biweekly", 1) == date(2026, 12, 29)
    assert due_date_for(date(2026, 12, 15), "monthly", 2) == date(2027, 2, 15)
