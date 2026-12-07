"""orders_core: expiración/paid_late, reintentos GET, reporte por tienda, validación e idempotencia por referencia.
Corre en memoria y en DynamoDB (moto) vía el fixture `repo`."""
import json

import pytest

from handlers import api, wiring
from orders_core import pey_fields
from orders_core.service import (EXPIRY_GRACE_SECONDS, ORDER_EXPIRATION_SECONDS, OrderError, OrdersService,
                                 parse_amount_cents, store_token)
from tanda_core.pey_client import PeyError, PeyUnknownOutcome
from tanda_core.service import TandaService
from .conftest import SECRET
from .test_orders import ev, sign

APP = "app-secret-test"


@pytest.fixture
def clock():
    return [1_800_000_000.0]


@pytest.fixture
def svc(repo, fake, clock):
    ids = iter(f"o{i}" for i in range(1, 500))
    sleeps = []
    # forma real de Pey (verificada por A): {"items": [...], "nextToken": null}
    fake.list_qr_transactions = lambda qr, next_token=None: {"items": fake.qr_transactions.get(qr, []), "nextToken": None}
    s = OrdersService(repo, fake, clock=lambda: clock[0], id_factory=lambda: next(ids), sleep=sleeps.append,
                      get_attempts=3)
    s.sleeps = sleeps
    return s


def qr_calls(fake):
    return [c for c in fake.calls if c[0] == "qr"]


# ------------------------------------------------------------------ validación
@pytest.mark.parametrize("bad", [0, -1, "abc", None, True, float("nan"), float("inf"), "1.005", 50000.01, [1], {}])
def test_bad_amounts(svc, bad):
    with pytest.raises(OrderError) as e:
        svc.create_order("tienda1", bad, "R1")
    assert e.value.code == "bad_amount"


def test_amount_parsing_is_exact():
    assert parse_amount_cents("0.1", 10**9) == 10
    assert parse_amount_cents(0.29, 10**9) == 29  # sin errores de flotante
    assert parse_amount_cents("1234.50", 10**9) == 123450


@pytest.mark.parametrize("bad", ["", None, 12, "con espacio", "x" * 61, "<script>"])
def test_bad_references(svc, bad):
    with pytest.raises(OrderError) as e:
        svc.create_order("tienda1", 10, bad)
    assert e.value.code == "bad_reference"


def test_description_is_cleaned(svc, fake):
    svc.create_order("tienda1", 10, "R1", "Pedido\n\x00 de prueba con texto muy largo que excede cuarenta")
    concept = qr_calls(fake)[-1][2]["concept"]
    assert "\n" not in concept and "\x00" not in concept and len(concept) <= 40
    with pytest.raises(OrderError):
        svc.create_order("tienda1", 10, "R2", {"x": 1})


# ------------------------------------------------------------- idempotencia
def test_same_reference_reuses_order_and_qr(svc, fake):
    a = svc.create_order("tienda1", 120, "WC-1")
    b = svc.create_order("tienda1", 120, "WC-1")
    assert a["orderId"] == b["orderId"] and b["reused"] and b["qrString"] == a["qrString"]
    assert len(qr_calls(fake)) == 1  # no se llamó dos veces a Pey
    with pytest.raises(OrderError) as e:  # misma referencia con otro monto
        svc.create_order("tienda1", 121, "WC-1")
    assert e.value.code == "reference_conflict"
    c = svc.create_order("tienda2", 120, "WC-1")  # otra tienda, misma referencia: independiente
    assert c["orderId"] != a["orderId"]


def test_expired_reference_creates_new_order(svc, fake, clock):
    a = svc.create_order("tienda1", 50, "WC-2")
    clock[0] += ORDER_EXPIRATION_SECONDS + EXPIRY_GRACE_SECONDS + 1
    b = svc.create_order("tienda1", 50, "WC-2")
    assert b["orderId"] != a["orderId"] and not b.get("reused")
    assert svc.get_order("tienda1", a["orderId"])["status"] == "expired"


def test_pey_failure_releases_lock_without_blind_retry(svc, fake):
    orig = fake.create_qr
    def boom(*a, **k):
        fake.calls.append(("qr", a, k))
        raise PeyUnknownOutcome("timeout")
    fake.create_qr = boom
    with pytest.raises(OrderError) as e:
        svc.create_order("tienda1", 70, "WC-3")
    assert e.value.code == "pey_unknown_outcome" and len(qr_calls(fake)) == 1  # un solo POST, sin reintento
    fake.create_qr = orig
    assert svc.create_order("tienda1", 70, "WC-3")["status"] == "pending"  # el plugin puede reintentar


