"""ÚNICO lugar donde B lee campos de respuestas/webhooks de Pey (dueño: agente B).

Si el agente A corrige nombres de campos contra el OpenAPI real (https://docs.pey.mx/openapi.json), se ajusta
solo aquí. Cada lector tolera variantes conocidas y devuelve None si el campo no está.
"""
from __future__ import annotations

from typing import Any, Optional

from .models import to_cents


def _first(d: Any, *keys: str) -> Any:
    if not isinstance(d, dict):
        return None
    for k in keys:
        v = d.get(k)
        if v not in (None, ""):
            return v
    return None


# ---- CoDi QR (POST /codi/qr)
def qr_id(res: dict) -> Optional[str]:
    v = _first(res, "id", "codiQrId")
    return str(v) if v is not None else None


def qr_string(res: dict) -> Optional[str]:
    return _first(res, "qrString", "qr_string")


def qr_image(res: dict) -> Optional[str]:
    return _first(res, "qrImage", "qr_image")


# ---- CoDi push (POST /codi/pn)
def push_codi_id(res: dict) -> Optional[str]:
    return _first(res, "codiId", "id")


# ---- Cuentas bancarias (POST/GET /bank-account)
def bank_account_id(res: dict) -> Optional[str]:
    v = _first(res, "id", "bankAccountId")
    return str(v) if v is not None else None


def bank_status(res: dict, default: Optional[str] = None) -> Optional[str]:
    return _first(res, "codiStatus", "status") or default


# ---- Transacciones (GET /transaction/{id}, listas)
def tx_id(tx: dict) -> Optional[str]:
    v = _first(tx, "id", "transactionId")
    return str(v) if v is not None else None


def tx_status(tx: dict) -> str:
    return str(_first(tx, "status") or "").upper()


def tx_is_paid(tx: dict) -> bool:
    return tx_status(tx) == "PAID"


def tx_amount_cents(tx: dict) -> Optional[int]:
    v = _first(tx, "amount")
    if v is None:
        return None
    try:
        return to_cents(v)
    except Exception:  # noqa: BLE001 - monto ilegible = no confirmado
        return None


_MS_THRESHOLD = 10 ** 11  # en segundos sería el año 5138: es un timestamp en milisegundos


def tx_date_paid(tx: dict) -> Optional[int]:
    """Unix en SEGUNDOS. El webhook documenta segundos; GET /transaction solo dice "Unix timestamp" (pregunta A7):
    si llegara en milisegundos, sin esto todos los pagos saldrían "tarde" en el libro público."""
    v = _first(tx, "datePaid")
    try:
        n = int(v) if v is not None else None
    except (TypeError, ValueError, OverflowError):
        return None
    if n is not None and n > _MS_THRESHOLD:
        n //= 1000
    return n


def tx_external_metadata(tx: dict) -> dict:
    """metadata.externalMetadata de GET /transaction/{id} (nuestra metadata del QR/push), si Pey la incluye.
    Forma no verificada contra respuestas reales: se aceptan `metadata.externalMetadata` o la metadata plana."""
    meta = tx.get("metadata") if isinstance(tx, dict) else None
    if not isinstance(meta, dict):
        return {}
    ext = meta.get("externalMetadata")
    if isinstance(ext, dict):
        return ext
    return {k: meta[k] for k in ("tandaId", "round", "memberId", "orderId", "storeId") if k in meta}


def tx_payable(tx: dict) -> tuple:
    """(payableType, payableId) de GET /transaction/{id}. Verificado en producción (7 dic 2026): un pago de QR trae
    payableType "API_CODI_QR" y payableId = id del QR. GET /transaction NO trae nuestra externalMetadata."""
    if not isinstance(tx, dict):
        return None, None
    return tx.get("payableType"), tx.get("payableId")


def tx_list(page: dict) -> list:
    v = _first(page, "items", "transactions")  # real: {"items": [...], "nextToken": str|null}
    return v if isinstance(v, list) else []


def next_token(page: dict) -> Optional[str]:
    return _first(page, "nextToken")


# ---- Webhook de pago (codi.qr.payment_received / codi.pn.payment_received)
def event_type(event: dict) -> str:
    return str(_first(event, "type") or "")


def event_tx_id(event: dict) -> Optional[str]:
    v = _first(event, "transactionId")
    return str(v) if v is not None else None


def event_amount_cents(event: dict) -> Optional[int]:
    return tx_amount_cents(event)


def event_date_paid(event: dict) -> Optional[int]:
    return tx_date_paid(event)


def event_external_metadata(event: dict) -> dict:
    meta = event.get("metadata") if isinstance(event, dict) else None
    ext = (meta or {}).get("externalMetadata") if isinstance(meta, dict) else None
    return ext if isinstance(ext, dict) else {}


def event_tracking_key(event: dict) -> Optional[str]:
    meta = event.get("metadata") if isinstance(event, dict) else None
    v = _first(meta or {}, "trackingKey")
    return str(v) if v is not None else None


def event_bank_account_id(event: dict) -> Optional[str]:
    """bank.account.updated: payload sin verificar contra el OpenAPI."""
    v = _first(event, "bankAccountId", "id")
    if v is None:
        v = _first(event.get("data") if isinstance(event, dict) else None, "bankAccountId", "id")
    return str(v) if v is not None else None
