"""Shopify ↔ CoDi (Pey). Flujo:

1. La tienda tiene un método de pago MANUAL llamado p. ej. "CoDi (pago con QR desde tu banco)". El pedido nace
   `pending` en Shopify.
2. Webhook `orders/create` (HMAC verificado) -> `ingest()`: si el método es CoDi, la moneda es MXN (tienda y
   presentación) y el pedido está pendiente, se guarda un registro y se crea (de una vez, best effort) la orden CoDi
   con `OrdersService.create_order(store, monto exacto, referencia "SH-<pedido>-<centavos>")`. Idempotente: Shopify
   reintenta webhooks; el registro se crea con PutItem condicional y la orden CoDi se reutiliza por referencia.
3. El cliente ve el QR en la página de gracias / estado del pedido (extensión) o en la página hospedada:
   `payment()` devuelve el QR vigente (o uno nuevo si venció; nunca si ya se pagó o se canceló).
4. Pey confirma el pago (webhook firmado + GET /transaction + amarre por payableId, todo en OrdersService) ->
   `on_codi_result()` -> `sync_paid()` marca el pedido pagado en Shopify con `orderMarkAsPaid`, tras releer el
   pedido (saldo pendiente == monto cobrado, MXN, no cancelado, no pagado ya). Si falla: queda en el índice de
   conciliación (`SHOPSYNC#`) con evento `shopify_mark_failed`; `reconcile()` reintenta (acotado).

Ítems DynamoDB (misma tabla; solo Get/Put condicional/Query, sin Scan ni Delete):
  SHOPORDER#<shop>#<orderId> / META   registro del pedido (sin datos personales: ni nombre, ni correo, ni dirección)
  SHOPCODI#<codiOrderId>     / META   orden CoDi -> pedido Shopify
  SHOPSYNC#<shop>            / <orderId>  pendientes de marcar / para revisión humana
"""
from __future__ import annotations

import hashlib
import hmac
import re
import time
from dataclasses import dataclass
from typing import Callable, Optional

from orders_core.service import OrderError, OrdersService, parse_amount_cents
from tanda_core.logs import log

from .admin import ShopifyAdmin, ShopifyAdminError
from .security import ShopifyAuthError, check_pay_token, pay_token, token_time_skew, verify_session_token

MAX_MARK_ATTEMPTS = 8
SYNC_STALE_SECONDS = 60
CHECKOUT_TOKEN_MAX_AGE = 24 * 3600  # ver verify_session_token(max_age=...)
# Order (Admin API, estado del pedido) u OrderIdentity (página de gracias: shopify.orderConfirmation.order.id).
# shopify.dev solo dice que ese id "corresponde al pedido en la Admin API"; no documenta que el número de
# OrderIdentity sea el id del Order. Por eso un id OrderIdentity es solo una pista: la autorización siempre exige
# el número de confirmación y, si no cuadra, se resuelve por ese número (índice propio o búsqueda en la Admin API).
_GID_RE = re.compile(r"^(?:gid://shopify/(Order|OrderIdentity)/)?([0-9]{1,20})$")
_CONF_RE = re.compile(r"^[A-Za-z0-9]{1,32}$")


class ShopifyError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class ShopifyConfig:
    shop: str                       # mi-tienda.myshopify.com
    client_id: str = ""
    client_secret: str = ""         # verifica webhooks y session tokens; deriva la clave del enlace de pago
    gateway_match: str = "codi"     # subcadena (sin mayúsculas) del nombre del método de pago manual
    pay_page_url: str = ""          # p. ej. https://<api>/prod/shopify/pay  (vacío = no se ofrece enlace)

    @property
    def store_id(self) -> str:
        return ("shopify-" + re.sub(r"[^a-z0-9-]", "-", self.shop.split(".", 1)[0].lower()))[:40]


def parse_order_ref(value) -> tuple:
    """-> (id numérico, es_OrderIdentity)."""
    m = _GID_RE.match(str(value or "").strip())
    if not m:
        raise ShopifyError("bad_order_id")
    return str(int(m.group(2))), m.group(1) == "OrderIdentity"