def test_in_progress_lock(svc, repo):
    svc.store.put_unique("STOREREF#tienda1#WC-4", "META", "order_ref",
                         {"order_id": "zzz", "state": "creating", "amount_cents": 100, "at": int(svc.clock())})
    with pytest.raises(OrderError) as e:
        svc.create_order("tienda1", 1, "WC-4")
    assert e.value.code == "order_in_progress"


# --------------------------------------------------------- expiración / tardíos
def _paid_tx(fake, tx, amount, date_paid):
    fake.transactions[tx] = {"id": tx, "status": "PAID", "amount": amount, "datePaid": date_paid,
                             "metadata": {"trackingKey": "RASTREO1"}}


def test_late_payment_marked_paid_late(svc, fake, clock):
    o = svc.create_order("tienda1", 80, "WC-5")
    clock[0] += ORDER_EXPIRATION_SECONDS + EXPIRY_GRACE_SECONDS + 10
    assert svc.get_order("tienda1", o["orderId"])["status"] == "expired"
    late = int(clock[0])
    _paid_tx(fake, "TL", 80.0, late)
    r = svc._apply({"transaction_id": "TL", "amount_cents": 8000, "date_paid": late, "order_id": o["orderId"]})
    assert r["status"] == "paid_late"
    got = svc.get_order("tienda1", o["orderId"])
    assert got["status"] == "paid_late" and got["trackingKey"] == "RASTREO1"


def test_payment_inside_window_processed_late_is_paid(svc, fake, clock):
    """Lo que cuenta es la fecha de pago de Pey, no cuándo llegó el webhook."""
    o = svc.create_order("tienda1", 80, "WC-6")
    paid_at = int(clock[0]) + 100
    clock[0] += ORDER_EXPIRATION_SECONDS * 3
    _paid_tx(fake, "TOK", 80.0, paid_at)
    fake.qr_transactions[o["qrId"]] = [dict(fake.transactions["TOK"])]
    assert svc.get_order("tienda1", o["orderId"])["status"] == "paid"


def test_expired_unpaid_webhook_not_credited(svc, fake, clock):
    o = svc.create_order("tienda1", 80, "WC-7")
    clock[0] += ORDER_EXPIRATION_SECONDS * 2
    fake.transactions["TP"] = {"id": "TP", "status": "PENDING", "amount": 80.0}
    assert svc._apply({"transaction_id": "TP", "amount_cents": 8000, "order_id": o["orderId"]})["status"] == "not_confirmed"
    assert svc.get_order("tienda1", o["orderId"])["status"] == "expired"


def test_millisecond_dates_are_normalized():
    assert pey_fields.transaction({"datePaid": 1_800_000_000_123})["date_paid"] == 1_800_000_000


# ------------------------------------------------------------------ reintentos
def test_get_transaction_retries_transient_then_succeeds(svc, fake):
    o = svc.create_order("tienda1", 30, "WC-8")
    _paid_tx(fake, "TR", 30.0, int(svc.clock()))
    real, n = fake.get_transaction, [0]
    def flaky(tx):
        n[0] += 1
        if n[0] < 3:
            raise PeyError(503, "SERVICE_UNAVAILABLE")
        return real(tx)
    fake.get_transaction = flaky
    assert svc._apply({"transaction_id": "TR", "amount_cents": 3000, "order_id": o["orderId"]})["status"] == "paid"
    assert n[0] == 3 and svc.sleeps == [0.25, 0.5]  # backoff exponencial acotado


def test_get_retries_are_bounded_and_skip_4xx(svc, fake):
    o = svc.create_order("tienda1", 30, "WC-9")
    calls = [0]
    def down(tx):
        calls[0] += 1
        raise PeyError(500, "X")
    fake.get_transaction = down
    with pytest.raises(OrderError) as e:
        svc._apply({"transaction_id": "TX", "amount_cents": 3000, "order_id": o["orderId"]})
    assert e.value.code == "pey_verify_failed" and calls[0] == 3
    calls[0] = 0
    def notfound(tx):
        calls[0] += 1
        raise PeyError(404, "NOT_FOUND")
    fake.get_transaction = notfound
    with pytest.raises(OrderError):
        svc._apply({"transaction_id": "TX", "amount_cents": 3000, "order_id": o["orderId"]})
    assert calls[0] == 1


