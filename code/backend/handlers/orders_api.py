"""Rutas /orders (bounty WordPress/WooCommerce). Dueño: agente E.

Contrato: api.lambda_handler delega aquí cualquier ruta que empiece con /orders.
Firma estable: route(event, method, path, body, secret, _resp) -> dict (respuesta API Gateway).

  POST /orders                 {amountMxn, reference, description?}  -> 201 orden nueva | 200 orden reutilizada (misma referencia)
  GET  /orders/{id}            -> estado (concilia con Pey si sigue pendiente/expirada)
  GET  /orders?status=&from=&to=&limit=&cursor=   -> reporte de la tienda, más recientes primero
Todas requieren X-Store-Id + X-Store-Token. Errores: {error: code}.
"""
from __future__ import annotations

import re

from orders_core.service import OrderError, check_store, parse_amount_cents

from . import wiring

_HTTP = {"unauthorized": 401, "order_not_found": 404, "not_found": 404, "reference_conflict": 409,
         "order_in_progress": 409, "pey_charge_failed": 502, "pey_unknown_outcome": 502, "pey_verify_failed": 502,
         "pey_not_configured": 500, "amount_over_cap": 422, "demo_amount_cap": 422, "demo_list_disabled": 403}

# Tiendas `demo-*` (p. ej. la de WordPress Playground): su token viaja dentro de un enlace público, así que se
# limitan más: tope $1 MXN por orden, 30 órdenes/10 min por tienda y 10 por IP, y sin listado de órdenes.
DEMO_PREFIX = "demo-"
DEMO_MAX_CENTS = 100


def _limit_create(limiter, store: str, ip) -> None:
    if limiter is None:
        return
    if store.startswith(DEMO_PREFIX):
        limiter.hit("order_create_demo_ip", ip or "unknown")  # en Playground la IP es la del navegador del visitante
        limiter.hit("order_create_demo_store", store)
    else:
        limiter.hit("order_create_store", store)  # tiendas reales: todas salen de la IP del servidor, no se limita por IP


def route(event, method, path, body, secret, _resp, *, limiter=None, ip=None):
    h = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    try:
        store = h.get("x-store-id", "") or ""
        check_store(secret, store, h.get("x-store-token", "") or "")
        o = wiring.get_orders()
        if path == "/orders" and method == "POST":
            if not isinstance(body, dict):
                raise OrderError("bad_body")
            is_demo = store.startswith(DEMO_PREFIX)
            if is_demo and parse_amount_cents(body.get("amountMxn"), 10**12) > DEMO_MAX_CENTS:
                raise OrderError("demo_amount_cap")
            _limit_create(limiter, store, ip)
            res = o.create_order(store, body.get("amountMxn"), body.get("reference"), body.get("description", ""))
            return _resp(200 if res.get("reused") else 201, res)
        if path == "/orders" and method == "GET":
            if store.startswith(DEMO_PREFIX):
                raise OrderError("demo_list_disabled")
            q = event.get("queryStringParameters") or {}
            return _resp(200, o.list_orders(store, status=q.get("status"), ts_from=q.get("from"), ts_to=q.get("to"),
                                            limit=q.get("limit"), cursor=q.get("cursor")))
        m = re.fullmatch(r"/orders/([A-Za-z0-9_-]{1,40})", path)
        if m and method == "GET":
            return _resp(200, o.get_order(store, m.group(1)))
        return _resp(404, {"error": "not_found"})
    except OrderError as exc:
        return _resp(_HTTP.get(exc.code, 400), {"error": exc.code})
