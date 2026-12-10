"""Cliente mínimo (stdlib) de la GraphQL Admin API de Shopify. Verificado contra shopify.dev (dic 2026):

- Endpoint: POST https://{tienda}.myshopify.com/admin/api/{versión}/graphql.json, header X-Shopify-Access-Token.
- Token (apps del Dev Dashboard en la MISMA organización que la tienda): client credentials grant
  POST https://{tienda}.myshopify.com/admin/oauth/access_token  (x-www-form-urlencoded:
  grant_type=client_credentials, client_id, client_secret) -> {access_token, scope, expires_in: 86399}.
  Las "custom apps" creadas en el admin ya no se pueden crear; si la tienda tiene una vieja, se acepta su token
  fijo (`shpat_...`) como alternativa (SHOPIFY_ADMIN_TOKEN).
- orderMarkAsPaid(input: {id}) -> {order {...}, userErrors {field message}}; scope write_orders y permiso
  mark_orders_as_paid. Crea una venta por el saldo pendiente completo.
- Campos de Order usados: name, confirmationNumber, paymentGatewayNames, currencyCode, presentmentCurrencyCode,
  totalOutstandingSet, currentTotalPriceSet, canMarkAsPaid, cancelledAt, displayFinancialStatus, test. (Sin `customer`: requiere read_customers, que la app no pide.)

El token de acceso solo vive en memoria del contenedor Lambda: nunca se guarda, nunca se loguea.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional

from .security import valid_shop_domain

DEFAULT_API_VERSION = "2026-10"
_CONF_RE = re.compile(r"^[A-Za-z0-9]{1,32}\Z")
TOKEN_REFRESH_MARGIN = 300  # renovar 5 min antes de que venza

ORDER_FIELDS = """
  id legacyResourceId name confirmationNumber paymentGatewayNames currencyCode presentmentCurrencyCode
  canMarkAsPaid cancelledAt displayFinancialStatus test
  totalOutstandingSet { shopMoney { amount currencyCode } }
  currentTotalPriceSet { shopMoney { amount currencyCode } presentmentMoney { amount currencyCode } }