def test_reconcile_follows_pages(svc, fake):
    o = svc.create_order("tienda1", 40, "WC-10")
    _paid_tx(fake, "TPG", 40.0, int(svc.clock()))
    pages = {None: {"items": [{"id": "X", "status": "PENDING", "amount": 40}, {"id": "Y", "amount": 40}], "nextToken": "p2"},
             "p2": {"items": [dict(fake.transactions["TPG"])], "nextToken": None}}
    fake.list_qr_transactions = lambda qr, next_token=None: pages[next_token]
    assert svc.get_order("tienda1", o["orderId"])["status"] == "paid"


def test_reconcile_wrong_amount_not_credited(svc, fake):
    o = svc.create_order("tienda1", 40, "WC-11")
    fake.transactions["TW"] = {"id": "TW", "status": "PAID", "amount": 4.0, "datePaid": int(svc.clock())}
    fake.qr_transactions[o["qrId"]] = [dict(fake.transactions["TW"])]
    assert svc.get_order("tienda1", o["orderId"])["status"] == "pending"


def test_reconcile_unavailable_keeps_state(svc, fake):
    o = svc.create_order("tienda1", 40, "WC-12")
    def down(*a, **k):
        raise PeyError(502, "BAD_GATEWAY")
    fake.list_qr_transactions = down
    assert svc.get_order("tienda1", o["orderId"])["status"] == "pending"


# --------------------------------------------------------------------- reporte
def test_store_report_filters_and_paginates(svc, fake, clock):
    oids = []
    for i in range(7):
        oids.append(svc.create_order("tienda1", 10 + i, f"WC-R{i}")["orderId"])
        clock[0] += 60
    svc.create_order("tienda2", 10, "OTRA")
    _paid_tx(fake, "TRP", 12.0, int(clock[0]))
    svc._apply({"transaction_id": "TRP", "amount_cents": 1200, "order_id": oids[2]})

    rep = svc.list_orders("tienda1", limit=3)
    assert [o["orderId"] for o in rep["orders"]] == oids[::-1][:3] and rep["nextCursor"]
    seen = [o["orderId"] for o in rep["orders"]]
    while rep["nextCursor"]:
        rep = svc.list_orders("tienda1", limit=3, cursor=rep["nextCursor"])
        seen += [o["orderId"] for o in rep["orders"]]
    assert seen == oids[::-1]  # sin duplicados ni huecos, sin órdenes de otra tienda

    paid = svc.list_orders("tienda1", status="paid")
    assert [o["orderId"] for o in paid["orders"]] == [oids[2]] and paid["orders"][0]["amountCents"] == 1200
    start = int(1_800_000_000 + 60 * 2)
    rng = svc.list_orders("tienda1", ts_from=str(start), ts_to=str(start + 60))
    assert [o["orderId"] for o in rng["orders"]] == [oids[3], oids[2]]
    assert svc.list_orders("tienda1", ts_from="2020-01-01", ts_to="2020-01-02")["orders"] == []
    for bad in ({"status": "x"}, {"limit": 0}, {"limit": 101}, {"ts_from": "ayer"}, {"cursor": "!!!"},
                {"ts_from": "2030-01-02", "ts_to": "2030-01-01"}):
        with pytest.raises(OrderError):
            svc.list_orders("tienda1", **bad)


def test_report_shows_expired_view(svc, clock):
    svc.create_order("tienda1", 10, "WC-E")
    clock[0] += ORDER_EXPIRATION_SECONDS * 2
    assert svc.list_orders("tienda1")["orders"][0]["status"] == "expired"
    assert svc.list_orders("tienda1", status="pending")["orders"][0]["status"] == "expired"  # índice aún dice pending


