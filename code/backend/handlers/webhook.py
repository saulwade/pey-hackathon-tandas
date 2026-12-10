"""POST /webhooks/pey  — receptor de webhooks de Pey (Standard Webhooks).

Códigos: 200 procesado/duplicado/ignorado · 401 firma inválida / timestamp viejo · 400 cuerpo no parseable ·
413 cuerpo demasiado grande · 500 error transitorio (p.ej. GET /transaction falló: Pey reintentará).
IMPORTANTE: la firma se verifica sobre el cuerpo CRUDO. Nunca se loguea el cuerpo (trae la CLABE del pagador).
"""
from __future__ import annotations

import base64
import binascii
import json
import os

from orders_core.service import OrderError
from tanda_core.logs import log
from tanda_core.service import TandaError
from tanda_core.webhooks import WebhookVerificationError

from . import shopify_api, wiring

MAX_WEBHOOK_BYTES = 256 * 1024


def _resp(code: int, body: dict) -> dict:
    return {"statusCode": code, "headers": {"content-type": "application/json"}, "body": json.dumps(body)}


def _is_order_event(raw_bytes: bytes) -> bool:
    """Ruteo por la metadata que NOSOTROS pusimos al crear el QR (metadata.externalMetadata.orderId), no por
    buscar b"orderId" en el cuerpo crudo: el concepto lleva el nombre de la tanda (texto del usuario) y otros
    campos podrían contenerlo (hallazgo G-2). Parsear aquí sin verificar es seguro: ambos servicios verifican la
    firma antes de usar nada; si el JSON es inválido va a tandas, que responde 401/400 según la firma."""
    try:
        ev = json.loads(raw_bytes)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return False
    meta = ev.get("metadata") if isinstance(ev, dict) else None
    ext = meta.get("externalMetadata") if isinstance(meta, dict) else None
    return isinstance(ext, dict) and "orderId" in ext and "tandaId" not in ext


def lambda_handler(event, context=None):
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError, TypeError):
            return _resp(400, {"error": "invalid_webhook"})
    try:
        raw_bytes = raw if isinstance(raw, bytes) else raw.encode()
    except UnicodeEncodeError:  # texto no representable en UTF-8: no pudo venir firmado de Pey (antes: excepción sin manejar)
        return _resp(400, {"error": "invalid_webhook"})
    if len(raw_bytes) > MAX_WEBHOOK_BYTES:
        return _resp(413, {"error": "body_too_large"})
    headers = event.get("headers") or {}
    try:
        secret = wiring.get_secrets()["PEY_WEBHOOK_SECRET"]
        if _is_order_event(raw_bytes):  # eventos de órdenes (bounties)
            result = wiring.get_orders().handle_webhook(headers, raw, secret)
            if os.environ.get("SHOPIFY_SHOP") or shopify_api._shopify is not None:
                # bounty Shopify (-c shopify=true): marcar el pedido pagado en Shopify. Nunca lanza.
                shopify_api.notify_codi_result(result)
            return _resp(200, result)
        result = wiring.get_service().handle_webhook(headers, raw, secret)
    except WebhookVerificationError as exc:
        msg = str(exc)
        log("webhook_rejected", "warning", reason=msg[:80])
        return _resp(400 if "JSON" in msg else 401, {"error": "invalid_webhook"})
    except (TandaError, OrderError) as exc:  # p.ej. no pudimos verificar contra la API: que Pey reintente
        log("webhook_retry_requested", "warning", error=exc.code)
        return _resp(500, {"error": exc.code})
    except Exception as exc:  # noqa: BLE001
        log("webhook_unhandled_error", "error", errorType=type(exc).__name__)
        return _resp(500, {"error": "internal"})
    return _resp(200, result)
