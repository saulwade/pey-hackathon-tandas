"""Verificación de webhooks Standard Webhooks (https://www.standardwebhooks.com).

Pey firma TODOS sus webhooks con Standard Webhooks. Reglas:
  - Headers: webhook-id, webhook-timestamp (segundos Unix), webhook-signature ("v1,<base64>" ; puede traer varias separadas por espacio).
  - Contenido firmado: f"{webhook_id}.{timestamp}.{cuerpo_crudo}"
  - HMAC-SHA256 con la llave = base64decode(secreto sin el prefijo "whsec_").
  - Tolerancia de timestamp: 5 minutos.
  - SIEMPRE verificar sobre el cuerpo CRUDO (bytes tal como llegaron), nunca sobre JSON re-serializado.

Equivalente oficial: `from standardwebhooks import Webhook; Webhook(secret).verify(raw_body, headers)`.
Esta implementación no tiene dependencias para mantener el Lambda liviano; los tests la comparan
contra la librería oficial.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import time
from typing import Mapping

TOLERANCE_SECONDS = 300
MIN_KEY_BYTES = 16  # Pey/Standard Webhooks usan 24+ bytes; menos (o vacío / marcador) = no configurado


class WebhookVerificationError(Exception):
    """Firma inválida, headers faltantes, timestamp fuera de tolerancia o cuerpo no parseable."""


def _key(secret: str) -> bytes:
    if secret.startswith("whsec_"):
        raw = secret[len("whsec_"):]
        raw += "=" * (-len(raw) % 4)
        try:
            return base64.b64decode(raw)
        except (binascii.Error, ValueError) as exc:
            raise WebhookVerificationError("secreto con base64 inválido") from exc
    return secret.encode()


def _headers_lower(headers: Mapping[str, str]) -> dict:
    return {str(k).lower(): v for k, v in (headers or {}).items()}


def sign(secret: str, msg_id: str, timestamp: int, body: bytes | str) -> str:
    """Devuelve el valor del header webhook-signature ("v1,<base64>"). Útil para simular webhooks en dev."""
    if isinstance(body, str):
        body = body.encode()
    signed = f"{msg_id}.{timestamp}.".encode() + body
    digest = hmac.new(_key(secret), signed, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode()


def verify(
    secret: str,
    headers: Mapping[str, str],
    raw_body: bytes | str,
    *,
    tolerance: int = TOLERANCE_SECONDS,
    now: float | None = None,
) -> dict:
    """Verifica la firma y devuelve {"id": webhook_id, "timestamp": int, "event": dict}."""
    if not isinstance(secret, str) or not secret.startswith("whsec_") or len(_key(secret)) < MIN_KEY_BYTES:
        # fail-closed: con secreto vacío la llave HMAC sería b"" y cualquiera podría firmar (hallazgo G-1)
        raise WebhookVerificationError("secreto de webhook no configurado")
    h = _headers_lower(headers)
    msg_id = h.get("webhook-id")
    ts_raw = h.get("webhook-timestamp")
    sig_header = h.get("webhook-signature")
    if not (msg_id and ts_raw and sig_header):
        raise WebhookVerificationError("faltan headers webhook-id / webhook-timestamp / webhook-signature")
    try:
        ts = int(ts_raw)
    except ValueError as exc:
        raise WebhookVerificationError("webhook-timestamp inválido") from exc
    current = time.time() if now is None else now
    if abs(current - ts) > tolerance:
        raise WebhookVerificationError("timestamp fuera de tolerancia")
    if isinstance(raw_body, str):
        raw_body = raw_body.encode()
    expected = sign(secret, msg_id, ts, raw_body).split(",", 1)[1]
    ok = False
    for part in sig_header.split():
        version, _, value = part.partition(",")
        # bytes: compare_digest con str no ASCII lanza TypeError (antes: 500 en vez de 401 ante un header basura)
        if version == "v1" and hmac.compare_digest(value.encode("utf-8", "surrogatepass"), expected.encode()):
            ok = True
    if not ok:
        raise WebhookVerificationError("firma inválida")
    try:
        event = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise WebhookVerificationError("cuerpo no es JSON") from exc
    return {"id": msg_id, "timestamp": ts, "event": event}
