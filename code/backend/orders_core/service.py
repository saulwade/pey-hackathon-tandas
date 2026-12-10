"""Módulo de órdenes (bounties Shopify/WordPress): una tienda crea una orden, el cliente paga un QR CoDi,
el webhook firmado de Pey marca la orden pagada y la tienda consulta el estado.

Mismo patrón que Tanda Clara: firma sobre cuerpo crudo -> confirmar con GET /transaction -> transición idempotente.
Auth de tienda: token = HMAC(APP_SECRET, "store:<storeId>") en X-Store-Id / X-Store-Token.

Estados de una orden:
  pending    QR vigente, esperando pago.
  paid       pago confirmado por GET /transaction (PAID, monto exacto) con fecha de pago dentro de la vigencia.
  expired    venció la vigencia del QR sin pago confirmado. Terminal salvo conciliación de un pago real:
  paid_late  pago REAL confirmado con GET /transaction, pero con fecha posterior a la vigencia (+ margen).
             La tienda debe revisarlo (el pedido pudo haberse cancelado y el inventario liberado).
Nunca se acredita nada con solo el webhook: siempre se confirma contra la API (y por monto exacto en centavos).

Idempotencia de creación: (storeId, reference) -> una sola orden vigente. Reintentar POST /orders con la misma
referencia devuelve la misma orden (y el mismo QR) sin llamar otra vez a Pey. Si la orden previa expiró sin pago,
se crea una nueva. A Pey NUNCA se le reintenta un POST a ciegas (no hay idempotency key).
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Callable, Optional

from tanda_core import webhooks
from tanda_core.logs import log
from tanda_core.models import to_pesos
from tanda_core.pey_client import PeyClient, PeyError, PeyUnknownOutcome
from tanda_core.security import app_secret_ok

from . import pey_fields
from .store import OrdersStore, index_sk

ORDER_EXPIRATION_SECONDS = 3600
EXPIRY_GRACE_SECONDS = 120          # tolerancia de reloj entre Pey y nosotros
MAX_TX_PAGES = 5                    # páginas de transacciones por QR a revisar al conciliar
STATUSES = ("pending", "paid", "expired", "paid_late")
_STORE_RE = re.compile(r"^[A-Za-z0-9_-]{3,40}$")
_REF_RE = re.compile(r"^[A-Za-z0-9._:#/-]{1,60}$")
_OID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")


class OrderError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def store_token(app_secret: str, store_id: str) -> str:
    return hmac.new(app_secret.encode(), f"store:{store_id}".encode(), hashlib.sha256).hexdigest()


def check_store(app_secret: str, store_id: str, token: str) -> None:
    if not app_secret_ok(app_secret) or not _STORE_RE.match(store_id or "") or not isinstance(token, str) or not token \
            or not hmac.compare_digest(token.encode("utf-8", "replace"), store_token(app_secret, store_id).encode()):
        raise OrderError("unauthorized")  # bytes: un token no ASCII daba TypeError (500) en compare_digest(str)


# ----------------------------------------------------------------- validación
def parse_amount_cents(value, max_cents: int) -> int:
    """Monto en pesos (número o texto decimal) -> centavos. Rechaza bool, NaN/inf, >2 decimales, <=0 y > tope."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise OrderError("bad_amount")
    try:
        d = Decimal(str(value).strip())
    except InvalidOperation:
        raise OrderError("bad_amount") from None
    if not d.is_finite() or d.as_tuple().exponent < -2 or d.adjusted() > 15:
        raise OrderError("bad_amount")  # adjusted(): "1E+999999999" desbordaba Decimal (500) antes de comparar el tope
    cents = int(d * 100)
    if cents <= 0 or cents > max_cents:
        raise OrderError("bad_amount")
    return cents


def parse_reference(value) -> str:
    if not isinstance(value, str) or not _REF_RE.match(value):
        raise OrderError("bad_reference")
    return value


def clean_description(value) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise OrderError("bad_description")
    return _CTRL_RE.sub(" ", value).strip()[:120]


