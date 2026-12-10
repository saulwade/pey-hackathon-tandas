"""Revisión adversaria (9 dic 2026) del bounty Shopify: ids OrderIdentity de la página de gracias, registro de pedidos
ajenos vía Admin API, cancelación con webhook de Pey perdido, cobros dobles/montos distintos invisibles para la tienda
y tokens no ASCII. Memoria + DynamoDB (moto) vía `repo`. Sin red."""
import json

import pytest

from handlers import webhook
from shopify_core import security as sec
from shopify_core.service import ShopifyError, parse_order_id, parse_order_ref
from .test_orders import ev, sign
from .test_shopify import (CONF, OID, SHOP, CSECRET, FakeShopify, call, hook_event, pay_req, qr_calls, rest_payload,
                           session_now, shopify, clock)  # noqa: F401 (fixtures)


class FakeShopifyConf(FakeShopify):
    """Agrega la búsqueda orders(query: "confirmation_number:...") (Admin GraphQL 2026-10)."""

    def __call__(self, method, url, headers, body, timeout):
        if body and not url.endswith("/admin/oauth/access_token"):
            req = json.loads(body)
            if "orders(first:" in req["query"]:
                conf = req["variables"]["q"].split(":", 1)[1]
                self.calls.append(("search", conf))
                return 200, {"data": {"orders": {"nodes": [o for o in self.orders.values()
                                                            if o["confirmationNumber"] == conf]}}}
        return super().__call__(method, url, headers, body, timeout)


@pytest.fixture
def shop2(shopify):
    fs = FakeShopifyConf()
    shopify.admin._transport = fs
    shopify.fs = fs
    return shopify


def _rec(svc, oid=OID):
    return svc.store.get(f"SHOPORDER#{SHOP}#{oid}", "META")


# ------------------------------------------------------------- OrderIdentity
def test_parse_order_ref_acepta_order_identity():
    assert parse_order_ref(f"gid://shopify/OrderIdentity/{OID}") == (OID, True)
    assert parse_order_ref(f"gid://shopify/Order/{OID}") == (OID, False)
    assert parse_order_id(f"gid://shopify/OrderIdentity/{OID}") == OID
    for bad in ("gid://shopify/OrderIdentityX/1", "gid://shopify/Checkout/1", "gid://shopify/OrderIdentity/"):
        with pytest.raises(ShopifyError):
            parse_order_ref(bad)


def test_gracias_con_order_identity_mismo_numero(shop2, fake):
    call(hook_event(rest_payload()))
    code, body, _ = call(pay_req(order=f"gid://shopify/OrderIdentity/{OID}", token=session_now(shop2)))
    assert code == 200 and body["status"] == "pending" and f"order={OID}&" in body["payUrl"]


def test_order_identity_distinto_se_resuelve_por_confirmacion_sin_admin(shop2, fake):
    call(hook_event(rest_payload()))
    code, body, _ = call(pay_req(order="gid://shopify/OrderIdentity/555", token=session_now(shop2)))
    assert code == 200 and body["status"] == "pending" and f"order={OID}&" in body["payUrl"]
    assert shop2.fs.calls == []  # índice propio: sin llamadas a la Admin API en cada sondeo
    # con otro número de confirmación no se revela nada
    assert call(pay_req(order="gid://shopify/OrderIdentity/555", token=session_now(shop2), conf="OTRO123"))[0] in (401, 404)


def test_order_identity_distinto_sin_webhook_busca_por_confirmacion(shop2, fake):
    shop2.fs.add()
    code, body, _ = call(pay_req(order="gid://shopify/OrderIdentity/555", token=session_now(shop2)))
    assert code == 200 and body["status"] == "pending" and ("search", CONF) in shop2.fs.calls
    assert _rec(shop2)["status"] == "awaiting_payment" and _rec(shop2, "555") is None
    # el id Order normal NO usa la búsqueda por confirmación (no hay redirección a otro pedido)
    assert call(pay_req(order="999", token=session_now(shop2)))[0] == 404


