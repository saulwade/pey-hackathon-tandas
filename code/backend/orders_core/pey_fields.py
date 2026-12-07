"""Único punto donde orders_core lee nombres de campos de Pey.

Si el agente A (contrato Pey / OpenAPI) corrige algún nombre, se cambia SOLO aquí.
Estado de verificación: los nombres siguen lo que usa `tanda_core` y los fixtures de tests (conftest.make_event);
verificados por el agente A contra openapi.json v2026-10-20 (ver docs/CONTRACTS.md "Cambios de A").
Los marcados "(sin verificar)" son tolerancias. OJO: metadata.clabe del webhook es la CLABE del PAGADOR: aquí
no se lee a propósito (no se guarda, no se muestra, no se loguea).
"""
from __future__ import annotations

from typing import Optional

from tanda_core.models import to_cents


def _cents(value) -> Optional[int]:
    try:
        if value is None or isinstance(value, bool):
            return None
        return to_cents(value)
    except Exception:  # noqa: BLE001 — monto ilegible = no confirmable
        return None


def qr_created(resp: dict) -> dict:
    """Respuesta de POST /codi/qr -> {id, qr_string, qr_image}."""
    return {"id": resp.get("id"), "qr_string": resp.get("qrString"), "qr_image": resp.get("qrImage")}


def transaction(tx: dict) -> dict:
    """Respuesta de GET /transaction/{id} o un elemento de la lista por QR."""
    meta = tx.get("metadata") or {}
    return {
        "id": tx.get("id") or tx.get("transactionId"),  # transactionId: variante (sin verificar)
        "paid": str(tx.get("status") or "").upper() == "PAID",  # PENDING u otro: no cuenta
        "amount_cents": _cents(tx.get("amount")),
        "date_paid": _int(tx.get("datePaid")),
        "tracking_key": _str(meta.get("trackingKey") or tx.get("trackingKey")),
    }


def tx_page(page: dict) -> tuple:
    """Página de GET /transaction/codi/qr/{idc} -> (lista de transacciones, nextToken|None)."""
    page = page or {}
    items = page.get("items")  # forma real verificada por A: {"items": [...], "nextToken": str|null}
    if items is None:
        items = page.get("transactions", [])  # forma antigua de los fakes de tests
    items = items or []
    return items, page.get("nextToken") or None


def webhook_event(ev: dict) -> dict:
    """Cuerpo de webhook codi.*.payment_received (Standard Webhooks)."""
    meta = ev.get("metadata") or {}
    ext = meta.get("externalMetadata") or {}
    return {
        "type": ev.get("type"),
        "transaction_id": ev.get("transactionId"),
        "amount_cents": _cents(ev.get("amount")),
        "date_paid": _int(ev.get("datePaid")),
        "tracking_key": _str(meta.get("trackingKey")),
        "order_id": ext.get("orderId"),
        "store_id": ext.get("storeId"),
    }


def _int(v) -> Optional[int]:
    """Epoch en segundos. Si llega en milisegundos (formato sin verificar), se normaliza."""
    try:
        n = int(v) if v is not None and not isinstance(v, bool) else None
    except (TypeError, ValueError):
        return None
    return n // 1000 if n is not None and n > 10 ** 11 else n


def _str(v) -> Optional[str]:
    return str(v) if v not in (None, "") else None
