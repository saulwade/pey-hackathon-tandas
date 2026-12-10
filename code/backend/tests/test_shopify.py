"""Bounty Shopify: HMAC de webhooks, session tokens, idempotencia, monto/moneda, QR para el cliente, marcar pagado
con transporte falso de la Admin API, fallos y conciliación. Corre en memoria y en DynamoDB (moto) vía `repo`.
Nunca llama a Shopify ni a Pey reales."""
import base64
import json
import time

import pytest

from handlers import shopify_api, webhook, wiring
from orders_core.service import OrdersService, store_token
from shopify_core import security as sec
from shopify_core.admin import ShopifyAdmin, ShopifyAdminError
from shopify_core.service import ShopifyConfig, ShopifyError, ShopifyService, normalize_graphql, parse_order_id
from tanda_core.service import TandaService
from .conftest import SECRET
from .test_orders import ev, sign

SHOP = "tienda-demo.myshopify.com"
CID = "client-id-123"
CSECRET = "shpss_test_secret_0123456789abcdef"
APP = "app-secret-test-con-longitud-suficiente-1234"
OID = "820982911946154508"
CONF = "XK9P2M7QA"


# ------------------------------------------------------------ Shopify falso
class FakeShopify:
    """Transporte falso de la Admin API: token por client credentials + GraphQL (order / orderMarkAsPaid)."""

    def __init__(self):
        self.orders = {}
        self.calls = []
        self.token_calls = 0
        self.fail = []          # cola de status a devolver en GraphQL (500, 429, 401...)
        self.mark_user_error = False

    def add(self, oid=OID, amount="1234.50", currency="MXN", status="PENDING", gateway="CoDi (pago con QR desde tu banco)",
            conf=CONF, cancelled=None):
        self.orders[str(oid)] = {"id": f"gid://shopify/Order/{oid}", "legacyResourceId": str(oid), "name": "#1001",
                                 "confirmationNumber": conf, "paymentGatewayNames": [gateway], "currencyCode": currency,
                                 "presentmentCurrencyCode": currency, "canMarkAsPaid": status == "PENDING",
                                 "cancelledAt": cancelled, "displayFinancialStatus": status, "test": False,
                                 "totalOutstandingSet": {"shopMoney": {"amount": amount if status == "PENDING" else "0.0",
                                                                       "currencyCode": currency}},
                                 "currentTotalPriceSet": {"shopMoney": {"amount": amount, "currencyCode": currency},
                                                          "presentmentMoney": {"amount": amount, "currencyCode": currency}},
                                 "customer": None}

    def __call__(self, method, url, headers, body, timeout):
        assert url.startswith(f"https://{SHOP}/admin/")
        if url.endswith("/admin/oauth/access_token"):
            self.token_calls += 1
            assert b"grant_type=client_credentials" in body and b"client_secret=" in body
            return 200, {"access_token": f"tok{self.token_calls}", "scope": "write_orders", "expires_in": 86399}
        assert "/admin/api/2026-10/graphql.json" in url and headers["X-Shopify-Access-Token"].startswith("tok")
        if self.fail:
            return self.fail.pop(0), {}
        req = json.loads(body)
        gid = (req["variables"].get("id") or req["variables"]["input"]["id"])
        oid = gid.rsplit("/", 1)[-1]
        self.calls.append(("mark" if "orderMarkAsPaid" in req["query"] else "get", oid))
        o = self.orders.get(oid)
        if "orderMarkAsPaid" in req["query"]:
            if self.mark_user_error or not o or not o["canMarkAsPaid"]:
                return 200, {"data": {"orderMarkAsPaid": {"userErrors": [{"field": ["id"], "message": "Order cannot be marked as paid."}],
                                                          "order": o}}}
            o.update(displayFinancialStatus="PAID", canMarkAsPaid=False)
            o["totalOutstandingSet"]["shopMoney"]["amount"] = "0.0"
            return 200, {"data": {"orderMarkAsPaid": {"userErrors": [], "order": o}}}
        return 200, {"data": {"order": o}}

    def marks(self):
        return [c for c in self.calls if c[0] == "mark"]


