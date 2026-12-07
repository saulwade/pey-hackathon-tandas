"""POST /webhooks/pey  — receptor de webhooks de Pey (Standard Webhooks).

Códigos: 200 procesado/duplicado/ignorado · 401 firma inválida · 400 cuerpo no parseable ·
500 error transitorio (Pey reintentará). IMPORTANTE: la firma se verifica sobre el cuerpo CRUDO.
"""
from __future__ import annotations

import base64
import json

from orders_core.service import OrderError
from tanda_core.service import TandaError
from tanda_core.webhooks import WebhookVerificationError

from . import wiring


def _resp(code: int, body: dict) -> dict:
    return {"statusCode": code, "headers": {"content-type": "application/json"}, "body": json.dumps(body)}


def lambda_handler(event, context=None):
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw)
    headers = event.get("headers") or {}
    try:
        secret = wiring.get_secrets()["PEY_WEBHOOK_SECRET"]
        if b"orderId" in (raw if isinstance(raw, bytes) else raw.encode()):  # eventos de órdenes (bounties)
            result = wiring.get_orders().handle_webhook(headers, raw, secret)
            return _resp(200, result)
        result = wiring.get_service().handle_webhook(headers, raw, secret)
    except WebhookVerificationError as exc:
        msg = str(exc)
        return _resp(400 if "JSON" in msg else 401, {"error": "invalid_webhook"})
    except (TandaError, OrderError) as exc:  # p.ej. no pudimos verificar contra la API: que Pey reintente
        return _resp(500, {"error": exc.code})
    except Exception:  # noqa: BLE001
        return _resp(500, {"error": "internal"})
    return _resp(200, result)
