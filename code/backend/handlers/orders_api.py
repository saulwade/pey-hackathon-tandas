"""Rutas /orders (bounty WordPress/WooCommerce). Dueño: agente E.

Contrato: api.lambda_handler delega aquí cualquier ruta que empiece con /orders.
Firma estable: route(event, method, path, body, secret, _resp) -> dict (respuesta API Gateway).
"""
from __future__ import annotations

import re

from orders_core.service import OrderError, check_store

from . import wiring


def route(event, method, path, body, secret, _resp):
    h = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    try:
        store = h.get("x-store-id", "")
        check_store(secret, store, h.get("x-store-token", ""))
        o = wiring.get_orders()
        if method == "POST" and path == "/orders":
            return _resp(201, o.create_order(store, body.get("amountMxn", 0), str(body.get("reference", "")), str(body.get("description", ""))))
        m = re.fullmatch(r"/orders/([\w-]+)", path)
        if m and method == "GET":
            return _resp(200, o.get_order(store, m.group(1)))
        return _resp(404, {"error": "not_found"})
    except OrderError as exc:
        return _resp({"unauthorized": 401, "order_not_found": 404, "pey_charge_failed": 502}.get(exc.code, 400), {"error": exc.code})