def rest_payload(oid=OID, amount="1234.50", currency="MXN", presentment=None, gateway="CoDi (pago con QR desde tu banco)",
                 financial="pending", conf=CONF):
    pres = presentment or currency
    return {"id": int(oid), "admin_graphql_api_id": f"gid://shopify/Order/{oid}", "name": "#1001",
            "currency": currency, "presentment_currency": pres, "financial_status": financial,
            "payment_gateway_names": [gateway], "confirmation_number": conf, "cancelled_at": None, "test": False,
            "current_total_price": amount, "total_price": amount,
            "current_total_price_set": {"shop_money": {"amount": amount, "currency_code": currency},
                                        "presentment_money": {"amount": amount, "currency_code": pres}},
            "email": "cliente@example.com", "customer": {"id": 42, "email": "cliente@example.com"}}


@pytest.fixture
def clock():
    return [time.time()]


@pytest.fixture
def shopify(repo, fake, clock):
    ids = iter(f"co{i}" for i in range(1, 500))
    orders = OrdersService(repo, fake, clock=lambda: clock[0], id_factory=lambda: next(ids), sleep=lambda s: None)
    fs = FakeShopify()
    admin = ShopifyAdmin(SHOP, client_id=CID, client_secret=CSECRET, transport=fs, clock=lambda: clock[0],
                         sleep=lambda s: None)
    svc = ShopifyService(repo, orders, ShopifyConfig(shop=SHOP, client_id=CID, client_secret=CSECRET,
                                                     pay_page_url="https://api.example.com/prod/shopify/pay"),
                         admin=admin, clock=lambda: clock[0])
    svc.fs = fs
    wiring.set_service(TandaService(repo, fake), {"PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    wiring.set_orders(orders)
    shopify_api.set_shopify(svc)
    yield svc
    shopify_api.set_shopify(None)
    wiring.set_orders(None)
    wiring.set_service(None, None)


def qr_calls(fake):
    return [c for c in fake.calls if c[0] == "qr"]


def hook_event(payload, *, topic="orders/create", secret=CSECRET, shop=SHOP, b64=False, hmac_override=None):
    raw = json.dumps(payload).encode()
    h = {"X-Shopify-Hmac-Sha256": hmac_override or sec.webhook_hmac(secret, raw), "X-Shopify-Topic": topic,
         "X-Shopify-Shop-Domain": shop, "X-Shopify-Webhook-Id": "wh-1", "X-Shopify-API-Version": "2026-10"}
    body = base64.b64encode(raw).decode() if b64 else raw.decode()
    return {"httpMethod": "POST", "path": "/shopify/webhooks", "headers": h, "body": body, "isBase64Encoded": b64}


def session(clock, **over):
    claims = {"dest": SHOP, "aud": CID, "exp": int(clock[0]) + 300, "nbf": int(clock[0]) - 1, "iat": int(clock[0]),
              "jti": "x"}
    claims.update(over)
    return sec.sign_session_token(CSECRET, claims)


def pay_req(order=OID, *, token=None, conf=CONF, t=None):
    q = {"order": order}
    if conf is not None:
        q["c"] = conf
    if t is not None:
        q["t"] = t
    h = {"Authorization": f"Bearer {token}"} if token else {}
    return {"httpMethod": "GET", "path": "/shopify/payment", "headers": h, "queryStringParameters": q,
            "requestContext": {"domainName": "api.example.com", "stage": "prod"}}


def call(event):
    r = shopify_api.lambda_handler(event)
    return r["statusCode"], (json.loads(r["body"]) if r["headers"]["content-type"].startswith("application/json") else r["body"]), r


# ================================================================ primitivas
def test_webhook_hmac_sobre_cuerpo_crudo():
    raw = b'{"id": 1, "total_price": "10.00"}'
    good = sec.webhook_hmac(CSECRET, raw)
    sec.verify_webhook(CSECRET, raw, good)
    for body, header, secret in ((raw + b" ", good, CSECRET), (raw, good, CSECRET + "x"), (raw, "", CSECRET),
                                 (raw, None, CSECRET), (raw, good, "CAMBIAR"), (raw, good[:-2] + "==", CSECRET)):
        with pytest.raises(sec.ShopifyAuthError):
            sec.verify_webhook(secret, body, header)


def test_session_token(clock):
    now = clock[0]
    ok = sec.verify_session_token(session(clock), secret=CSECRET, client_id=CID, shop=SHOP, now=now)
    assert ok["dest"] == SHOP
    sec.verify_session_token(session(clock, dest=f"https://{SHOP}"), secret=CSECRET, client_id=CID, shop=SHOP, now=now)
    bad = [session(clock, exp=int(now) - 60), session(clock, nbf=int(now) + 60), session(clock, aud="otra-app"),
           session(clock, dest="otra.myshopify.com"), sec.sign_session_token("otro-secreto-de-16-chars", {"dest": SHOP, "aud": CID, "exp": now + 60}),
           "a.b", "", "x" * 5000]
    head = base64.urlsafe_b64encode(b'{"alg":"none"}').decode().rstrip("=")
    body = base64.urlsafe_b64encode(json.dumps({"dest": SHOP, "aud": CID, "exp": now + 60}).encode()).decode().rstrip("=")
    bad.append(f"{head}.{body}.")
    for t in bad:
        with pytest.raises(sec.ShopifyAuthError):
            sec.verify_session_token(t, secret=CSECRET, client_id=CID, shop=SHOP, now=now)


def test_pay_token_y_order_id():
    t = sec.pay_token(CSECRET, SHOP, OID)
    sec.check_pay_token(CSECRET, SHOP, OID, t)
    for bad in (t[:-1] + ("0" if t[-1] != "0" else "1"), "", None, t + "0"):
        with pytest.raises(sec.ShopifyAuthError):
            sec.check_pay_token(CSECRET, SHOP, OID, bad)
    with pytest.raises(sec.ShopifyAuthError):  # otro pedido
        sec.check_pay_token(CSECRET, SHOP, "1", t)
    assert parse_order_id(f"gid://shopify/Order/{OID}") == OID == parse_order_id(int(OID))
    for bad in ("gid://shopify/Customer/1", "1;drop", "", None, "-1"):
        with pytest.raises(ShopifyError):
            parse_order_id(bad)


def test_store_id_valido_para_orders():
    import re
    sid = ShopifyConfig(shop="mi-tienda-con-un-nombre-muy-pero-muy-largo-de-verdad.myshopify.com").store_id
    assert re.match(r"^[A-Za-z0-9_-]{3,40}$", sid)


# ================================================================ webhooks
def test_orders_create_crea_qr_por_monto_exacto_e_idempotente(shopify, fake):
    code, body, _ = call(hook_event(rest_payload()))
    assert code == 200 and body["status"] == "awaiting_payment" and body["amountCents"] == 123450
    assert len(qr_calls(fake)) == 1 and qr_calls(fake)[0][1] == 1234.5
    # Shopify reintenta (mismo pedido, incluso otro webhook-id) -> no hay segundo QR
    code, body, _ = call(hook_event(rest_payload()))
    assert code == 200 and body["status"] == "duplicate" and len(qr_calls(fake)) == 1
    rec = shopify.store.get(f"SHOPORDER#{SHOP}#{OID}", "META")
    assert rec["reference"] == f"SH-{OID}-123450" and rec["amount_cents"] == 123450
    # sin datos personales del cliente en el registro
    assert "cliente@example.com" not in json.dumps(rec) and CONF not in json.dumps(rec)


def test_webhook_base64_y_rechazos(shopify, fake):
    assert call(hook_event(rest_payload(), b64=True))[0] == 200
    assert call(hook_event(rest_payload(), secret="otro-secreto-cualquiera"))[0] == 401
    assert call(hook_event(rest_payload(), hmac_override="AAAA"))[0] == 401
    e = hook_event(rest_payload()); e["headers"].pop("X-Shopify-Hmac-Sha256")
    assert call(e)[0] == 401
    e = hook_event(rest_payload()); e["body"] = "x" * (600 * 1024)
    assert call(e)[0] == 413
    e = {"httpMethod": "POST", "path": "/shopify/webhooks", "headers": {}, "body": "%%%", "isBase64Encoded": True}
    assert call(e)[0] == 400
    # firmado pero de otra tienda -> 200 ignorado (no reintentar), sin QR nuevo
    n = len(qr_calls(fake))
    code, body, _ = call(hook_event(rest_payload(oid="5"), shop="otra.myshopify.com"))
    assert code == 200 and body["reason"] == "other_shop" and len(qr_calls(fake)) == n


@pytest.mark.parametrize("kw,reason", [
    ({"currency": "USD"}, "currency"),
    ({"presentment": "USD"}, "currency"),
    ({"gateway": "Transferencia bancaria"}, "other_gateway"),
    ({"financial": "paid"}, "financial_status"),
    ({"amount": "0.00"}, "amount"),
    ({"amount": "50000.01"}, "amount"),
    ({"amount": "12.345"}, "amount"),
])
def test_pedidos_no_cobrables_se_ignoran_sin_qr(shopify, fake, kw, reason):
    code, body, _ = call(hook_event(rest_payload(**kw)))
    assert code == 200 and body == {"status": "ignored", "reason": reason}
    assert qr_calls(fake) == []
    # el cliente no ve nada (la extensión no se pinta)
    code, body, _ = call(pay_req(token=session_now(shopify)))
    assert code == 200 and body == {"status": "not_applicable"}


def session_now(svc):
    now = svc.clock()
    return sec.sign_session_token(CSECRET, {"dest": SHOP, "aud": CID, "exp": now + 300, "nbf": now - 1})


def test_cumplimiento_y_temas_desconocidos(shopify):
    for topic in ("customers/data_request", "customers/redact", "shop/redact"):
        assert call(hook_event({"shop_domain": SHOP}, topic=topic))[1]["status"] == "ok"
    assert call(hook_event({"id": 1}, topic="products/update"))[1]["status"] == "ignored"


def test_pey_caido_al_crear_qr_no_rompe_el_webhook(shopify, fake):
    from tanda_core.pey_client import PeyError

    def boom(*a, **k):
        raise PeyError(503, "SERVICE_UNAVAILABLE")
    real = fake.create_qr
    fake.create_qr = boom
    code, body, _ = call(hook_event(rest_payload()))
    assert code == 200 and body["status"] == "awaiting_payment"
    fake.create_qr = real
    code, body, _ = call(pay_req(token=session_now(shopify)))  # se crea al abrir la página
    assert code == 200 and body["status"] == "pending" and body["qrString"]


# ================================================================ QR para el cliente
def test_extension_ve_qr_con_session_token_y_numero_de_confirmacion(shopify, fake):
    call(hook_event(rest_payload()))
    code, body, r = call(pay_req(token=session_now(shopify)))
    assert code == 200 and r["headers"]["access-control-allow-origin"] == "*"
    assert body["status"] == "pending" and body["amountCents"] == 123450 and body["amountMxn"] == "1234.50"
    assert body["qrString"] and body["orderName"] == "#1001"
    assert body["payUrl"].startswith("https://api.example.com/prod/shopify/pay?order=")
    assert len(qr_calls(fake)) == 1  # reutiliza el QR del webhook
    # sin token, token de otra app, o número de confirmación equivocado -> 401 (no se puede enumerar pedidos)
    assert call(pay_req(token=None))[0] == 401
    assert call(pay_req(token=sec.sign_session_token(CSECRET, {"dest": SHOP, "aud": "otra", "exp": time.time() + 60})))[0] == 401
    assert call(pay_req(token=session_now(shopify), conf="NOPE"))[0] == 401
    assert call(pay_req(token=session_now(shopify), conf=None))[0] == 401
    assert call(pay_req(order="abc", token=session_now(shopify)))[0] == 400
    # página hospedada con el token del enlace
    t = body["payUrl"].split("&t=")[1]
    code, b2, _ = call(pay_req(conf=None, t=t))
    assert code == 200 and b2["qrString"] == body["qrString"]
    assert call(pay_req(conf=None, t="0" * 32))[0] == 401


def test_rechazos_dejan_motivo_en_log_sin_secretos(shopify, fake, capsys):
    call(hook_event(rest_payload()))
    capsys.readouterr()
    assert call(pay_req(token=session_now(shopify), conf="NOPE"))[0] == 401
    out = capsys.readouterr().out
    assert "confirmation_mismatch" in out and "shopify_request_denied" in out and "NOPE" not in out
    assert call(pay_req(token=sec.sign_session_token(CSECRET, {"dest": SHOP, "aud": "otra", "exp": time.time() + 60})))[0] == 401
    out = capsys.readouterr().out
    assert "shopify_auth_denied" in out and CSECRET not in out


def test_token_vencido_registra_desfase_y_consulta_no_pide_customer(shopify, fake, capsys):
    from shopify_core import admin as A
    assert "customer" not in A.Q_ORDER  # requiere read_customers: la app no lo pide
    call(hook_event(rest_payload()))
    capsys.readouterr()
    # Shopify reusa tokens con exp vencido: se aceptan si se emitieron hace < 24 h (firma/aud/dest igual se exigen)
    reused = sec.sign_session_token(CSECRET, {"dest": SHOP, "aud": CID, "exp": time.time() - 900, "iat": time.time() - 1200})
    assert call(pay_req(token=reused))[0] == 200
    assert call(pay_req(token=reused, conf="NOPE"))[0] == 401
    old = sec.sign_session_token(CSECRET, {"dest": SHOP, "aud": CID, "exp": time.time() - 90000, "iat": time.time() - 90300})
    assert call(pay_req(token=old))[0] == 401
    futuro = sec.sign_session_token(CSECRET, {"dest": SHOP, "aud": CID, "exp": time.time() + 9000, "iat": time.time() + 3600})
    assert call(pay_req(token=futuro))[0] == 401
    sin_iat = sec.sign_session_token(CSECRET, {"dest": SHOP, "aud": CID, "exp": time.time() + 60})
    assert call(pay_req(token=sin_iat))[0] == 401
    out = capsys.readouterr().out
    assert '"reason": "expired"' in out and '"since_exp": 8999' in out and CSECRET not in out


def test_webhook_tardio_extension_consulta_admin_api(shopify, fake):
    shopify.fs.add()
    code, body, _ = call(pay_req(token=session_now(shopify)))  # aún no llegó orders/create
    assert code == 200 and body["status"] == "pending" and body["amountCents"] == 123450
    assert ("get", OID) in shopify.fs.calls and shopify.fs.token_calls == 1
    code, body, _ = call(hook_event(rest_payload()))  # llega después: duplicado, sin QR extra
    assert body["status"] == "duplicate" and len(qr_calls(fake)) == 1
    # pedido inexistente en Shopify -> 404
    assert call(pay_req(order="999", token=session_now(shopify)))[0] == 404


def test_admin_caida_en_consulta_da_503(shopify):
    shopify.fs.fail = [500, 500, 500]
    assert call(pay_req(token=session_now(shopify)))[0] == 503


def test_qr_vencido_genera_uno_nuevo_y_el_pago_del_nuevo_marca(shopify, fake, clock):
    call(hook_event(rest_payload()))
    first = call(pay_req(token=session_now(shopify)))[1]
    clock[0] += 3600 + 300
    second = call(pay_req(token=session_now(shopify)))[1]
    assert second["status"] == "pending" and second["qrString"] != first["qrString"] and len(qr_calls(fake)) == 2
    rec = shopify.store.get(f"SHOPORDER#{SHOP}#{OID}", "META")
    shopify.fs.add()
    _, b = ev(fake, rec["codi_order_id"], tx="TX2", amount=1234.5)
    fake.transactions["TX2"]["payableType"] = "API_CODI_QR"
    fake.transactions["TX2"]["payableId"] = shopify.store.get(f"ORDER#{rec['codi_order_id']}", "META")["qr_id"]
    w = webhook.lambda_handler({"headers": sign(b, "TX2"), "body": b})
    assert w["statusCode"] == 200 and json.loads(w["body"])["status"] == "paid"
    assert shopify.fs.marks() == [("mark", OID)]


# ================================================================ marcar pagado
def _pay(shopify, fake, tx="T1", amount=1234.5):
    rec = shopify.store.get(f"SHOPORDER#{SHOP}#{OID}", "META")
    _, b = ev(fake, rec["codi_order_id"], tx=tx, amount=amount)
    return webhook.lambda_handler({"headers": sign(b, tx), "body": b})


def test_pago_pey_marca_pedido_pagado_en_shopify_una_vez(shopify, fake):
    shopify.fs.add()
    call(hook_event(rest_payload()))
    w = _pay(shopify, fake)
    assert w["statusCode"] == 200 and json.loads(w["body"])["status"] == "paid"
    assert shopify.fs.marks() == [("mark", OID)]
    assert shopify.fs.orders[OID]["displayFinancialStatus"] == "PAID"
    rec = shopify.store.get(f"SHOPORDER#{SHOP}#{OID}", "META")
    assert rec["status"] == "marked" and rec["marked_at"]
    # Pey reintenta el webhook -> duplicado, sin segunda mutación
    _pay(shopify, fake)
    assert len(shopify.fs.marks()) == 1
    # el cliente ve "pagado" y ya no recibe QR
    code, body, _ = call(pay_req(token=session_now(shopify)))
    assert body["status"] == "paid" and "qrString" not in body
    # el token del Admin API se pidió una vez y nunca aparece en la respuesta
    assert shopify.fs.token_calls == 1


def test_monto_distinto_no_marca(shopify, fake):
    shopify.fs.add()
    call(hook_event(rest_payload()))
    w = _pay(shopify, fake, amount=1234.0)
    assert json.loads(w["body"])["status"] == "mismatch" and shopify.fs.marks() == []


def test_pedido_editado_o_cancelado_va_a_revision(shopify, fake):
    shopify.fs.add(amount="999.00")  # el comercio editó el pedido: saldo pendiente != monto cobrado
    call(hook_event(rest_payload()))
    _pay(shopify, fake)
    rec = shopify.store.get(f"SHOPORDER#{SHOP}#{OID}", "META")
    assert rec["status"] == "needs_review" and rec["last_error"] == "outstanding_mismatch" and shopify.fs.marks() == []
    assert shopify.reconcile()["needsReview"] == [{"orderId": OID, "reason": "outstanding_mismatch"}]


def test_cancelado_antes_de_pagar_y_pagado_despues(shopify, fake):
    shopify.fs.add(cancelled="2026-12-07T10:00:00Z")
    call(hook_event(rest_payload()))
    assert call(hook_event({"id": int(OID)}, topic="orders/cancelled"))[1]["status"] == "cancelled"
    assert call(pay_req(token=session_now(shopify)))[1]["status"] == "cancelled"
    _pay(shopify, fake)  # alguien pagó el QR viejo: dinero real -> revisión humana, nunca se ignora
    rec = shopify.store.get(f"SHOPORDER#{SHOP}#{OID}", "META")
    assert rec["status"] == "needs_review" and rec["last_error"] == "cancelled_after_payment" and shopify.fs.marks() == []


def test_ya_pagado_en_shopify_no_repite_mutacion(shopify, fake):
    shopify.fs.add(status="PAID")
    call(hook_event(rest_payload()))
    _pay(shopify, fake)
    assert shopify.fs.marks() == []
    assert shopify.store.get(f"SHOPORDER#{SHOP}#{OID}", "META")["status"] == "marked"


def test_falla_de_shopify_queda_para_conciliacion_y_se_recupera(shopify, fake, clock):
    shopify.fs.add()
    call(hook_event(rest_payload()))
    shopify.fs.fail = [503, 503, 503]
    w = _pay(shopify, fake)
    assert w["statusCode"] == 200  # el webhook de Pey NO falla: el pago ya quedó registrado
    rec = shopify.store.get(f"SHOPORDER#{SHOP}#{OID}", "META")
    assert rec["status"] == "mark_failed" and rec["last_error"] == "http_error"
    assert shopify.store.get(f"SHOPSYNC#{SHOP}", OID)["status"] == "mark_failed"
    # conciliación por la ruta protegida con el token de tienda
    sid = shopify.cfg.store_id
    rq = {"httpMethod": "POST", "path": "/shopify/reconcile", "headers": {"X-Store-Id": sid, "X-Store-Token": "x"}}
    assert call(rq)[0] == 401
    rq["headers"]["X-Store-Token"] = store_token(APP, sid)
    code, body, _ = call(rq)
    assert code == 200 and body["retried"][0]["status"] == "marked"
    assert shopify.store.get(f"SHOPSYNC#{SHOP}", OID)["status"] == "marked"
    assert call(rq)[1]["retried"] == []  # ya nada pendiente


def test_user_error_y_tope_de_intentos(shopify, fake):
    shopify.fs.add()
    call(hook_event(rest_payload()))
    shopify.fs.mark_user_error = True
    _pay(shopify, fake)
    rec = shopify.store.get(f"SHOPORDER#{SHOP}#{OID}", "META")
    assert rec["status"] == "mark_failed" and rec["last_error"] == "user_error"
    for _ in range(10):
        shopify.reconcile()
    rec = shopify.store.get(f"SHOPORDER#{SHOP}#{OID}", "META")
    assert rec["status"] == "needs_review" and rec["last_error"] == "too_many_attempts"
    assert len(shopify.fs.marks()) <= 8


def test_token_401_se_renueva_una_vez(shopify, fake):
    shopify.fs.add()
    shopify.admin.get_order(OID)
    shopify.fs.fail = [401]
    assert shopify.admin.get_order(OID)["name"] == "#1001"
    assert shopify.fs.token_calls == 2
    shopify.fs.fail = [400]
    with pytest.raises(ShopifyAdminError):
        shopify.admin.get_order(OID)


def test_token_fijo_legacy_y_errores_graphql(clock):
    seen = []

    def t(method, url, headers, body, timeout):
        seen.append(headers.get("X-Shopify-Access-Token"))
        return 200, {"errors": [{"message": "Throttled", "extensions": {"code": "THROTTLED"}}]}
    a = ShopifyAdmin(SHOP, static_token="shpat_legacy", transport=t, sleep=lambda s: None, attempts=2)
    with pytest.raises(ShopifyAdminError) as e:
        a.get_order(1)
    assert e.value.code == "throttled" and seen == ["shpat_legacy", "shpat_legacy"]
    with pytest.raises(ValueError):
        ShopifyAdmin("evil.com/x", static_token="x")
    with pytest.raises(ShopifyAdminError):
        ShopifyAdmin(SHOP, transport=t).get_order(1)  # sin credenciales


def test_orden_que_no_es_de_shopify_no_toca_shopify(shopify, fake):
    o = shopify.orders.create_order("tienda-woo", 250, "WC-1")
    _, b = ev(fake, o["orderId"], tx="TW", amount=250.0)
    w = webhook.lambda_handler({"headers": sign(b, "TW"), "body": b})
    assert json.loads(w["body"])["status"] == "paid" and shopify.fs.calls == []


def test_normalize_graphql():
    fs = FakeShopify()
    fs.add()
    n = normalize_graphql(fs.orders[OID])
    assert n["order_id"] == OID and n["currency"] == "MXN" and n["financial"] == "pending" and n["amount"] == "1234.50"


# ================================================================ página hospedada / config
def test_pagina_hospedada_con_csp_estricta(shopify):
    r = shopify_api.lambda_handler({"httpMethod": "GET", "path": "/shopify/pay"})
    csp = r["headers"]["content-security-policy"]
    assert r["statusCode"] == 200 and "script-src 'self'" in csp and "'unsafe-inline'" not in csp
    assert "frame-ancestors 'none'" in csp and '<script src="pay.js">' in r["body"]
    js = shopify_api.lambda_handler({"httpMethod": "GET", "path": "/shopify/pay.js"})
    assert js["statusCode"] == 200 and "textContent" in js["body"] and "innerHTML" not in js["body"]
    assert shopify_api.lambda_handler({"httpMethod": "OPTIONS", "path": "/shopify/payment"})["statusCode"] == 204
    assert shopify_api.lambda_handler({"httpMethod": "GET", "path": "/shopify/nada"})["statusCode"] == 404


def test_sin_configurar_responde_503(monkeypatch):
    shopify_api.set_shopify(None)
    monkeypatch.delenv("SHOPIFY_SHOP", raising=False)
    r = shopify_api.lambda_handler(pay_req(token="x"))
    assert r["statusCode"] == 503 and r["headers"]["access-control-allow-origin"] == "*"


def test_secretos_marcador_se_tratan_como_vacios(monkeypatch):
    monkeypatch.setattr(shopify_api, "_shopify_secrets", None)
    monkeypatch.delenv("SHOPIFY_SECRET_ARN", raising=False)
    monkeypatch.setenv("SHOPIFY_CLIENT_ID", "CAMBIAR")
    monkeypatch.setenv("SHOPIFY_CLIENT_SECRET", "corto")
    s = shopify_api._secrets()
    assert s["SHOPIFY_CLIENT_ID"] == "" and s["SHOPIFY_CLIENT_SECRET"] == ""
    monkeypatch.setattr(shopify_api, "_shopify_secrets", None)