"""
Q_ORDER = "query CodiOrder($id: ID!) { order(id: $id) { %s } }" % ORDER_FIELDS
# orders(query: "confirmation_number:<n>") — filtro documentado en la búsqueda de pedidos (Admin GraphQL 2026-10).
Q_ORDERS_BY_CONF = "query CodiOrderByConf($q: String!) { orders(first: 2, query: $q) { nodes { %s } } }" % ORDER_FIELDS
M_MARK_PAID = ("mutation CodiMarkPaid($input: OrderMarkAsPaidInput!) { orderMarkAsPaid(input: $input) { "
               "userErrors { field message } order { id name canMarkAsPaid displayFinancialStatus "
               "totalOutstandingSet { shopMoney { amount currencyCode } } } } }")

# transport(method, url, headers, body_bytes, timeout) -> (status, dict)
Transport = Callable[[str, str, dict, Optional[bytes], float], tuple]


class ShopifyAdminError(Exception):
    """status 0 = red/timeout (resultado desconocido); code corto, sin secretos."""

    def __init__(self, code: str, status: int = 0):
        super().__init__(f"shopify {status} {code}")
        self.code, self.status = code, status

    @property
    def transient(self) -> bool:
        return self.status in (0, 429) or self.status >= 500


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # nunca seguir redirecciones con el token en headers
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def urllib_transport(method: str, url: str, headers: dict, body: Optional[bytes], timeout: float) -> tuple:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with _opener.open(req, timeout=timeout) as resp:  # noqa: S310 (https fijo a *.myshopify.com)
            raw = resp.read()
            status = resp.status
    except urllib.error.HTTPError as err:
        raw, status = err.read(), err.code
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, {}
    try:
        return status, json.loads(raw) if raw else {}
    except (ValueError, UnicodeDecodeError):
        return status, {}


class ShopifyAdmin:
    def __init__(self, shop: str, *, client_id: str = "", client_secret: str = "", static_token: str = "",
                 api_version: str = DEFAULT_API_VERSION, transport: Optional[Transport] = None,
                 clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep,
                 timeout: float = 8.0, attempts: int = 3):
        if not valid_shop_domain(shop):
            raise ValueError("shop: se espera <tienda>.myshopify.com")
        self.shop, self.api_version = shop, api_version
        self._cid, self._csecret, self._static = client_id, client_secret, static_token
        self._transport = transport or urllib_transport
        self.clock, self.sleep, self.timeout, self.attempts = clock, sleep, timeout, max(1, attempts)
        self._token: Optional[str] = None
        self._token_exp = 0.0

    # ------------------------------------------------------------------ token
    def _access_token(self, force: bool = False) -> str:
        if self._static:
            return self._static
        if not force and self._token and self.clock() < self._token_exp - TOKEN_REFRESH_MARGIN:
            return self._token
        if not self._cid or not self._csecret:
            raise ShopifyAdminError("not_configured")
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": self._cid,
                                       "client_secret": self._csecret}).encode()
        status, data = self._transport("POST", f"https://{self.shop}/admin/oauth/access_token",
                                       {"Content-Type": "application/x-www-form-urlencoded",
                                        "Accept": "application/json"}, body, self.timeout)
        tok = data.get("access_token") if isinstance(data, dict) else None
        if status != 200 or not isinstance(tok, str) or not tok:
            raise ShopifyAdminError("token_failed", status)
        self._token = tok
        try:
            self._token_exp = self.clock() + float(data.get("expires_in") or 3600)
        except (TypeError, ValueError):
            self._token_exp = self.clock() + 3600
        return tok

    # ---------------------------------------------------------------- GraphQL
    def graphql(self, query: str, variables: dict) -> dict:
        """POST a /graphql.json. Reintenta (acotado) 429/5xx/red; renueva el token UNA vez ante 401.
        Para la mutación de pago esto es seguro: el servicio vuelve a leer el pedido antes de cada intento."""
        url = f"https://{self.shop}/admin/api/{self.api_version}/graphql.json"
        payload = json.dumps({"query": query, "variables": variables}).encode()
        refreshed = False
        last = ShopifyAdminError("unknown")
        for attempt in range(self.attempts):
            headers = {"Content-Type": "application/json", "Accept": "application/json",
                       "X-Shopify-Access-Token": self._access_token()}
            status, data = self._transport("POST", url, headers, payload, self.timeout)
            if status == 401 and not refreshed and not self._static:
                refreshed = True
                self._access_token(force=True)
                continue
            if status == 200 and isinstance(data, dict):
                errs = data.get("errors")
                if errs:
                    throttled = any(isinstance(e, dict) and (e.get("extensions") or {}).get("code") == "THROTTLED"
                                    for e in errs) if isinstance(errs, list) else False
                    last = ShopifyAdminError("throttled" if throttled else "graphql_error", 429 if throttled else 400)
                    if not throttled:
                        raise last
                else:
                    return data.get("data") or {}
            else:
                last = ShopifyAdminError("http_error", status)
                if not last.transient:
                    raise last
            if attempt < self.attempts - 1:
                self.sleep(min(0.5 * (2 ** attempt), 4.0))
        raise last

    # --------------------------------------------------------------- pedidos
    @staticmethod
    def order_gid(order_id) -> str:
        return f"gid://shopify/Order/{int(order_id)}"

    def get_order(self, order_id) -> Optional[dict]:
        return (self.graphql(Q_ORDER, {"id": self.order_gid(order_id)}) or {}).get("order")

    def find_by_confirmation(self, confirmation: str) -> list:
        """Pedidos con ese número de confirmación (solo alfanumérico: nada de sintaxis de búsqueda inyectada)."""
        if not isinstance(confirmation, str) or not _CONF_RE.match(confirmation):
            return []
        data = self.graphql(Q_ORDERS_BY_CONF, {"q": f"confirmation_number:{confirmation}"}) or {}
        nodes = ((data.get("orders") or {}).get("nodes")) or []
        return [n for n in nodes if isinstance(n, dict)]

    def mark_as_paid(self, order_id) -> dict:
        res = (self.graphql(M_MARK_PAID, {"input": {"id": self.order_gid(order_id)}}) or {}).get("orderMarkAsPaid") or {}
        return {"userErrors": res.get("userErrors") or [], "order": res.get("order") or {}}
