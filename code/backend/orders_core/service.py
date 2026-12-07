"""Módulo de órdenes (bounties Shopify/WordPress): una tienda crea una orden, el cliente paga un QR CoDi,
el webhook firmado de Pey marca la orden pagada y la tienda consulta el estado.

Mismo patrón que Tanda Clara: firma sobre cuerpo crudo -> confirmar con GET /transaction -> transición idempotente.
Auth de tienda: token = HMAC(APP_SECRET, "store:<storeId>") en X-Store-Id / X-Store-Token.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from typing import Callable, Optional

from tanda_core import webhooks
from tanda_core.models import to_cents, to_pesos
from tanda_core.pey_client import PeyClient, PeyError

ORDER_EXPIRATION_SECONDS = 3600
_STORE_RE = re.compile(r"^[A-Za-z0-9_-]{3,40}$")


class OrderError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def store_token(app_secret: str, store_id: str) -> str:
    return hmac.new(app_secret.encode(), f"store:{store_id}".encode(), hashlib.sha256).hexdigest()


def check_store(app_secret: str, store_id: str, token: str) -> None:
    if not _STORE_RE.match(store_id or "") or not token or not hmac.compare_digest(token, store_token(app_secret, store_id)):
        raise OrderError("unauthorized")


class OrdersService:
    def __init__(self, repo, pey: Optional[PeyClient], *, clock: Callable[[], float] = time.time,
                 id_factory: Callable[[], str] = lambda: secrets.token_hex(6), max_amount_mxn: float = 50000):
        self.repo, self.pey, self.clock, self.new_id, self.max_amount = repo, pey, clock, id_factory, max_amount_mxn

    def _key(self, oid): return (f"ORDER#{oid}", "META")

    def create_order(self, store_id: str, amount_mxn, reference: str, description: str = "") -> dict:
        cents = to_cents(amount_mxn)
        if cents <= 0 or to_pesos(cents) > self.max_amount:
            raise OrderError("bad_amount")
        if not reference or len(reference) > 60:
            raise OrderError("bad_reference")
        if self.pey is None:
            raise OrderError("pey_not_configured")
        oid = self.new_id()
        num_ref = str(int(hashlib.sha256(oid.encode()).hexdigest(), 16) % 10_000_000)
        try:
            qr = self.pey.create_qr(to_pesos(cents), concept=(description or f"Pedido {reference}")[:40],
                                    expiration=ORDER_EXPIRATION_SECONDS, num_ref=num_ref, generate_image=True,
                                    metadata={"orderId": oid, "storeId": store_id, "reference": reference})
        except PeyError as exc:
            raise OrderError("pey_charge_failed", f"{exc.type}: {exc.message}") from exc
        now = int(self.clock())
        self.repo.put_doc(*self._key(oid), "order", {
            "id": oid, "store_id": store_id, "reference": reference, "amount_cents": cents, "status": "pending",
            "qr_id": qr["id"], "created_at": now, "expires_at": now + ORDER_EXPIRATION_SECONDS})
        return {"orderId": oid, "status": "pending", "amountMxn": to_pesos(cents), "qrId": qr["id"],
                "qrString": qr["qrString"], "qrImage": qr.get("qrImage"), "expiresInSeconds": ORDER_EXPIRATION_SECONDS}

    def get_order(self, store_id: str, oid: str, *, reconcile: bool = True) -> dict:
        o = self.repo.get_doc(*self._key(oid))
        if not o or o["store_id"] != store_id:
            raise OrderError("order_not_found")
        if o["status"] == "pending" and reconcile and self.pey is not None:
            try:  # recupera pagos cuyo webhook se perdió
                page = self.pey.list_qr_transactions(o["qr_id"])
                for tx in page.get("transactions", page.get("items", [])) or []:
                    if str(tx.get("status", "")).upper() == "PAID":
                        self._apply({"transactionId": tx.get("id") or tx.get("transactionId"), "amount": tx.get("amount"),
                                     "datePaid": tx.get("datePaid"), "metadata": {"externalMetadata": {"orderId": oid}}})
                        o = self.repo.get_doc(*self._key(oid))
                        break
            except PeyError:
                pass
        if o["status"] == "pending" and int(self.clock()) > o["expires_at"]:
            o["status"] = "expired"
        return {"orderId": oid, "reference": o["reference"], "status": o["status"], "amountMxn": to_pesos(o["amount_cents"]),
                "paidAt": o.get("paid_at"), "trackingKey": o.get("tracking_key")}

    def handle_webhook(self, headers: dict, raw_body, secret: str) -> dict:
        parsed = webhooks.verify(secret, headers, raw_body)
        ev = parsed["event"]
        if ev.get("type") not in ("codi.qr.payment_received", "codi.pn.payment_received"):
            return {"status": "ignored"}
        return self._apply(ev)

    def _apply(self, ev: dict) -> dict:
        meta = ev.get("metadata") or {}
        oid = (meta.get("externalMetadata") or {}).get("orderId")
        tx_id = ev.get("transactionId")
        o = self.repo.get_doc(*self._key(oid)) if oid else None
        if not o or not tx_id:
            return {"status": "unmatched"}
        if o["status"] == "paid":
            return {"status": "duplicate"}
        if to_cents(ev.get("amount", 0)) != o["amount_cents"]:
            return {"status": "mismatch"}
        if self.pey is not None:
            try:
                tx = self.pey.get_transaction(tx_id)
            except PeyError as exc:
                raise OrderError("pey_verify_failed", exc.type) from exc
            if tx.get("status") != "PAID" or to_cents(tx.get("amount", 0)) != o["amount_cents"]:
                return {"status": "not_confirmed"}
        if not self.repo.claim_transaction(tx_id, f"order/{oid}") and self.repo.get_tx_key(tx_id) != f"order/{oid}":
            return {"status": "duplicate_other"}
        o.update(status="paid", paid_at=int(ev.get("datePaid") or self.clock()), tx_id=tx_id,
                 tracking_key=str(meta.get("trackingKey", "")) or None)
        self.repo.put_doc(*self._key(oid), "order", o)
        return {"status": "paid", "orderId": oid}
