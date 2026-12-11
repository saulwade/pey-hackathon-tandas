"""Construcción del servicio a partir del entorno (Lambda). En tests se reemplaza con `set_service`."""
from __future__ import annotations

import json
import os
from typing import Optional

from tanda_core.logs import log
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
            if not _secret_usable(k, data[k]):
                # fail-closed (hallazgo G-1): un marcador como "CAMBIAR" es público; tratarlo como vacío hace que
                # tokens, firmas y llamadas a Pey se rechacen en vez de aceptar lo que cualquiera puede firmar.
                if data[k]:
                    log("secret_not_configured", "error", name=k)
                data[k] = ""
        _secrets = data
    return _secrets


MIN_APP_SECRET_LEN_PROD = 24  # deploy.sh genera token_urlsafe(32) = 43 caracteres


def _secret_usable(name: str, value) -> bool:
    """Validación del cargador de producción (en tests los secretos se inyectan con set_service)."""
    from tanda_core import security, webhooks
    if not isinstance(value, str) or not value or value.strip().lower() in security.PLACEHOLDER_SECRETS:
        return False
    if name == "APP_SECRET":
        return security.app_secret_ok(value) and len(value) >= MIN_APP_SECRET_LEN_PROD
    if name == "PEY_WEBHOOK_SECRET":
        try:
            return value.startswith("whsec_") and len(webhooks._key(value)) >= webhooks.MIN_KEY_BYTES
        except webhooks.WebhookVerificationError:
            return False
    return True


def get_service() -> TandaService:
    global _service
    if _service is None:
        import boto3
        sec = get_secrets()
        cap = os.environ.get("PEY_MAX_AMOUNT_MXN")
        pey = PeyClient(sec["PEY_API_KEY"], max_amount_mxn=float(cap) if cap else None) if sec.get("PEY_API_KEY") else None
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        # allow_collector=False (default, explícito): producción nunca concentra pagos de terceros (reglas §7).
        clabes = [c.strip() for c in os.environ.get("API_KEY_ACCOUNT_CLABES", "").split(",") if c.strip()]
        _service = TandaService(DynamoRepo(table), pey, allow_collector=False, api_key_account_clabes=clabes)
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
