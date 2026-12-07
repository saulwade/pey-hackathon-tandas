"""Único punto donde orders_core lee campos de Pey. Delega en `tanda_core.peyfields` (agente B) para que una
corrección de nombres (agente A, openapi.json v2026-10-20) se haga en un solo lugar para todo el backend.

Aquí solo se agregan normalizaciones propias de órdenes:
  - datePaid en milisegundos (formato sin verificar) -> segundos.
  - trackingKey también desde metadata de GET /transaction.
OJO: metadata.clabe del webhook es la CLABE del PAGADOR: aquí no se lee a propósito (no se guarda, no se
muestra, no se loguea).
"""
from __future__ import annotations

from typing import Optional

from tanda_core import peyfields as pf


def _secs(v: Optional[int]) -> Optional[int]:
    return v // 1000 if v is not None and v > 10 ** 11 else v


def qr_created(resp: dict) -> dict:
    """Respuesta de POST /codi/qr -> {id, qr_string, qr_image}."""
    return {"id": pf.qr_id(resp), "qr_string": pf.qr_string(resp), "qr_image": pf.qr_image(resp)}


def transaction(tx: dict) -> dict:
    """Respuesta de GET /transaction/{id} o un elemento de la lista por QR. Solo status PAID cuenta."""
    meta = tx.get("metadata") if isinstance(tx, dict) and isinstance(tx.get("metadata"), dict) else {}
    tk = meta.get("trackingKey") or (tx.get("trackingKey") if isinstance(tx, dict) else None)
    ext = pf.tx_external_metadata(tx)
    return {"id": pf.tx_id(tx), "paid": pf.tx_is_paid(tx), "amount_cents": pf.tx_amount_cents(tx),
            "date_paid": _secs(pf.tx_date_paid(tx)), "tracking_key": str(tk) if tk not in (None, "") else None,
            "ext": ext,  # nuestra metadata si GET /transaction la trae (en producción no la trae)
            "payable": pf.tx_payable(tx)}  # (payableType, payableId): id del QR pagado (verificado 7 dic 2026)


def tx_page(page: dict) -> tuple:
    """Página de GET /transaction/codi/qr/{idc} -> (items, nextToken|None). Forma real: {"items", "nextToken"}."""
    return pf.tx_list(page or {}), pf.next_token(page or {})


def webhook_event(ev: dict) -> dict:
    """Cuerpo de webhook codi.*.payment_received (Standard Webhooks)."""
    ext = pf.event_external_metadata(ev)
    return {"type": pf.event_type(ev), "transaction_id": pf.event_tx_id(ev), "amount_cents": pf.event_amount_cents(ev),
            "date_paid": _secs(pf.event_date_paid(ev)), "tracking_key": pf.event_tracking_key(ev),
            "order_id": ext.get("orderId"), "store_id": ext.get("storeId")}
