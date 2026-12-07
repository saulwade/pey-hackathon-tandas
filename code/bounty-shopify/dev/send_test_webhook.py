#!/usr/bin/env python3
"""Prueba el backend desplegado SIN tienda: firma un webhook `orders/create` como Shopify (HMAC-SHA256 base64 del
cuerpo crudo con el client secret) y luego pide el QR como lo haría la extensión (session token HS256 + número de
confirmación). Solo stdlib. Lee SHOPIFY_* del entorno (ver ../.env.example); nunca imprime secretos.

  set -a; . code/bounty-shopify/.env; set +a
  python3 code/bounty-shopify/dev/send_test_webhook.py --amount 0.01 --yes

OJO: si Pey está configurado, esto crea un QR REAL por el monto indicado (no cobra nada hasta que alguien lo paga).
Por eso exige --yes y el monto por defecto es $0.01.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def session_token(secret: str, client_id: str, shop: str) -> str:
    now = int(time.time())
    head = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64url(json.dumps({"dest": shop, "aud": client_id, "exp": now + 300, "nbf": now, "iat": now,
                               "jti": secrets.token_hex(8)}).encode())
    sig = _b64url(hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


def http(method: str, url: str, headers: dict, body: bytes | None = None) -> tuple:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 (URL del propio despliegue)
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--amount", default="0.01", help="total del pedido simulado en MXN (por defecto 0.01)")
    ap.add_argument("--order-id", default=str(9_000_000_000_000 + int(time.time()) % 1_000_000))
    ap.add_argument("--gateway", default="CoDi (pago con QR desde tu banco)")
    ap.add_argument("--yes", action="store_true", help="confirmo que puede crearse un QR real en Pey")
    a = ap.parse_args()
    env = {k: os.environ.get(k, "") for k in ("SHOPIFY_SHOP", "SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET",
                                              "SHOPIFY_WEBHOOK_URL", "SHOPIFY_PAYMENT_URL")}
    missing = [k for k, v in env.items() if not v or "REEMPLAZA" in v]
    if missing:
        print("Faltan variables:", ", ".join(missing))
        return 2
    if not a.yes:
        print("Agrega --yes (puede crear un QR real en Pey por", a.amount, "MXN).")
        return 2
    conf = secrets.token_hex(5).upper()
    payload = {"id": int(a.order_id), "admin_graphql_api_id": f"gid://shopify/Order/{a.order_id}", "name": "#PRUEBA",
               "currency": "MXN", "presentment_currency": "MXN", "financial_status": "pending",
               "payment_gateway_names": [a.gateway], "confirmation_number": conf, "cancelled_at": None, "test": True,
               "current_total_price": a.amount, "total_price": a.amount,
               "current_total_price_set": {"shop_money": {"amount": a.amount, "currency_code": "MXN"},
                                           "presentment_money": {"amount": a.amount, "currency_code": "MXN"}}}
    raw = json.dumps(payload).encode()
    sig = base64.b64encode(hmac.new(env["SHOPIFY_CLIENT_SECRET"].encode(), raw, hashlib.sha256).digest()).decode()
    st, body = http("POST", env["SHOPIFY_WEBHOOK_URL"], {
        "Content-Type": "application/json", "X-Shopify-Hmac-Sha256": sig, "X-Shopify-Topic": "orders/create",
        "X-Shopify-Shop-Domain": env["SHOPIFY_SHOP"], "X-Shopify-Webhook-Id": secrets.token_hex(8),
        "X-Shopify-API-Version": "2026-10"}, raw)
    print("webhook orders/create ->", st, body)
    tok = session_token(env["SHOPIFY_CLIENT_SECRET"], env["SHOPIFY_CLIENT_ID"], env["SHOPIFY_SHOP"])
    st, body = http("GET", f"{env['SHOPIFY_PAYMENT_URL']}?order={a.order_id}&c={conf}", {"Authorization": f"Bearer {tok}"})
    shown = {k: (v[:24] + "…" if isinstance(v, str) and len(v) > 24 else v) for k, v in body.items() if k != "qrImage"}
    print("payment ->", st, json.dumps(shown, ensure_ascii=False))
    if body.get("payUrl"):
        print("Página hospedada:", body["payUrl"])
    return 0 if st == 200 else 1


if __name__ == "__main__":
    sys.exit(main())
