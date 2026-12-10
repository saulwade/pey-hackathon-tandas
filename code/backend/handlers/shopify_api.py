"""Lambda de las rutas /shopify/* (bounty Shopify). Solo existe en el stack con `cdk deploy -c shopify=true`.

  POST /shopify/webhooks     webhooks de Shopify (orders/create, orders/cancelled, temas de cumplimiento).
                             HMAC-SHA256 base64 del cuerpo CRUDO en X-Shopify-Hmac-Sha256 (client secret).
                             200 procesado/duplicado/ignorado · 401 firma inválida · 400 cuerpo malo · 413 · 500 transitorio.
  GET  /shopify/payment?order=<id|gid>&c=<número de confirmación>   + Authorization: Bearer <session token>
  GET  /shopify/payment?order=<id>&t=<token del enlace>
       -> {status: pending|paid|cancelled|not_applicable, orderName, amountMxn, amountCents,
           qrString?, qrImage?, expiresAt?, payUrl?}   (CORS *, como exige Shopify para extensiones)
       401 unauthorized · 404 not_found · 400 bad_order_id · 503 qr_unavailable|shopify_unavailable|not_configured
  GET  /shopify/pay?order=&t=   página de pago hospedada (respaldo: abrir en otro dispositivo / compartir)
  GET  /shopify/pay.js          su script (CSP estricta: sin inline)
  POST /shopify/reconcile      X-Store-Id + X-Store-Token (mismo esquema que /orders) -> reintenta marcar pagados.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from typing import Optional

from orders_core.service import OrderError, check_store
from shopify_core.admin import DEFAULT_API_VERSION, ShopifyAdmin
from shopify_core.security import ShopifyAuthError, secret_usable, valid_shop_domain, verify_webhook
from shopify_core.service import ShopifyConfig, ShopifyError, ShopifyService
from tanda_core.logs import log

from . import wiring

MAX_WEBHOOK_BYTES = 512 * 1024
CORS = {"access-control-allow-origin": "*", "access-control-allow-headers": "authorization, content-type",
        "access-control-allow-methods": "GET, OPTIONS"}
_HTTP = {"unauthorized": 401, "not_found": 404, "bad_order_id": 400, "qr_unavailable": 503,
         "shopify_unavailable": 503, "not_configured": 503, "bad_payload": 400}

_shopify: Optional[ShopifyService] = None
_shopify_secrets: Optional[dict] = None


# ------------------------------------------------------------------ wiring
def set_shopify(svc: Optional[ShopifyService]) -> None:
    global _shopify
    _shopify = svc


def _secrets() -> dict:
    """SHOPIFY_CLIENT_ID, SHOPIFY_CLIENT_SECRET, SHOPIFY_ADMIN_TOKEN (opcional): entorno (dev) o Secrets Manager
    (SHOPIFY_SECRET_ARN, secreto SEPARADO del de Pey). Marcadores ("CAMBIAR") se tratan como vacío (fail-closed)."""
    global _shopify_secrets
    if _shopify_secrets is None:
        data = {}
        arn = os.environ.get("SHOPIFY_SECRET_ARN")
        if arn:
            import boto3
            data = json.loads(boto3.client("secretsmanager").get_secret_value(SecretId=arn)["SecretString"])
        out = {}
        for k in ("SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET", "SHOPIFY_ADMIN_TOKEN"):
            v = os.environ.get(k) or data.get(k, "") or ""
            if v.strip().upper() in ("CAMBIAR", "CHANGEME", "...") or (k == "SHOPIFY_CLIENT_SECRET" and v and not secret_usable(v)):
                log("secret_not_configured", "error", name=k)
                v = ""
            out[k] = v
        _shopify_secrets = out
    return _shopify_secrets


def get_shopify() -> Optional[ShopifyService]:
    """None si la integración no está configurada (SHOPIFY_SHOP vacío o inválido)."""
    global _shopify
    if _shopify is None:
        shop = (os.environ.get("SHOPIFY_SHOP") or "").strip().lower()
        if not valid_shop_domain(shop):
            return None
        sec = _secrets()
        cfg = ShopifyConfig(shop=shop, client_id=sec["SHOPIFY_CLIENT_ID"], client_secret=sec["SHOPIFY_CLIENT_SECRET"],
                            gateway_match=(os.environ.get("SHOPIFY_GATEWAY_MATCH") or "codi").strip().lower(),
                            pay_page_url=os.environ.get("SHOPIFY_PAY_PAGE_URL", ""))
        api_version = os.environ.get("SHOPIFY_API_VERSION") or DEFAULT_API_VERSION
        _shopify = ShopifyService(
            wiring.get_service().repo, wiring.get_orders(), cfg,
            admin_factory=lambda: ShopifyAdmin(shop, client_id=sec["SHOPIFY_CLIENT_ID"],
                                               client_secret=sec["SHOPIFY_CLIENT_SECRET"],
                                               static_token=sec["SHOPIFY_ADMIN_TOKEN"], api_version=api_version))
    return _shopify


def notify_codi_result(result) -> None:
    """Gancho del webhook de Pey (handlers/webhook.py): si la orden pagada es de Shopify, marcar el pedido.
    Nunca lanza: el pago ya quedó registrado; lo pendiente se concilia."""
    try:
        svc = get_shopify()
        if svc is not None:
            svc.on_codi_result(result)
    except Exception as exc:  # noqa: BLE001
        log("shopify_hook_error", "error", errorType=type(exc).__name__)


# ------------------------------------------------------------------ helpers
def _resp(code: int, body, *, cors: bool = False, ctype: str = "application/json", extra: Optional[dict] = None) -> dict:
    headers = {"content-type": ctype, "cache-control": "no-store", "x-content-type-options": "nosniff"}
    if cors:
        headers.update(CORS)
    headers.update(extra or {})
    return {"statusCode": code, "headers": headers, "body": body if isinstance(body, str) else json.dumps(body)}


def _raw_body(event) -> bytes:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw, validate=True)
    return raw if isinstance(raw, bytes) else raw.encode()


def _pay_page_url(event) -> str:
    rc = event.get("requestContext") or {}
    dom, stage = rc.get("domainName"), rc.get("stage")
    if not dom or not stage:
        return ""
    return f"https://{dom}/{stage}/shopify/pay"


# ------------------------------------------------------------------ handler
def lambda_handler(event, context=None):
    method = (event.get("httpMethod") or "GET").upper()
    path = event.get("path") or ""
    if method == "OPTIONS":
        return _resp(204, "", cors=True)
    try:
        if path == "/shopify/pay" and method == "GET":
            return _resp(200, PAY_HTML, ctype="text/html; charset=utf-8", extra={"content-security-policy": PAY_CSP,
                                                                                "referrer-policy": "no-referrer",
                                                                                "x-frame-options": "DENY"})
        if path == "/shopify/pay.js" and method == "GET":
            return _resp(200, PAY_JS, ctype="text/javascript; charset=utf-8", extra={"cache-control": "max-age=300"})
        svc = get_shopify()
        if svc is None:
            return _resp(503, {"error": "not_configured"}, cors=path == "/shopify/payment")
        if path == "/shopify/webhooks" and method == "POST":
            return _webhook(event, svc)
        if path == "/shopify/payment" and method == "GET":
            return _payment(event, svc)
        if path == "/shopify/reconcile" and method == "POST":
            return _reconcile(event, svc)
        return _resp(404, {"error": "not_found"})
    except ShopifyError as exc:
        log("shopify_request_denied", "warning", path=path, error=exc.code)
        return _resp(_HTTP.get(exc.code, 400), {"error": exc.code}, cors=path == "/shopify/payment")
    except Exception as exc:  # noqa: BLE001
        log("shopify_unhandled_error", "error", errorType=type(exc).__name__)
        return _resp(500, {"error": "internal"}, cors=path == "/shopify/payment")


def _webhook(event, svc: ShopifyService) -> dict:
    try:
        raw = _raw_body(event)
    except (binascii.Error, ValueError, TypeError):
        return _resp(400, {"error": "invalid_webhook"})
    if len(raw) > MAX_WEBHOOK_BYTES:
        return _resp(413, {"error": "body_too_large"})
    h = {str(k).lower(): v for k, v in (event.get("headers") or {}).items()}
    try:
        verify_webhook(svc.cfg.client_secret, raw, h.get("x-shopify-hmac-sha256"))
    except ShopifyAuthError as exc:
        log("shopify_webhook_rejected", "warning", reason=str(exc))
        return _resp(401, {"error": "invalid_webhook"})
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return _resp(400, {"error": "invalid_webhook"})
    topic = str(h.get("x-shopify-topic") or "")
    wid = str(h.get("x-shopify-webhook-id") or "")[:80]
    result = svc.handle_webhook(topic, str(h.get("x-shopify-shop-domain") or ""), payload)
    log("shopify_webhook", topic=topic, webhookId=wid, status=result.get("status"), reason=result.get("reason"))
    return _resp(200, result)


def _payment(event, svc: ShopifyService) -> dict:
    q = event.get("queryStringParameters") or {}
    h = {str(k).lower(): v for k, v in (event.get("headers") or {}).items()}
    auth = str(h.get("authorization") or "")
    session = auth[7:].strip() if auth[:7].lower() == "bearer " else ""
    if not svc.cfg.pay_page_url:
        svc.cfg.pay_page_url = _pay_page_url(event)
    oid, rec = svc.authorize(q.get("order"), session_token=session, confirmation=str(q.get("c") or ""),
                             pay_tok=str(q.get("t") or "") if not session else "")
    return _resp(200, svc.payment(oid, rec), cors=True)


def _reconcile(event, svc: ShopifyService) -> dict:
    h = {str(k).lower(): v for k, v in (event.get("headers") or {}).items()}
    store = str(h.get("x-store-id") or "")
    try:
        check_store(wiring.get_secrets().get("APP_SECRET", ""), store, str(h.get("x-store-token") or ""))
    except OrderError:
        return _resp(401, {"error": "unauthorized"})
    if store != svc.cfg.store_id:
        return _resp(401, {"error": "unauthorized"})
    return _resp(200, svc.reconcile())


# ------------------------------------------------------------ página hospedada
PAY_STYLE = (":root{color-scheme:light}body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;"
             "background:#f6f7f9;color:#1b1f24}main{max-width:420px;margin:0 auto;padding:24px 16px;text-align:center}"
             "h1{font-size:1.3rem;margin:.2em 0}.monto{font-size:2rem;font-weight:700;margin:.3em 0}"
             "img{width:260px;height:260px;image-rendering:pixelated;background:#fff;border-radius:12px;padding:8px}"
             ".ok{color:#0a7a3d;font-weight:600}.muted{color:#5b6470;font-size:.9rem}"
             "ol{text-align:left;color:#3b434d;font-size:.95rem}code{word-break:break-all;font-size:.75rem}"
             "button{font:inherit;padding:.6em 1em;border-radius:8px;border:1px solid #c9ced6;background:#fff}")
PAY_CSP = ("default-src 'none'; script-src 'self'; connect-src 'self'; img-src data:; "
           f"style-src 'sha256-{base64.b64encode(hashlib.sha256(PAY_STYLE.encode()).digest()).decode()}'; "
           "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
PAY_HTML = f"""<!doctype html>
<html lang="es-MX"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>Paga tu pedido con CoDi</title><style>{PAY_STYLE}</style></head>
<body><main>
<h1 id="titulo">Paga tu pedido con CoDi</h1>
<p class="monto" id="monto"></p>
<div id="qr"></div>
<p id="estado" class="muted">Cargando…</p>
<ol id="pasos" hidden>
<li>Abre la app de tu banco y elige <b>CoDi</b> o <b>Pagar con QR</b>.</li>
<li>Escanea este código (desde otro teléfono o computadora) y confirma el pago.</li>
<li>Esta página se actualiza sola cuando el pago llega.</li></ol>
<p class="muted">El pago va directo por SPEI/CoDi de Banxico. No compartas este enlace.</p>
</main><script src="pay.js"></script></body></html>"""
PAY_JS = r"""(function () {
  'use strict';
  var p = new URLSearchParams(location.search);
  var order = p.get('order') || '', t = p.get('t') || '';
  var $ = function (id) { return document.getElementById(id); };
  var timer = null;
  function money(m) { return m ? '$' + Number(m).toLocaleString('es-MX', {minimumFractionDigits: 2}) + ' MXN' : ''; }
  function show(d) {
    if (d.orderName) { $('titulo').textContent = 'Pedido ' + d.orderName; }
    $('monto').textContent = money(d.amountMxn);
    var qr = $('qr'); qr.textContent = '';
    if (d.status === 'pending') {
      if (d.qrImage && /^[A-Za-z0-9+/=]+$/.test(d.qrImage)) {
        var img = document.createElement('img'); img.alt = 'Código QR CoDi'; img.src = 'data:image/png;base64,' + d.qrImage;
        qr.appendChild(img);
      } else if (d.qrString) {
        var c = document.createElement('code'); c.textContent = d.qrString; qr.appendChild(c);
      }
      $('pasos').hidden = false;
      $('estado').className = 'muted';
      $('estado').textContent = 'Esperando tu pago…';
    } else if (d.status === 'paid') {
      $('pasos').hidden = true; $('estado').className = 'ok';
      $('estado').textContent = '¡Pago recibido! Ya puedes cerrar esta página.'; stop();
    } else if (d.status === 'cancelled') {
      $('pasos').hidden = true; $('estado').textContent = 'Este pedido fue cancelado.'; stop();
    } else { $('estado').textContent = 'Este pedido no se paga con CoDi.'; stop(); }
  }
  function stop() { if (timer) { clearInterval(timer); timer = null; } }
  function load() {
    fetch('payment?order=' + encodeURIComponent(order) + '&t=' + encodeURIComponent(t), {cache: 'no-store'})
      .then(function (r) { return r.json().then(function (d) { return {ok: r.ok, d: d}; }); })
      .then(function (x) {
        if (x.ok) { show(x.d); return; }
        $('estado').textContent = x.d && x.d.error === 'unauthorized' ? 'Enlace inválido.' : 'No pudimos cargar el pago. Reintentando…';
        if (x.d && x.d.error === 'unauthorized') { stop(); }
      })
      .catch(function () { $('estado').textContent = 'Sin conexión. Reintentando…'; });
  }
  if (!/^[0-9]{1,20}$/.test(order) || !/^[0-9a-f]{32}$/.test(t)) {
    $('estado').textContent = 'Enlace inválido.'; return;
  }
  load(); timer = setInterval(load, 8000);
})();
"""