def parse_ts(value, *, end: bool = False) -> Optional[int]:
    """Epoch en segundos o fecha ISO (YYYY-MM-DD, en UTC; `end` -> fin del día) o datetime ISO."""
    if value in (None, ""):
        return None
    s = str(value).strip()
    if s.isascii() and s.isdigit():
        if len(s) > 12:  # int() de >4300 dígitos lanza ValueError (500); epoch razonable cabe en 12
            raise OrderError("bad_date")
        return int(s)
    try:
        if len(s) == 10:
            d = date.fromisoformat(s)
            ts = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
            return ts + 86399 if end else ts
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return int((dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp())
    except ValueError:
        raise OrderError("bad_date") from None


def valid_order_id(oid: str) -> bool:
    return bool(_OID_RE.match(oid or ""))


# -------------------------------------------------------------------- servicio
class OrdersService:
    def __init__(self, repo, pey: Optional[PeyClient], *, clock: Callable[[], float] = time.time,
                 id_factory: Callable[[], str] = lambda: secrets.token_hex(6), max_amount_mxn: float = 50000,
                 sleep: Callable[[float], None] = time.sleep, get_attempts: int = 2, backoff_base: float = 0.25):
        self.repo, self.pey, self.clock, self.new_id = repo, pey, clock, id_factory
        self.max_cents = int(Decimal(str(max_amount_mxn)) * 100)
        self.store = OrdersStore(repo)
        self.sleep, self.get_attempts, self.backoff_base = sleep, max(1, get_attempts), backoff_base

    # claves
    @staticmethod
    def _key(oid): return (f"ORDER#{oid}", "META")
    @staticmethod
    def _ref_key(store_id, ref): return (f"STOREREF#{store_id}#{ref}", "META")

    def _now(self) -> int: return int(self.clock())

    # ------------------------------------------------------------- reintentos
    def _get_with_retry(self, fn, *args):
        """Solo para lecturas (GET): reintenta errores transitorios (red, 429, 5xx) con backoff exponencial acotado.
        Los POST jamás pasan por aquí. PeyClient ya reintenta GETs internamente (get_attempts=3), por eso aquí el
        default es 2 intentos: tope total acotado para no exceder el timeout del Lambda en el sondeo del plugin."""
        for attempt in range(self.get_attempts):
            try:
                return fn(*args)
            except PeyError as exc:
                transient = exc.status in (0, 429) or exc.status >= 500  # == PeyError.retriable para GET
                if not transient or attempt == self.get_attempts - 1:
                    raise
                self.sleep(min(self.backoff_base * (2 ** attempt), 2.0))

    # ------------------------------------------------------------- persistir
    def _save(self, o: dict) -> None:
        self.store.put(*self._key(o["id"]), "order", o)
        self.store.put(f"STORE#{o['store_id']}", index_sk(o["created_at"], o["id"]), "order_idx", {
            "order_id": o["id"], "reference": o["reference"], "status": o["status"], "amount_cents": o["amount_cents"],
            "created_at": o["created_at"], "paid_at": o.get("paid_at")})

    @staticmethod
    def _public(o: dict) -> dict:
        return {"orderId": o["id"], "reference": o["reference"], "status": o["status"],
                "amountMxn": to_pesos(o["amount_cents"]), "amountCents": o["amount_cents"], "currency": "MXN",
                "createdAt": o["created_at"], "expiresAt": o["expires_at"], "paidAt": o.get("paid_at"),
                "trackingKey": o.get("tracking_key"),
                "anomalies": [{"kind": a["kind"], "amountCents": a["amountCents"], "paidAt": a["paidAt"]}
                              for a in o.get("anomalies") or []]}

    # ------------------------------------------------------------------ crear
    def create_order(self, store_id: str, amount_mxn, reference, description="") -> dict:
        cents = parse_amount_cents(amount_mxn, self.max_cents)
        reference = parse_reference(reference)
        description = clean_description(description)
        if self.pey is None:
            raise OrderError("pey_not_configured")
        rk = self._ref_key(store_id, reference)
        oid = self.new_id()
        lock = {"order_id": oid, "state": "creating", "amount_cents": cents, "at": self._now()}
        if not self.store.put_unique(*rk, "order_ref", lock):
            prev = self.store.get(*rk) or {}
            existing = self.store.get(*self._key(prev.get("order_id", ""))) if prev.get("order_id") else None
            if existing is None:  # candado liberado (fallo de Pey) o abandonado (>60 s): se puede tomar
                if prev.get("state") == "creating" and self._now() - int(prev.get("at", 0)) < 60:
                    raise OrderError("order_in_progress")
            else:
                if existing["amount_cents"] != cents:
                    raise OrderError("reference_conflict")
                existing = self._refresh(existing)
                if existing["status"] != "expired":
                    return {**self._public(existing), "qrId": existing["qr_id"], "qrString": existing.get("qr_string"),
                            "qrImage": existing.get("qr_image"),
                            "expiresInSeconds": max(0, existing["expires_at"] - self._now()), "reused": True}
            # orden previa expirada (o candado abandonado): tomar el candado de forma condicional
            if not self.store.replace_if(*rk, "order_ref", lock, "order_id", prev.get("order_id")):
                raise OrderError("order_in_progress")
        num_ref = str(int(hashlib.sha256(oid.encode()).hexdigest(), 16) % 10_000_000)
        try:
            resp = self.pey.create_qr(to_pesos(cents), concept=(description or f"Pedido {reference}")[:40],
                                      expiration=ORDER_EXPIRATION_SECONDS, num_ref=num_ref, generate_image=True,
                                      metadata={"orderId": oid, "storeId": store_id, "reference": reference})
        except PeyError as exc:
            # Sin QR entregado nadie puede pagarlo: liberar el candado para permitir un intento nuevo (otro QR).
            self.store.release(*rk, "order_ref", oid)
            code = "pey_unknown_outcome" if isinstance(exc, PeyUnknownOutcome) else "pey_charge_failed"
            raise OrderError(code, exc.type) from exc
        except ValueError as exc:
            # tope de seguridad del cliente (PEY_MAX_AMOUNT_MXN) u otra validación local: Pey nunca se llamó
            self.store.release(*rk, "order_ref", oid)
            raise OrderError("amount_over_cap") from exc
        qr = pey_fields.qr_created(resp)
        if not qr["id"] or not qr["qr_string"]:
            self.store.release(*rk, "order_ref", oid)
            raise OrderError("pey_charge_failed", "respuesta sin QR")
        now = self._now()
        o = {"id": oid, "store_id": store_id, "reference": reference, "amount_cents": cents, "currency": "MXN",
             "status": "pending", "qr_id": qr["id"], "qr_string": qr["qr_string"], "qr_image": qr["qr_image"],
             "created_at": now, "expires_at": now + ORDER_EXPIRATION_SECONDS}
        self._save(o)
        self.store.put(*rk, "order_ref", {**lock, "state": "created"})
        return {**self._public(o), "qrId": qr["id"], "qrString": qr["qr_string"], "qrImage": qr["qr_image"],
                "expiresInSeconds": ORDER_EXPIRATION_SECONDS}

    # -------------------------------------------------------------- consultar
    def get_order(self, store_id: str, oid: str, *, reconcile: bool = True) -> dict:
        o = self.store.get(*self._key(oid)) if valid_order_id(oid) else None
        if not o or o["store_id"] != store_id:
            raise OrderError("order_not_found")
        return self._public(self._refresh(o, reconcile=reconcile))

    def _refresh(self, o: dict, *, reconcile: bool = True) -> dict:
        """Concilia (recupera webhooks perdidos) y aplica la expiración. Devuelve la orden actualizada."""
        if o["status"] in ("pending", "expired") and reconcile and self.pey is not None:
            # 'expired' también se concilia: un pago real tardío se registra como paid_late, nunca se ignora.
            try:
                self._reconcile(o)
            except PeyError:
                pass  # sin conexión con Pey: se reporta el estado guardado
            o = self.store.get(*self._key(o["id"])) or o
        if o["status"] == "pending" and self._now() > o["expires_at"] + EXPIRY_GRACE_SECONDS:
            o["status"] = "expired"
            self._save(o)
        return o

    def _reconcile(self, o: dict) -> None:
        token = None
        for _ in range(MAX_TX_PAGES):
            page = self._get_with_retry(self.pey.list_qr_transactions, o["qr_id"], token) if token else \
                self._get_with_retry(self.pey.list_qr_transactions, o["qr_id"])
            items, token = pey_fields.tx_page(page)
            for raw in items:
                tx = pey_fields.transaction(raw)
                if tx["paid"] and tx["id"]:
                    r = self._apply({"transaction_id": tx["id"], "amount_cents": tx["amount_cents"],
                                     "date_paid": tx["date_paid"], "tracking_key": tx["tracking_key"],
                                     "order_id": o["id"]})
                    if r["status"] in ("paid", "paid_late"):
                        return
            if not token:
                return

    # ------------------------------------------------------------------ reporte
    def list_orders(self, store_id: str, *, status=None, ts_from=None, ts_to=None, limit=50, cursor=None) -> dict:
        if status not in (None, "") and status not in STATUSES:
            raise OrderError("bad_status")
        try:
            limit = int(limit if limit not in (None, "") else 50)
        except (TypeError, ValueError):
            raise OrderError("bad_limit") from None
        if not 1 <= limit <= 100:
            raise OrderError("bad_limit")
        f = parse_ts(ts_from) or 0
        t = parse_ts(ts_to, end=True) or 10 ** 11
        if f > t:
            raise OrderError("bad_date")
        try:
            items, nxt = self.store.query_store(store_id, ts_from=f, ts_to=t, limit=limit, cursor=cursor or None,
                                                status=status or None)
        except (ValueError, UnicodeDecodeError):
            raise OrderError("bad_cursor") from None
        now = self._now()
        out = []
        for it in items:
            st = it["status"]
            if st == "pending" and now > it["created_at"] + ORDER_EXPIRATION_SECONDS + EXPIRY_GRACE_SECONDS:
                st = "expired"  # vista: la transición persistente ocurre al consultar la orden
            out.append({"orderId": it["order_id"], "reference": it["reference"], "status": st,
                        "amountMxn": to_pesos(it["amount_cents"]), "amountCents": it["amount_cents"],
                        "createdAt": it["created_at"], "paidAt": it.get("paid_at")})
        return {"orders": out, "count": len(out), "nextCursor": nxt}

    # ------------------------------------------------------------------ webhook
    def handle_webhook(self, headers: dict, raw_body, secret: str) -> dict:
        parsed = webhooks.verify(secret, headers, raw_body)
        ev = pey_fields.webhook_event(parsed["event"])
        if ev["type"] not in ("codi.qr.payment_received", "codi.pn.payment_received"):
            return {"status": "ignored"}
        return self._apply(ev)

    def _apply(self, ev: dict) -> dict:
        """Transición idempotente. Un QR CoDi puede pagarse varias veces mientras está vigente: la orden se acredita
        UNA sola vez; pagos reales adicionales o por otro monto se registran como anomalía para que la tienda los revise."""
        oid, tx_id = ev.get("order_id"), ev.get("transaction_id")
        o = self.store.get(*self._key(oid)) if oid and valid_order_id(str(oid)) else None
        if not o or not tx_id:
            return {"status": "unmatched"}
        if o.get("tx_id") == tx_id or any(a.get("txId") == tx_id for a in o.get("anomalies") or []):
            return {"status": "duplicate"}
        if self.pey is None:
            return {"status": "not_confirmed"}
        try:  # confirmación obligatoria contra la API (GET con reintentos acotados)
            tx = pey_fields.transaction(self._get_with_retry(self.pey.get_transaction, tx_id))
        except PeyError as exc:
            raise OrderError("pey_verify_failed", exc.type) from exc
        if not tx["paid"]:
            return {"status": "not_confirmed"}
        ptype, pid = tx.get("payable") or (None, None)
        if ptype == "API_CODI_QR" and pid and pid != o.get("qr_id"):
            # el tx confirmado es de OTRO QR: no es pago de esta orden (G-3 con el campo real de Pey)
            log("order_tx_mismatch", "warning", orderId=oid)
            return {"status": "not_confirmed"}
        ext = tx.get("ext") or {}
        if ext and ("tandaId" in ext or str(ext.get("orderId", oid)) != str(oid)):
            # hallazgo G-3: si GET /transaction trae nuestra metadata, debe ser de ESTA orden (no de otra ni de una tanda)
            log("order_tx_mismatch", "warning", orderId=oid)
            return {"status": "not_confirmed"}
        paid_at = int(tx["date_paid"] or ev.get("date_paid") or self._now())
        if o["status"] in ("paid", "paid_late") or tx["amount_cents"] != o["amount_cents"] \
                or ev.get("amount_cents") not in (None, o["amount_cents"]):
            kind = "extra_payment" if o["status"] in ("paid", "paid_late") else "amount_mismatch"
            if not self.repo.claim_transaction(tx_id, f"order/{oid}/anomaly") \
                    and self.repo.get_tx_key(tx_id) != f"order/{oid}/anomaly":
                return {"status": "duplicate_other"}
            o.setdefault("anomalies", []).append({"kind": kind, "txId": tx_id, "amountCents": tx["amount_cents"],
                                                  "paidAt": paid_at})
            self._save(o)
            log("order_anomaly", level="warning", orderId=oid, kind=kind, amountCents=tx["amount_cents"])
            return {"status": "extra_payment" if kind == "extra_payment" else "mismatch", "orderId": oid}
        if not self.repo.claim_transaction(tx_id, f"order/{oid}") and self.repo.get_tx_key(tx_id) != f"order/{oid}":
            return {"status": "duplicate_other"}
        late = paid_at > o["expires_at"] + EXPIRY_GRACE_SECONDS
        o.update(status="paid_late" if late else "paid", paid_at=paid_at, tx_id=tx_id,
                 tracking_key=tx["tracking_key"] or ev.get("tracking_key"))
        self._save(o)
        log("order_paid", orderId=oid, status=o["status"], amountCents=o["amount_cents"])
        return {"status": o["status"], "orderId": oid}