# ------------------------------------------------------------------------ HTTP
def test_http_report_and_idempotent_post(svc, fake):
    wiring.set_orders(svc)
    wiring.set_service(TandaService(svc.repo, fake), {"PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    try:
        h = {"X-Store-Id": "tienda1", "X-Store-Token": store_token(APP, "tienda1")}
        post = lambda body: api.lambda_handler({"httpMethod": "POST", "path": "/orders", "headers": h, "body": json.dumps(body)})
        r1, r2 = post({"amountMxn": 15, "reference": "WC-H"}), post({"amountMxn": 15, "reference": "WC-H"})
        assert r1["statusCode"] == 201 and r2["statusCode"] == 200
        assert json.loads(r1["body"])["orderId"] == json.loads(r2["body"])["orderId"]
        assert post({"amountMxn": 16, "reference": "WC-H"})["statusCode"] == 409
        assert post({"amountMxn": "x", "reference": "WC-H2"})["statusCode"] == 400
        rep = api.lambda_handler({"httpMethod": "GET", "path": "/orders", "headers": h,
                                  "queryStringParameters": {"status": "pending", "limit": "10"}})
        assert rep["statusCode"] == 200 and json.loads(rep["body"])["count"] == 1
        assert api.lambda_handler({"httpMethod": "GET", "path": "/orders", "headers": {"X-Store-Id": "tienda1"}})["statusCode"] == 401
        other = {"X-Store-Id": "tienda2", "X-Store-Token": store_token(APP, "tienda2")}
        oid = json.loads(r1["body"])["orderId"]
        assert api.lambda_handler({"httpMethod": "GET", "path": f"/orders/{oid}", "headers": other})["statusCode"] == 404
        assert api.lambda_handler({"httpMethod": "GET", "path": "/orders/../x", "headers": h})["statusCode"] == 404
        # webhook firmado (ruta real) marca pagado
        from handlers import webhook
        _, b = ev(fake, oid, tx="TWH", amount=15.0, date_paid=int(svc.clock()))
        w = webhook.lambda_handler({"headers": sign(b, "TWH"), "body": b})
        assert json.loads(w["body"])["status"] == "paid"
    finally:
        wiring.set_orders(None); wiring.set_service(None, None)


def test_qr_paid_twice_credits_once_and_records_extra(svc, fake):
    o = svc.create_order("tienda1", 25, "WC-X")
    now = int(svc.clock())
    _paid_tx(fake, "TA", 25.0, now); _paid_tx(fake, "TB", 25.0, now + 5)
    assert svc._apply({"transaction_id": "TA", "amount_cents": 2500, "order_id": o["orderId"]})["status"] == "paid"
    assert svc._apply({"transaction_id": "TB", "amount_cents": 2500, "order_id": o["orderId"]})["status"] == "extra_payment"
    assert svc._apply({"transaction_id": "TB", "amount_cents": 2500, "order_id": o["orderId"]})["status"] == "duplicate"
    got = svc.get_order("tienda1", o["orderId"])
    assert got["status"] == "paid" and got["anomalies"] == [{"kind": "extra_payment", "amountCents": 2500, "paidAt": now + 5}]
    assert "clabe" not in json.dumps(got).lower()


def test_unconfirmed_mismatch_not_recorded(svc, fake):
    o = svc.create_order("tienda1", 25, "WC-Y")
    fake.transactions["TM"] = {"id": "TM", "status": "PENDING", "amount": 3.0}
    assert svc._apply({"transaction_id": "TM", "amount_cents": 300, "order_id": o["orderId"]})["status"] == "not_confirmed"
    _paid_tx(fake, "TM2", 3.0, int(svc.clock()))
    assert svc._apply({"transaction_id": "TM2", "amount_cents": 300, "order_id": o["orderId"]})["status"] == "mismatch"
    got = svc.get_order("tienda1", o["orderId"])
    assert got["status"] == "pending" and got["anomalies"][0]["kind"] == "amount_mismatch"


def test_service_default_retries_are_small(repo, fake):
    s = OrdersService(repo, fake, sleep=lambda _: None)
    assert s.get_attempts == 2


def test_dynamo_uses_only_allowed_operations(svc, fake, clock):
    """IAM de las Lambdas: sin Scan, DeleteItem, BatchWrite ni TransactWrite."""
    t = getattr(svc.repo, "t", None)
    if t is None:
        pytest.skip("solo aplica a DynamoRepo")
    def forbidden(*a, **k):
        raise AssertionError("operación no permitida por IAM")
    for name in ("scan", "delete_item", "batch_writer"):
        setattr(t, name, forbidden)
    def boom(*a, **k):
        raise PeyError(400, "BAD_REQUEST")
    orig = fake.create_qr
    fake.create_qr = boom
    with pytest.raises(OrderError):
        svc.create_order("tienda1", 10, "WC-IAM")  # libera candado sin DeleteItem
    fake.create_qr = orig
    o = svc.create_order("tienda1", 10, "WC-IAM")
    svc.create_order("tienda1", 10, "WC-IAM")
    clock[0] += ORDER_EXPIRATION_SECONDS * 2
    svc.get_order("tienda1", o["orderId"])
    svc.create_order("tienda1", 10, "WC-IAM")
    assert svc.list_orders("tienda1", status="expired")["count"] == 1


# ---------------------------------------------- payableId (forma real de Pey, 7 dic 2026)
def test_orden_solo_acepta_tx_de_su_propio_qr(svc, fake):
    o = svc.create_order("tienda1", 30, "WC-PAYABLE")
    base = {"status": "PAID", "amount": 30.0, "datePaid": 1, "payableType": "API_CODI_QR", "paymentMethod": "CODI"}
    fake.transactions["TOTRO"] = dict(base, id="TOTRO", payableId="qr-de-otra-orden")
    assert svc._apply({"transaction_id": "TOTRO", "amount_cents": 3000, "order_id": o["orderId"]})["status"] == "not_confirmed"
    fake.transactions["TMIO"] = dict(base, id="TMIO", payableId=o["qrId"])
    assert svc._apply({"transaction_id": "TMIO", "amount_cents": 3000, "order_id": o["orderId"]})["status"] == "paid"


# ------------------------------------------------- endurecimiento /orders (7 dic)
def _http(svc, fake, store, method="POST", body=None, ip="1.2.3.4", path="/orders"):
    h = {"X-Store-Id": store, "X-Store-Token": store_token(APP, store)}
    ev_ = {"httpMethod": method, "path": path, "headers": h, "requestContext": {"identity": {"sourceIp": ip}}}
    if body is not None:
        ev_["body"] = json.dumps(body)
    r = api.lambda_handler(ev_)
    return r["statusCode"], json.loads(r["body"])


@pytest.fixture
def wired(svc, fake):
    wiring.set_orders(svc)
    wiring.set_service(TandaService(svc.repo, fake), {"PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    yield
    wiring.set_orders(None); wiring.set_service(None, None)


def test_client_cap_valueerror_is_422_and_releases_lock(svc, fake, wired):
    def capped(*a, **k):
        raise ValueError("amount excede el tope de seguridad")
    orig, fake.create_qr = fake.create_qr, capped
    code, body = _http(svc, fake, "tienda1", body={"amountMxn": 5, "reference": "WC-CAP"})
    assert code == 422 and body["error"] == "amount_over_cap"
    fake.create_qr = orig
    code, _ = _http(svc, fake, "tienda1", body={"amountMxn": 5, "reference": "WC-CAP"})
    assert code == 201  # el candado se liberó: no queda "creating" 60 s


def test_demo_store_caps_amount_and_hides_list(svc, fake, wired):
    code, body = _http(svc, fake, "demo-playground", body={"amountMxn": 1.01, "reference": "WC-D1"})
    assert code == 422 and body["error"] == "demo_amount_cap"
    assert _http(svc, fake, "demo-playground", body={"amountMxn": 0.10, "reference": "WC-D2"})[0] == 201
    code, body = _http(svc, fake, "demo-playground", method="GET")
    assert code == 403 and body["error"] == "demo_list_disabled"
    assert _http(svc, fake, "tienda1", method="GET")[0] == 200


def test_demo_store_rate_limited_per_ip_and_store(svc, fake, wired):
    for i in range(10):
        assert _http(svc, fake, "demo-playground", body={"amountMxn": 0.1, "reference": f"WC-R{i}"}, ip="9.9.9.9")[0] == 201
    code, body = _http(svc, fake, "demo-playground", body={"amountMxn": 0.1, "reference": "WC-R10"}, ip="9.9.9.9")
    assert code == 429 and body["error"] == "rate_limited"
    for i in range(20):  # otras IPs hasta el tope de la tienda (30)
        assert _http(svc, fake, "demo-playground", body={"amountMxn": 0.1, "reference": f"WC-S{i}"}, ip=f"8.8.8.{i}")[0] == 201
    assert _http(svc, fake, "demo-playground", body={"amountMxn": 0.1, "reference": "WC-S99"}, ip="7.7.7.7")[0] == 429


def test_real_store_not_limited_by_ip(svc, fake, wired):
    for i in range(15):  # todas desde la IP del servidor de la tienda
        assert _http(svc, fake, "tienda1", body={"amountMxn": 1, "reference": f"WC-T{i}"}, ip="5.5.5.5")[0] == 201


def test_cors_lists_store_headers():
    assert "x-store-token" in api.CORS["access-control-allow-headers"]