def parse_order_id(value) -> str:
    return parse_order_ref(value)[0]


def _cents_text(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _money(bag, which="shop_money") -> tuple:
    m = bag.get(which) if isinstance(bag, dict) else None
    return (m.get("amount"), m.get("currency_code")) if isinstance(m, dict) else (None, None)


def normalize_rest(p: dict) -> dict:
    """Payload REST del webhook orders/create (campos de la referencia 2026-10)."""
    amount, cur = _money(p.get("current_total_price_set"))
    p_amount, p_cur = _money(p.get("current_total_price_set"), "presentment_money")
    cust = p.get("customer") if isinstance(p.get("customer"), dict) else {}
    return {"order_id": p.get("id"), "name": p.get("name"), "gateways": p.get("payment_gateway_names") or [],
            "currency": cur or p.get("currency"), "presentment": p_cur or p.get("presentment_currency"),
            "amount": amount if amount is not None else p.get("current_total_price", p.get("total_price")),
            "financial": str(p.get("financial_status") or "").lower(), "cancelled": bool(p.get("cancelled_at")),
            "confirmation": p.get("confirmation_number"), "customer": cust.get("id"), "test": bool(p.get("test"))}


def normalize_graphql(o: dict) -> dict:
    """Order de la GraphQL Admin API (consulta Q_ORDER)."""
    cur = (o.get("currentTotalPriceSet") or {})
    shop_m, pres_m = cur.get("shopMoney") or {}, cur.get("presentmentMoney") or {}
    cust = o.get("customer") or {}
    cid = str(cust.get("id") or "").rsplit("/", 1)[-1] or None
    return {"order_id": o.get("legacyResourceId"), "name": o.get("name"), "gateways": o.get("paymentGatewayNames") or [],
            "currency": shop_m.get("currencyCode") or o.get("currencyCode"),
            "presentment": pres_m.get("currencyCode") or o.get("presentmentCurrencyCode"),
            "amount": shop_m.get("amount"), "financial": str(o.get("displayFinancialStatus") or "").lower(),
            "cancelled": bool(o.get("cancelledAt")), "confirmation": o.get("confirmationNumber"),
            "customer": cid, "test": bool(o.get("test"))}


def _to_cents_exact(amount) -> Optional[int]:
    """'1234.5' / '1234.50' / 1234.5 -> 123450. GraphQL Decimal puede venir como '1234.5'."""
    try:
        return parse_amount_cents(str(amount), 10 ** 12)
    except OrderError:
        return None


class ShopifyService:
    def __init__(self, repo, orders: OrdersService, config: ShopifyConfig, *,
                 admin: Optional[ShopifyAdmin] = None, admin_factory: Optional[Callable[[], ShopifyAdmin]] = None,
                 clock: Callable[[], float] = time.time):
        self.repo, self.orders, self.cfg, self.clock = repo, orders, config, clock
        self.store = orders.store  # OrdersStore: get/put/put_unique/replace_if sobre la misma tabla
        self._admin, self._admin_factory = admin, admin_factory

    @property
    def admin(self) -> ShopifyAdmin:
        if self._admin is None:
            if self._admin_factory is None:
                raise ShopifyAdminError("not_configured")
            self._admin = self._admin_factory()
        return self._admin

    # claves
    def _rk(self, oid: str) -> tuple: return (f"SHOPORDER#{self.cfg.shop}#{oid}", "META")
    @staticmethod
    def _ck(codi_oid: str) -> tuple: return (f"SHOPCODI#{codi_oid}", "META")
    def _sk(self, oid: str) -> tuple: return (f"SHOPSYNC#{self.cfg.shop}", str(oid))
    def _confk(self, conf_hash: str) -> tuple: return (f"SHOPCONF#{self.cfg.shop}#{conf_hash}", "META")

    def _now(self) -> int: return int(self.clock())

    def _save(self, rec: dict) -> None:
        rec["updated_at"] = self._now()
        self.store.put(*self._rk(rec["order_id"]), "shopify_order", rec)

    def _sync_index(self, rec: dict) -> None:
        self.store.put(*self._sk(rec["order_id"]), "shopify_sync",
                       {"order_id": rec["order_id"], "status": rec["status"], "attempts": rec.get("mark_attempts", 0),
                        "at": self._now(), "reason": rec.get("last_error")})

    # ===================================================== 1. webhooks Shopify
    def handle_webhook(self, topic: str, shop_domain: str, payload) -> dict:
        """Llamar SOLO después de verificar el HMAC (handlers/shopify_api.py)."""
        if (shop_domain or "").lower() != self.cfg.shop:
            log("shopify_webhook_other_shop", "warning")
            return {"status": "ignored", "reason": "other_shop"}
        if topic in ("customers/data_request", "customers/redact", "shop/redact"):
            # Temas de cumplimiento: no guardamos datos personales del cliente (solo id de pedido y montos).
            return {"status": "ok", "reason": "no_customer_data_stored"}
        if not isinstance(payload, dict):
            raise ShopifyError("bad_payload")
        if topic == "orders/create":
            return self.ingest(normalize_rest(payload), source="webhook")
        if topic == "orders/cancelled":
            return self.cancelled(payload.get("id"))
        return {"status": "ignored", "reason": "topic"}

    def ingest(self, n: dict, *, source: str) -> dict:
        try:
            oid = parse_order_id(n.get("order_id"))
        except ShopifyError:
            return {"status": "ignored", "reason": "bad_order_id"}
        existing = self.store.get(*self._rk(oid))
        if existing:
            if existing["status"] == "awaiting_payment" and not existing.get("codi_order_id"):
                self._try_create_codi(existing)
            return {"status": "duplicate", "orderStatus": existing["status"]}
        name = str(n.get("name") or "")[:40]
        reason = None
        gws = [str(g).lower() for g in n.get("gateways") or [] if isinstance(g, str)]
        if not any(self.cfg.gateway_match in g for g in gws):
            reason = "other_gateway"
        elif str(n.get("currency") or "").upper() != "MXN" or str(n.get("presentment") or "MXN").upper() != "MXN":
            reason = "currency"  # CoDi solo cobra MXN: nunca convertimos
        elif n.get("cancelled"):
            reason = "cancelled"
        elif n.get("financial") not in ("pending", ""):
            reason = "financial_status"
        cents = _to_cents_exact(n.get("amount")) if reason is None else None
        if reason is None and (cents is None or cents > self.orders.max_cents):
            reason = "amount"
        conf = n.get("confirmation")
        conf_hash = _h(str(conf)) if conf else None
        rec = {"order_id": oid, "shop": self.cfg.shop, "name": name, "created_at": self._now(), "source": source,
               "test": bool(n.get("test")), "confirmation_hash": conf_hash}
        if reason:
            rec.update(status="ignored", reason=reason)
            if self.store.put_unique(*self._rk(oid), "shopify_order", rec):
                self._index_conf(conf_hash, oid)
                log("shopify_order_ignored", "warning" if reason in ("currency", "amount") else "info",
                    order=name, reason=reason)
            return {"status": "ignored", "reason": reason}
        rec.update(status="awaiting_payment", amount_cents=cents, currency="MXN",
                   customer=str(n.get("customer")) if n.get("customer") else None,
                   reference=f"SH-{oid}-{cents}", codi_order_id=None, mark_attempts=0)
        if not self.store.put_unique(*self._rk(oid), "shopify_order", rec):
            return {"status": "duplicate"}
        self._index_conf(conf_hash, oid)
        log("shopify_order_ingested", order=name, amountCents=cents, source=source)
        self._try_create_codi(rec)
        return {"status": "awaiting_payment", "amountCents": cents}

    def _index_conf(self, conf_hash, oid: str) -> None:
        """Número de confirmación (hash) -> pedido: resuelve ids OrderIdentity sin llamar a la Admin API."""
        if conf_hash:
            self.store.put_unique(*self._confk(conf_hash), "shopify_conf", {"order_id": oid})

    def cancelled(self, order_id) -> dict:
        try:
            oid = parse_order_id(order_id)
        except ShopifyError:
            return {"status": "ignored"}
        rec = self.store.get(*self._rk(oid))
        if not rec or rec["status"] != "awaiting_payment":
            return {"status": "ignored"}
        codi = self._codi_order(rec)
        st = codi["status"] if codi else None
        if codi and st not in ("paid", "paid_late"):
            try:  # el webhook de Pey pudo perderse: conciliar antes de dar por cancelado un pedido ya pagado
                st = self.orders.get_order(self.cfg.store_id, codi["id"])["status"]
            except OrderError:
                pass
        if st in ("paid", "paid_late"):
            return self._review(rec, "cancelled_after_payment")
        rec["status"] = "cancelled"
        self._save(rec)
        return {"status": "cancelled"}

    # ================================================ 2. orden CoDi (QR)
    def _codi_order(self, rec: dict) -> Optional[dict]:
        oid = rec.get("codi_order_id")
        return self.store.get(f"ORDER#{oid}", "META") if oid else None

    def _create_codi(self, rec: dict) -> dict:
        res = self.orders.create_order(self.cfg.store_id, _cents_text(rec["amount_cents"]), rec["reference"],
                                       f"Pedido {rec['name']}"[:40])
        if res["orderId"] != rec.get("codi_order_id"):
            self.store.put(*self._ck(res["orderId"]), "shopify_codi", {"shop": self.cfg.shop, "order_id": rec["order_id"]})
            rec["codi_order_id"] = res["orderId"]
            self._save(rec)
        return res

    def _try_create_codi(self, rec: dict) -> None:
        try:
            self._create_codi(rec)
        except OrderError as exc:  # se reintenta cuando el cliente abra la página de pago
            log("shopify_qr_deferred", "warning", order=rec.get("name"), error=exc.code)

    # ================================================ 3. QR para el cliente
    def authorize(self, order_id, *, session_token: str = "", confirmation: str = "", pay_tok: str = "") -> tuple:
        """Devuelve (orderId, registro). Dos caminos:
        - extensión: session token válido de ESTA tienda + número de confirmación del pedido (aleatorio, solo lo ve
          quien compró). Si el webhook aún no llega, el pedido se consulta en la Admin API (y se registra).
        - página hospedada: token HMAC del enlace (emitido solo a quien ya pasó el primer camino)."""
        oid, identity = parse_order_ref(order_id)
        if pay_tok:
            try:
                check_pay_token(self.cfg.client_secret, self.cfg.shop, oid, pay_tok)
            except ShopifyAuthError:
                raise ShopifyError("unauthorized") from None
            rec = self.store.get(*self._rk(oid))
            if not rec:
                raise ShopifyError("not_found")
            return oid, rec
        try:
            verify_session_token(session_token, secret=self.cfg.client_secret, client_id=self.cfg.client_id,
                                 shop=self.cfg.shop, now=self.clock(), max_age=CHECKOUT_TOKEN_MAX_AGE)
        except ShopifyAuthError as exc:
            skew = token_time_skew(session_token, self.clock()) if str(exc) == "expired" else {}
            log("shopify_auth_denied", "warning", reason=str(exc), **{f"since_{k}": v for k, v in skew.items()})
            raise ShopifyError("unauthorized") from None
        if not isinstance(confirmation, str) or not confirmation or len(confirmation) > 64:
            raise ShopifyError("unauthorized")
        ch = _h(confirmation)

        def matches(r) -> bool:
            return bool(r and r.get("confirmation_hash") and hmac.compare_digest(r["confirmation_hash"], ch))

        rec = self.store.get(*self._rk(oid))
        if matches(rec):
            return oid, rec
        if rec is not None and not identity:
            if rec.get("status") == "ignored" and not rec.get("confirmation_hash"):
                return oid, rec  # registro anterior sin hash: no es CoDi, no hay nada que revelar
            log("shopify_auth_denied", "warning", reason="confirmation_mismatch",
                hasHash=bool(rec.get("confirmation_hash")), confLen=len(confirmation))
            raise ShopifyError("unauthorized")
        alias = self.store.get(*self._confk(ch)) if identity else None
        if alias and alias.get("order_id"):
            r2 = self.store.get(*self._rk(alias["order_id"]))
            if matches(r2):
                return alias["order_id"], r2
        return self._ingest_from_admin(oid, confirmation, identity=identity)

    def _ingest_from_admin(self, oid: str, confirmation: str, *, identity: bool = False) -> tuple:
        """El webhook aún no llega (o el id es OrderIdentity): consulta el pedido en la Admin API. Solo se registra
        (y solo entonces se crea un QR en Pey) si el número de confirmación coincide: un session token cualquiera de
        la tienda no basta para provocar cobros ni registros de pedidos ajenos."""
        def same(o) -> bool:
            c = o.get("confirmationNumber") if isinstance(o, dict) else None
            return isinstance(c, str) and hmac.compare_digest(c.encode(), confirmation.encode())

        try:
            o = self.admin.get_order(oid)
            if not same(o):
                o = None
                if identity and _CONF_RE.match(confirmation):
                    found = [n for n in self.admin.find_by_confirmation(confirmation) if same(n)]
                    o = found[0] if len(found) == 1 else None
        except ShopifyAdminError as exc:
            log("shopify_admin_lookup_failed", "warning", error=exc.code, status=exc.status)
            raise ShopifyError("shopify_unavailable") from exc
        if not o:
            raise ShopifyError("not_found")
        try:
            real = parse_order_id(o.get("legacyResourceId"))
        except ShopifyError:
            raise ShopifyError("not_found") from None
        self.ingest(normalize_graphql(o), source="admin_lookup")
        rec = self.store.get(*self._rk(real))
        if not rec or not rec.get("confirmation_hash") \
                or not hmac.compare_digest(rec["confirmation_hash"], _h(confirmation)):
            raise ShopifyError("not_found")
        return real, rec

    def pay_link(self, oid: str) -> Optional[str]:
        if not self.cfg.pay_page_url:
            return None
        return f"{self.cfg.pay_page_url}?order={oid}&t={pay_token(self.cfg.client_secret, self.cfg.shop, oid)}"

    def payment(self, oid: str, rec: dict) -> dict:
        """Estado para el cliente. Solo trae QR si el pedido sigue esperando pago."""
        st = rec.get("status")
        if st == "ignored":
            return {"status": "not_applicable"}
        base = {"orderName": rec.get("name"), "amountCents": rec.get("amount_cents"),
                "amountMxn": _cents_text(rec["amount_cents"]) if rec.get("amount_cents") else None}
        if st == "cancelled":
            return {**base, "status": "cancelled"}
        if st in ("marked", "needs_review", "mark_failed", "paid"):
            if st in ("mark_failed", "paid") and rec.get("codi_order_id") \
                    and self._now() - int(rec.get("updated_at", 0)) >= SYNC_STALE_SECONDS:
                self.sync_paid(rec["codi_order_id"])  # reintento oportunista, acotado por MAX_MARK_ATTEMPTS
            return {**base, "status": "paid"}  # el dinero ya llegó; lo demás es conciliación interna
        codi = self._codi_order(rec)
        if codi:
            try:  # concilia con Pey (recupera webhooks perdidos) y aplica la expiración
                pub = self.orders.get_order(self.cfg.store_id, codi["id"])
            except OrderError:
                pub = {"status": codi["status"]}
            if pub["status"] in ("paid", "paid_late"):
                self.sync_paid(codi["id"])
                return {**base, "status": "paid"}
        try:
            res = self._create_codi(rec)  # reutiliza el QR vigente o crea uno nuevo si venció
        except OrderError as exc:
            log("shopify_qr_failed", "warning", order=rec.get("name"), error=exc.code)
            raise ShopifyError("qr_unavailable") from exc
        if res["status"] in ("paid", "paid_late"):
            self.sync_paid(res["orderId"])
            return {**base, "status": "paid"}
        return {**base, "status": "pending", "qrString": res.get("qrString"), "qrImage": res.get("qrImage"),
                "expiresAt": res.get("expiresAt"), "payUrl": self.pay_link(oid)}

    # ================================================ 4. marcar pagado
    def on_codi_result(self, result: dict) -> Optional[dict]:
        """Gancho para handlers/webhook.py tras OrdersService.handle_webhook. Ignora órdenes que no son de Shopify."""
        if not isinstance(result, dict) or not result.get("orderId"):
            return None
        st = result.get("status")
        if st not in ("paid", "paid_late", "extra_payment", "mismatch"):
            return None
        link = self.store.get(*self._ck(result["orderId"]))
        if not link or link.get("shop") != self.cfg.shop:
            return None
        if st in ("extra_payment", "mismatch"):
            # dinero real que NO cubre el pedido (otro monto o segundo pago del mismo QR): la tienda debe verlo
            return self._flag(link["order_id"], "codi_extra_payment" if st == "extra_payment" else "codi_amount_mismatch",
                              result["orderId"])
        return self.sync_paid(result["orderId"])

    def _flag(self, oid: str, reason: str, codi_oid: str) -> dict:
        """Anomalía de dinero que no cambia el estado del pedido: queda en la lista needsReview de reconcile()."""
        self.store.put(f"SHOPSYNC#{self.cfg.shop}", f"{oid}#{codi_oid}#{reason}", "shopify_sync",
                       {"order_id": oid, "status": "needs_review", "reason": reason, "attempts": 0, "at": self._now()})
        log("shopify_needs_review", "warning", reason=reason)
        return {"status": "needs_review", "reason": reason}

    def _review(self, rec: dict, reason: str) -> dict:
        rec.update(status="needs_review", last_error=reason)
        self._save(rec)
        self._sync_index(rec)
        log("shopify_needs_review", "warning", order=rec.get("name"), reason=reason)
        return {"status": "needs_review", "reason": reason}

    def sync_paid(self, codi_oid: str) -> dict:
        """Marca el pedido como pagado en Shopify. Nunca lanza: los fallos quedan para conciliación."""
        link = self.store.get(*self._ck(codi_oid))
        rec = self.store.get(*self._rk(link["order_id"])) if link and link.get("shop") == self.cfg.shop else None
        if not rec:
            return {"status": "unmatched"}
        if rec.get("codi_order_id") and rec["codi_order_id"] != codi_oid \
                and rec["status"] not in ("awaiting_payment", "cancelled"):
            # el pedido ya se cobró con OTRO QR (p. ej. se pagó el QR vencido y también el nuevo): segundo cobro real
            other = self.store.get(f"ORDER#{codi_oid}", "META")
            if other and other.get("status") in ("paid", "paid_late"):
                return self._flag(rec["order_id"], "duplicate_payment", codi_oid)
            return {"status": "not_paid"}
        if rec["status"] == "marked":
            return {"status": "already_marked"}
        if rec["status"] == "needs_review":
            return {"status": "needs_review", "reason": rec.get("last_error")}
        codi = self.store.get(f"ORDER#{codi_oid}", "META")
        if not codi or codi.get("status") not in ("paid", "paid_late") or codi.get("amount_cents") != rec["amount_cents"]:
            return {"status": "not_paid"}
        if rec["status"] in ("awaiting_payment", "cancelled", "mark_failed"):
            was_cancelled = rec["status"] == "cancelled"
            rec.update(status="mark_failed" if rec["status"] == "mark_failed" else "paid", codi_order_id=codi_oid,
                       paid_at=codi.get("paid_at"), codi_status=codi["status"])
            self._save(rec)
            self._sync_index(rec)  # queda visible para conciliación aunque el Lambda muera aquí
            if was_cancelled:
                return self._review(rec, "cancelled_after_payment")
        if rec.get("mark_attempts", 0) >= MAX_MARK_ATTEMPTS:
            return self._review(rec, "too_many_attempts")
        rec["mark_attempts"] = rec.get("mark_attempts", 0) + 1
        try:
            o = self.admin.get_order(rec["order_id"])
            if not o:
                return self._review(rec, "order_not_found")
            if str(o.get("displayFinancialStatus") or "").upper() == "PAID":
                return self._marked(rec, already=True)
            if o.get("cancelledAt"):
                return self._review(rec, "cancelled_after_payment")
            out = (o.get("totalOutstandingSet") or {}).get("shopMoney") or {}
            if str(out.get("currencyCode") or "").upper() != "MXN" or _to_cents_exact(out.get("amount")) != rec["amount_cents"]:
                return self._review(rec, "outstanding_mismatch")  # el pedido se editó: no marcamos otro monto
            if not o.get("canMarkAsPaid"):
                return self._review(rec, "cannot_mark_as_paid")
            res = self.admin.mark_as_paid(rec["order_id"])
            if res["userErrors"]:
                after = self.admin.get_order(rec["order_id"]) or {}
                if str(after.get("displayFinancialStatus") or "").upper() == "PAID":
                    return self._marked(rec, already=True)
                raise ShopifyAdminError("user_error", 422)
            if str((res["order"] or {}).get("displayFinancialStatus") or "").upper() not in ("PAID", ""):
                raise ShopifyAdminError("not_paid_after_mutation", 409)
            return self._marked(rec, already=False)
        except ShopifyAdminError as exc:
            rec.update(status="mark_failed", last_error=exc.code)
            self._save(rec)
            self._sync_index(rec)
            log("shopify_mark_failed", "error", order=rec.get("name"), error=exc.code, status=exc.status,
                attempts=rec["mark_attempts"])
            return {"status": "mark_failed", "error": exc.code}

    def _marked(self, rec: dict, *, already: bool) -> dict:
        rec.update(status="marked", marked_at=self._now(), last_error=None)
        self._save(rec)
        self._sync_index(rec)
        log("shopify_mark_paid", order=rec.get("name"), amountCents=rec["amount_cents"], already=already,
            late=rec.get("codi_status") == "paid_late")
        return {"status": "marked", "already": already}

    # ================================================ conciliación
    def _sync_items(self) -> list:
        pk = f"SHOPSYNC#{self.cfg.shop}"
        table = getattr(self.repo, "t", None)
        if table is not None:
            from boto3.dynamodb.conditions import Key
            from tanda_core.repo import _clean
            items, kw = [], {"KeyConditionExpression": Key("pk").eq(pk)}
            while True:
                res = table.query(**kw)
                items += [_clean(i) for i in res.get("Items", [])]
                if "LastEvaluatedKey" not in res or len(items) >= 500:
                    return items
                kw["ExclusiveStartKey"] = res["LastEvaluatedKey"]
        return [dict(v) for (p, _), v in self.repo.docs.items() if p == pk]

    def reconcile(self, *, limit: int = 20) -> dict:
        """Reintenta marcar pedidos pagados en CoDi que no se pudieron marcar en Shopify. Lista los de revisión."""
        retried, review = [], []
        for it in sorted(self._sync_items(), key=lambda i: i.get("at", 0)):
            st = it.get("status")
            if st == "needs_review":
                review.append({"orderId": it["order_id"], "reason": it.get("reason")})
            elif st in ("mark_failed", "paid") and len(retried) < limit and \
                    (st == "mark_failed" or self._now() - int(it.get("at", 0)) >= SYNC_STALE_SECONDS):
                rec = self.store.get(*self._rk(it["order_id"]))
                if rec and rec.get("codi_order_id"):
                    retried.append({"orderId": it["order_id"], **self.sync_paid(rec["codi_order_id"])})
        return {"retried": retried, "needsReview": review}
