import base64
import json

import pytest

from handlers import api, webhook, wiring
from .conftest import SECRET, clabe_n, make_event
from .test_service import PHONES, build

APP = "app-secret-test"


@pytest.fixture
def wired(svc, fake):
    wiring.set_service(svc, {"PEY_API_KEY": "k", "PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    yield svc
    wiring.set_service(None, None)


def call(method, path, body=None, headers=None):
    return api.lambda_handler({"httpMethod": method, "path": path, "body": json.dumps(body) if body is not None else None, "headers": headers or {}})


def test_api_end_to_end(wired, fake):
    r = call("POST", "/tandas", {"name": "Prueba", "contributionMxn": 100, "frequency": "weekly", "maxMembers": 3})
    assert r["statusCode"] == 201
    tid = json.loads(r["body"])["id"]
    toks = []
    for i in range(3):
        r = call("POST", f"/tandas/{tid}/members", {"name": f"Pers {i} Ape", "phone": PHONES[i], "clabe": clabe_n(i), "consent": True})
        assert r["statusCode"] == 201, r["body"]
        toks.append(json.loads(r["body"]))
    fake.bank_status = "ACTIVE"
    wired.sync_bank_accounts(tid)
    org = {"x-member-id": toks[0]["memberId"], "x-member-token": toks[0]["memberToken"]}
    assert call("POST", f"/tandas/{tid}/start", {"startDate": "2026-12-20"})["statusCode"] == 401
    assert call("POST", f"/tandas/{tid}/start", {"startDate": "2026-12-20"}, {"X-Member-Id": toks[1]["memberId"], "X-Member-Token": toks[1]["memberToken"]})["statusCode"] == 401  # no organizador
    assert call("POST", f"/tandas/{tid}/start", {"startDate": "2026-12-20"}, org)["statusCode"] == 200
    p = {"x-member-id": toks[1]["memberId"], "x-member-token": toks[1]["memberToken"]}
    r = call("POST", f"/tandas/{tid}/rounds/1/charge", None, p)
    assert r["statusCode"] == 200 and json.loads(r["body"])["qrString"]
    assert call("POST", f"/tandas/{tid}/rounds/1/charge", None, {"x-member-id": toks[1]["memberId"], "x-member-token": "bad"})["statusCode"] == 401
    ledger = json.loads(call("GET", f"/tandas/{tid}")["body"])
    assert ledger["tanda"]["currentRound"] == 1
    assert PHONES[0] not in json.dumps(ledger)
    assert call("GET", "/nada")["statusCode"] == 404
    assert call("GET", "/health")["statusCode"] == 200


def test_webhook_handler_codes(wired, fake):
    t, ms, _ = build(wired, fake)
    h, b = make_event(fake, tx_id="TXW", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    ok = webhook.lambda_handler({"headers": h, "body": b})
    assert ok["statusCode"] == 200 and json.loads(ok["body"])["status"] == "paid"
    # base64 (API Gateway puede enviarlo así) y duplicado
    b64 = webhook.lambda_handler({"headers": h, "body": base64.b64encode(b.encode()).decode(), "isBase64Encoded": True})
    assert b64["statusCode"] == 200 and json.loads(b64["body"])["status"] == "duplicate"
    assert webhook.lambda_handler({"headers": h, "body": b + " "})["statusCode"] == 401
    assert webhook.lambda_handler({"headers": {}, "body": b})["statusCode"] == 401
    fake.fail_get_tx = True
    h2, b2 = make_event(fake, tx_id="TXW2", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[2].id)
    fake.fail_get_tx = True
    assert webhook.lambda_handler({"headers": h2, "body": b2})["statusCode"] == 500
