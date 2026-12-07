"""Construcción del servicio a partir del entorno (Lambda). En tests se reemplaza con `set_service`."""
from __future__ import annotations

import json
import os
from typing import Optional

from tanda_core.pey_client import PeyClient
from tanda_core.repo import DynamoRepo
from tanda_core.service import TandaService

_service: Optional[TandaService] = None
_secrets: Optional[dict] = None


def set_service(svc: Optional[TandaService], secrets: Optional[dict] = None) -> None:
    global _service, _secrets
    _service, _secrets = svc, secrets


def get_secrets() -> dict:
    """PEY_API_KEY, PEY_WEBHOOK_SECRET, APP_SECRET: de variables de entorno (dev) o de Secrets Manager (PEY_SECRET_ARN)."""
    global _secrets
    if _secrets is None:
        data = {}
        arn = os.environ.get("PEY_SECRET_ARN")
        if arn:
            import boto3
            data = json.loads(boto3.client("secretsmanager").get_secret_value(SecretId=arn)["SecretString"])
        for k in ("PEY_API_KEY", "PEY_WEBHOOK_SECRET", "APP_SECRET"):
            data[k] = os.environ.get(k) or data.get(k, "")
        _secrets = data
    return _secrets


def get_service() -> TandaService:
    global _service
    if _service is None:
        import boto3
        sec = get_secrets()
        cap = os.environ.get("PEY_MAX_AMOUNT_MXN")
        pey = PeyClient(sec["PEY_API_KEY"], max_amount_mxn=float(cap) if cap else None) if sec.get("PEY_API_KEY") else None
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _service = TandaService(DynamoRepo(table), pey)
    return _service


_orders = None


def set_orders(o) -> None:
    global _orders
    _orders = o


def get_orders():
    """OrdersService comparte repo, cliente Pey y tabla con el servicio de tandas."""
    global _orders
    if _orders is None:
        from orders_core.service import OrdersService
        svc = get_service()
        _orders = OrdersService(svc.repo, svc.pey)
    return _orders
