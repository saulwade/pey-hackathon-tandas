import json

import pytest

from handlers import api, webhook, wiring
from orders_core.service import OrderError, OrdersService, store_token
from .conftest import SECRET, make_event

APP = "app-secret-test"


@pytest.fixture
def orders(repo, fake):
    ids = iter(f"ord{i}" for i in range(1, 99))
    return OrdersService(repo, fake, id_factory=lambda: next(ids))


def ev(fake, oid, tx="T1", amount=250.0, **kw):
    h, b = make_event(fake, tx_id=tx, amount=amount, tanda_id="x", rnd=1, member_id="m", **kw)
    d = json.loads(b); d["metadata"]["externalMetadata"] = {"orderId": oid}
    return h, json.dumps(d)


def sign(b, tx):
    from tanda_core import webhooks
    import time
    ts = int(time.time())
    return {"webhook-id": f"m{tx}", "webhook-timestamp": str(ts), "webhook-signature": webhooks.sign(SECRET, f"m{tx}", ts, b)}


def test_order_lifecycle(orders, fake):
    o = orders.create_order("tienda1", 250, "WC-1001")
    assert o["status"] == "pending" and len(str([c for c in fake.calls if c[0] == "qr"][-1][2]["num_ref"])) <= 7
    _, b = ev(fake, o["orderId"])
    assert orders.handle_webhook(sign(b, "T1"), b, SECRET)["status"] == "paid"
    assert orders.handle_webhook(sign(b, "T1"), b, SECRET)["status"] == "duplicate"
    got = orders.get_order("tienda1", o["orderId"])
    assert got["status"] == "paid" and got["trackingKey"]
    with pytest.raises(OrderError):  # otra tienda no puede ver la orden
        orders.get_order("tienda2", o["orderId"])


def test_mismatch_and_unconfirmed(orders, fake):
    o = orders.create_order("tienda1", 250, "R")
    _, b = ev(fake, o["orderId"], amount=10.0)
    assert orders.handle_webhook(sign(b, "T1"), b, SECRET)["status"] == "mismatch"
    _, b = ev(fake, o["orderId"], tx="T2", paid=False)
    assert orders.handle_webhook(sign(b, "T2"), b, SECRET)["status"] == "not_confirmed"
    with pytest.raises(OrderError):
        orders.create_order("tienda1", 0, "R")
    with pytest.raises(OrderError):
        orders.create_order("tienda1", 999999, "R")


def test_reconcile_lost_webhook_and_expiry(repo, fake):
    t = [1000.0]
    ids = iter(f"o{i}" for i in range(9))
    s = OrdersService(repo, fake, clock=lambda: t[0], id_factory=lambda: next(ids))
    o = s.create_order("tienda1", 250, "R")
    fake.transactions["TR"] = {"id": "TR", "status": "PAID", "amount": 250.0, "datePaid": 1}
    fake.qr_transactions[o["qrId"]] = [{"id": "TR", "status": "PAID", "amount": 250.0, "datePaid": 1}]
    assert s.get_order("tienda1", o["orderId"])["status"] == "paid"
    o2 = s.create_order("tienda1", 100, "R2"); t[0] += 4000
    assert s.get_order("tienda1", o2["orderId"])["status"] == "expired"


def test_http_routes(orders, fake):
    wiring.set_orders(orders)
    wiring.set_service(orders_svc := __import__("tanda_core.service", fromlist=["x"]).TandaService(orders.repo, fake), {"PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    h = {"x-store-id": "tienda1", "x-store-token": store_token(APP, "tienda1")}
    r = api.lambda_handler({"httpMethod": "POST", "path": "/orders", "headers": h, "body": json.dumps({"amountMxn": 99.5, "reference": "WC-7"})})
    assert r["statusCode"] == 201
    oid = json.loads(r["body"])["orderId"]
    bad = api.lambda_handler({"httpMethod": "GET", "path": f"/orders/{oid}", "headers": {**h, "x-store-token": "x"}})
    assert bad["statusCode"] == 401
    # webhook enrutado al módulo de órdenes
    _, b = ev(fake, oid, amount=99.5)
    w = webhook.lambda_handler({"headers": sign(b, "T9"), "body": b})
    assert w["statusCode"] == 200 and json.loads(w["body"])["status"] == "paid"
    assert json.loads(api.lambda_handler({"httpMethod": "GET", "path": f"/orders/{oid}", "headers": h})["body"])["status"] == "paid"
    wiring.set_orders(None); wiring.set_service(None, None)