def test_session_token_sin_confirmacion_correcta_no_registra_ni_cobra(shop2, fake):
    shop2.fs.add()  # pedido CoDi real de OTRO cliente; su webhook aún no llega
    code, _, _ = call(pay_req(token=session_now(shop2), conf="ADIVINO1"))
    assert code in (401, 404)
    assert _rec(shop2) is None and qr_calls(fake) == []  # antes: se registraba y se creaba un QR en Pey


# ------------------------------------------------------------- cancelación
def test_cancelado_con_webhook_de_pey_perdido_va_a_revision(shopify, fake):
    shopify.fs.add()
    call(hook_event(rest_payload()))
    codi = shopify.store.get(f"ORDER#{_rec(shopify)['codi_order_id']}", "META")
    tx = {"id": "TLOST", "status": "PAID", "amount": 1234.5, "datePaid": int(shopify.clock()),
          "payableType": "API_CODI_QR", "payableId": codi["qr_id"]}
    fake.transactions["TLOST"] = tx
    fake.qr_transactions[codi["qr_id"]] = [tx]  # Pey cobró; su webhook nunca llegó
    body = call(hook_event({"id": int(OID)}, topic="orders/cancelled"))[1]
    rec = _rec(shopify)
    assert body["status"] == "needs_review" and rec["last_error"] == "cancelled_after_payment"


# ------------------------------------------------------------- dinero que la tienda no veía
def test_pago_del_qr_vencido_y_del_nuevo_se_reporta(shopify, fake, clock):
    shopify.fs.add()
    call(hook_event(rest_payload()))
    old = _rec(shopify)["codi_order_id"]
    clock[0] += 3600 + 300
    call(pay_req(token=session_now(shopify)))  # QR nuevo
    new = _rec(shopify)["codi_order_id"]
    assert new != old

    def pay(codi_oid, tx):
        _, b = ev(fake, codi_oid, tx=tx, amount=1234.5)
        fake.transactions[tx].update(payableType="API_CODI_QR",
                                     payableId=shopify.store.get(f"ORDER#{codi_oid}", "META")["qr_id"])
        return json.loads(webhook.lambda_handler({"headers": sign(b, tx), "body": b})["body"])

    assert pay(old, "TOLD")["status"] in ("paid", "paid_late")
    assert _rec(shopify)["status"] == "marked" and len(shopify.fs.marks()) == 1
    assert pay(new, "TNEW")["status"] == "paid"
    assert len(shopify.fs.marks()) == 1
    assert {"orderId": OID, "reason": "duplicate_payment"} in shopify.reconcile()["needsReview"]


def test_monto_distinto_queda_en_conciliacion_sin_cambiar_el_pedido(shopify, fake):
    shopify.fs.add()
    call(hook_event(rest_payload()))
    rec = _rec(shopify)
    _, b = ev(fake, rec["codi_order_id"], tx="TPART", amount=1000.0)
    assert json.loads(webhook.lambda_handler({"headers": sign(b, "TPART"), "body": b})["body"])["status"] == "mismatch"
    assert {"orderId": OID, "reason": "codi_amount_mismatch"} in shopify.reconcile()["needsReview"]
    assert _rec(shopify)["status"] == "awaiting_payment" and shopify.fs.marks() == []
    assert call(pay_req(token=session_now(shopify)))[1]["status"] == "pending"  # el cliente puede pagar el monto exacto


# ------------------------------------------------------------- tokens no ASCII
def test_pay_token_no_ascii_es_401_no_500(shopify):
    call(hook_event(rest_payload()))
    with pytest.raises(sec.ShopifyAuthError):
        sec.check_pay_token(CSECRET, SHOP, OID, "é" * 32)
    assert call(pay_req(conf=None, t="é" * 32))[0] == 401
