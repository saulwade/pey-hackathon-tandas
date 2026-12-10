"""Revisión adversaria (9 dic 2026) de /orders: entradas que antes tumbaban el Lambda con 500 (Decimal que desborda,
token de tienda no ASCII, fechas con miles de dígitos). Deben ser 400/401, nunca 500."""
import json

import pytest

from handlers import api, wiring
from orders_core.service import OrderError, check_store, parse_amount_cents, parse_ts, store_token
from tanda_core.service import TandaService
from .conftest import SECRET
from .test_orders import orders  # noqa: F401 (fixture)

APP = "app-secret-test-con-longitud-suficiente-1234"


@pytest.mark.parametrize("v", ["1E+999999999", "9E+20", "1e16"])
def test_monto_con_exponente_enorme_es_bad_amount(v):
    with pytest.raises(OrderError) as e:
        parse_amount_cents(v, 10 ** 12)
    assert e.value.code == "bad_amount"


def test_token_de_tienda_no_ascii_es_unauthorized():
    with pytest.raises(OrderError):
        check_store(APP, "tienda1", "é" * 64)


@pytest.mark.parametrize("v", ["9" * 5000, "²", "１２３"])
def test_fecha_rara_es_bad_date(v):
    with pytest.raises(OrderError) as e:
        parse_ts(v)
    assert e.value.code == "bad_date"


def test_http_nunca_500(orders, fake):
    wiring.set_orders(orders)
    wiring.set_service(TandaService(orders.repo, fake), {"PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    try:
        h = {"x-store-id": "tienda1", "x-store-token": store_token(APP, "tienda1")}
        demo = {"x-store-id": "demo-pg", "x-store-token": store_token(APP, "demo-pg")}
        for hh in (h, demo):  # el token demo viaja en un enlace público: cualquiera podía tumbar el Lambda
            r = api.lambda_handler({"httpMethod": "POST", "path": "/orders", "headers": hh,
                                    "body": json.dumps({"amountMxn": "1E+999999999", "reference": "WC-X"})})
            assert r["statusCode"] == 400
        r = api.lambda_handler({"httpMethod": "GET", "path": "/orders", "headers": {**h, "x-store-token": "é" * 64}})
        assert r["statusCode"] == 401
        r = api.lambda_handler({"httpMethod": "GET", "path": "/orders", "headers": h,
                                "queryStringParameters": {"from": "9" * 5000}})
        assert r["statusCode"] == 400
    finally:
        wiring.set_orders(None)
        wiring.set_service(None, None)
