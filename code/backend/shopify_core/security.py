"""Primitivas de seguridad de Shopify (solo stdlib). Verificado contra shopify.dev (dic 2026):

- Webhooks HTTPS: header `X-Shopify-Hmac-Sha256` = base64(HMAC-SHA256(client secret de la app, cuerpo CRUDO)).
  https://shopify.dev/docs/apps/build/webhooks/subscribe/https
- Session token de extensiones de checkout / cuentas de cliente (`shopify.sessionToken.get()`): JWT HS256 firmado
  con el client secret. Claims: dest (dominio de la tienda), aud (client id), exp (5 min), nbf, iat, jti, sub opcional.
  https://shopify.dev/docs/api/checkout-ui-extensions/latest/target-apis/platform-apis/session-token-api
- Token de la página de pago hospedada: propio (HMAC con clave derivada del client secret, con separación de dominio).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import time
from typing import Optional

SHOP_DOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}\.myshopify\.com$")
JWT_LEEWAY_SECONDS = 10
PAY_TOKEN_LEN = 32  # hex (128 bits)
_PAY_TOKEN_RE = re.compile(r"^[0-9a-f]{%d}\Z" % PAY_TOKEN_LEN)  # no ASCII -> compare_digest(str) lanzaba TypeError (500)


class ShopifyAuthError(Exception):
    """Firma o token inválido. El mensaje es corto y nunca incluye el secreto ni el token."""


def valid_shop_domain(shop: str) -> bool:
    return isinstance(shop, str) and bool(SHOP_DOMAIN_RE.match(shop))


def secret_usable(secret) -> bool:
    return isinstance(secret, str) and len(secret) >= 16 and secret.strip().lower() not in (
        "cambiar", "changeme", "change-me", "secret", "...", "shpss_...", "tu-client-secret")


# ------------------------------------------------------------------ webhooks
def webhook_hmac(secret: str, raw_body: bytes) -> str:
    return base64.b64encode(hmac.new(secret.encode(), raw_body, hashlib.sha256).digest()).decode()


def verify_webhook(secret: str, raw_body, header_value) -> None:
    """Lanza ShopifyAuthError si la firma no coincide. Comparación en tiempo constante sobre el cuerpo crudo."""
    if not secret_usable(secret):
        raise ShopifyAuthError("secret_not_configured")
    if not isinstance(header_value, str) or not header_value:
        raise ShopifyAuthError("missing_hmac")
    raw = raw_body if isinstance(raw_body, bytes) else str(raw_body).encode()
    if not hmac.compare_digest(webhook_hmac(secret, raw).encode(), header_value.strip().encode()):
        raise ShopifyAuthError("bad_hmac")


# ------------------------------------------------------------ session token
def _b64url_decode(part: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
    except (binascii.Error, ValueError) as exc:
        raise ShopifyAuthError("bad_token") from exc


def sign_session_token(secret: str, claims: dict) -> str:
    """Solo para pruebas y el simulador local: genera un JWT HS256 como el de Shopify."""
    def enc(d: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(d, separators=(",", ":")).encode()).decode().rstrip("=")
    head = enc({"alg": "HS256", "typ": "JWT"})
    body = enc(claims)
    sig = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{base64.urlsafe_b64encode(sig).decode().rstrip('=')}"


def _dest_host(dest) -> str:
    s = str(dest or "").strip().lower()
    for p in ("https://", "http://"):
        if s.startswith(p):
            s = s[len(p):]
    return s.split("/", 1)[0]


def token_time_skew(token: str, now: Optional[float] = None) -> dict:
    """Solo para diagnóstico: segundos entre ahora y exp/nbf/iat del token (sin verificar firma, sin secretos)."""
    try:
        claims = json.loads(_b64url_decode(str(token).split(".")[1]))
        now = time.time() if now is None else now
        return {k: int(now - float(claims[k])) for k in ("exp", "nbf", "iat") if k in claims}
    except Exception:  # noqa: BLE001
        return {}


def verify_session_token(token: str, *, secret: str, client_id: str, shop: str, now: Optional[float] = None,
                         max_age: Optional[float] = None) -> dict:
    """Verifica firma HS256, alg, exp/nbf (con margen de reloj), aud == client id y dest == tienda configurada.
    Devuelve los claims. Lanza ShopifyAuthError ante cualquier falla."""
    if not secret_usable(secret) or not client_id:
        raise ShopifyAuthError("secret_not_configured")
    if not isinstance(token, str) or token.count(".") != 2 or len(token) > 4096:
        raise ShopifyAuthError("bad_token")
    head_b64, body_b64, sig_b64 = token.split(".")
    try:
        header = json.loads(_b64url_decode(head_b64))
        claims = json.loads(_b64url_decode(body_b64))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ShopifyAuthError("bad_token") from exc
    if not isinstance(header, dict) or header.get("alg") != "HS256" or not isinstance(claims, dict):
        raise ShopifyAuthError("bad_token")  # nunca "none" ni otros algoritmos
    expected = hmac.new(secret.encode(), f"{head_b64}.{body_b64}".encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(expected, _b64url_decode(sig_b64)):
        raise ShopifyAuthError("bad_signature")
    now = time.time() if now is None else now
    try:
        exp, nbf = float(claims["exp"]), float(claims.get("nbf", claims.get("iat", 0)))
    except (KeyError, TypeError, ValueError) as exc:
        raise ShopifyAuthError("bad_token") from exc
    if now + JWT_LEEWAY_SECONDS < nbf:
        raise ShopifyAuthError("expired")
    if max_age is None:
        if now > exp + JWT_LEEWAY_SECONDS:
            raise ShopifyAuthError("expired")
    else:
        # Checkout UI: Shopify reusa el mismo token ya vencido (visto en producción, 9 dic: iat de hace 15-20 min).
        # Se acepta mientras su emisión (iat/nbf) tenga menos de max_age; firma, aud y dest se exigen igual.
        try:
            issued = float(claims.get("iat", claims.get("nbf")))
        except (TypeError, ValueError) as exc:
            raise ShopifyAuthError("bad_token") from exc
        if now - issued > max_age or issued > now + JWT_LEEWAY_SECONDS:
            raise ShopifyAuthError("expired")
    aud = claims.get("aud")
    if (aud if isinstance(aud, str) else None) != client_id and not (isinstance(aud, list) and client_id in aud):
        raise ShopifyAuthError("bad_audience")
    if _dest_host(claims.get("dest")) != shop.lower():
        raise ShopifyAuthError("bad_shop")
    return claims


# ------------------------------------------------------- página hospedada
def _pay_key(secret: str) -> bytes:
    return hmac.new(secret.encode(), b"tanda-clara/shopify-pay-link/v1", hashlib.sha256).digest()


def pay_token(secret: str, shop: str, order_id: str) -> str:
    """Token no adivinable para el enlace de la página de pago: HMAC(clave derivada, tienda|pedido)."""
    return hmac.new(_pay_key(secret), f"{shop}|{order_id}".encode(), hashlib.sha256).hexdigest()[:PAY_TOKEN_LEN]


def check_pay_token(secret: str, shop: str, order_id: str, token) -> None:
    if not secret_usable(secret) or not isinstance(token, str) or not _PAY_TOKEN_RE.match(token) \
            or not hmac.compare_digest(token.encode(), pay_token(secret, shop, order_id).encode()):
        raise ShopifyAuthError("bad_pay_token")
