"""Cliente mínimo (stdlib) para la API de Pey (https://api.pey.mx).

Fuente de verdad: https://docs.pey.mx/openapi.json (leída el 2026-12-06). Reglas relevantes:
  - Auth: header `Authorization: Bearer <PEY_API_KEY>`.
  - NO hay sandbox: se prueba en producción con $0.01 MXN (los pagos a la cuenta de prueba no se devuelven).
  - NO hay idempotency key -> NO reintentar POST a ciegas. Ante timeout de lectura en un POST el resultado es
    desconocido (PeyUnknownOutcome): reconciliar con GET antes de reintentar.
  - expiration (QR/push) va en SEGUNDOS; 0 = sin expiración (solo QR); si se envía debe ser >= 360.
  - numRef: string numérico de 1 a 7 dígitos.  concept QR: máx 40 caracteres.
  - metadata: máx 50 pares; clave <= 40; valor <= 500; solo escalares (se devuelven como string).
  - bankAccountId solo aplica a CoDi QR y CoDi push (los payment links liquidan a la cuenta de la API key).
"""
from __future__ import annotations

import json
import re
import socket
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Optional

from .clabe import is_valid_clabe

BASE_URL = "https://api.pey.mx"
_NUMREF_RE = re.compile(r"^[0-9]{1,7}$")
_PHONE_RE = re.compile(r"^[0-9]{10}$")


class PeyError(Exception):
    def __init__(self, status: int, type_: str = "", message: str = "", request_id: str = "", body: Any = None):
        super().__init__(f"Pey {status} {type_}: {message} (requestId={request_id})")
        self.status = status
        self.type = type_
        self.message = message
        self.request_id = request_id
        self.body = body


class PeyUnknownOutcome(PeyError):
    """Timeout/corte después de enviar un POST: no sabemos si Pey lo procesó. Conciliar con GET."""

    def __init__(self, detail: str = ""):
        super().__init__(0, "UNKNOWN_OUTCOME", detail)


Transport = Callable[[str, str, dict, Optional[bytes], float], "tuple[int, Any]"]


def _urllib_transport(method: str, url: str, headers: dict, body: Optional[bytes], timeout: float):
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (https fija)
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as err:
        raw = err.read()
        try:
            return err.code, (json.loads(raw) if raw else {})
        except json.JSONDecodeError:
            return err.code, {"raw": raw.decode(errors="replace")}


def _meta(metadata: Optional[dict]) -> Optional[dict]:
    if not metadata:
        return None
    if len(metadata) > 50:
        raise ValueError("metadata: máximo 50 pares")
    out = {}
    for k, v in metadata.items():
        k = str(k)
        if len(k) > 40:
            raise ValueError(f"metadata: clave > 40 chars: {k[:20]}…")
        if isinstance(v, (dict, list, tuple, set)):
            raise ValueError("metadata: solo valores escalares")
        v = str(v)
        if len(v) > 500:
            raise ValueError("metadata: valor > 500 chars")
        out[k] = v
    return out


class PeyClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = BASE_URL,
        transport: Optional[Transport] = None,
        timeout: float = 20.0,
        max_amount_mxn: Optional[float] = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if not api_key:
            raise ValueError("PEY_API_KEY vacío")
        self._api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._transport = transport or _urllib_transport
        self.timeout = timeout
        # Tope de seguridad: no hay sandbox, todo es producción. En dev usa 1.0 (un peso).
        self.max_amount_mxn = max_amount_mxn
        self._sleep = sleep

    def __repr__(self) -> str:  # nunca imprimir la llave
        return f"PeyClient(base_url={self.base_url!r}, api_key=***)"

    # ------------------------------------------------------------------ http
    def _request(self, method: str, path: str, body: Optional[dict] = None, query: Optional[dict] = None):
        url = self.base_url + path
        if query:
            qs = "&".join(f"{k}={v}" for k, v in query.items() if v is not None)
            if qs:
                url += "?" + qs
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        data = json.dumps(body).encode() if body is not None else None
        attempts = 3 if method == "GET" else 2  # POST: 1 reintento solo si fue 503 (no procesado)
        last_exc: Optional[Exception] = None
        for attempt in range(attempts):
            try:
                status, payload = self._transport(method, url, headers, data, self.timeout)
            except (socket.timeout, TimeoutError) as exc:
                if method != "GET":
                    raise PeyUnknownOutcome(f"timeout en {method} {path}") from exc
                last_exc = exc
                self._sleep(0.5 * (2 ** attempt))
                continue
            except urllib.error.URLError as exc:
                # error de conexión: para POST puede haberse enviado o no -> desconocido
                if method != "GET":
                    raise PeyUnknownOutcome(f"error de red en {method} {path}: {exc.reason}") from exc
                last_exc = exc
                self._sleep(0.5 * (2 ** attempt))
                continue
            if status < 300:
                return payload
            err = (payload or {}).get("error", {}) if isinstance(payload, dict) else {}
            retriable = status in (429, 500, 502, 503, 504) if method == "GET" else status == 503
            if retriable and attempt < attempts - 1:
                self._sleep(0.5 * (2 ** attempt))
                continue
            raise PeyError(status, err.get("type", ""), err.get("message", ""), err.get("requestId", ""), payload)
        raise PeyError(0, "NETWORK", str(last_exc))

    # --------------------------------------------------------------- guards
    def _guard_amount(self, amount: float) -> None:
        if amount < 0:
            raise ValueError("amount negativo")
        if self.max_amount_mxn is not None and amount > self.max_amount_mxn:
            raise ValueError(f"amount {amount} excede el tope de seguridad {self.max_amount_mxn} (no hay sandbox)")

    # ---------------------------------------------------------------- CoDi QR
    def create_qr(
        self,
        amount: float,
        *,
        concept: Optional[str] = None,
        expiration: int = 0,
        num_ref: str = "0",
        bank_account_id: Optional[str] = None,
        metadata: Optional[dict] = None,
        generate_image: bool = False,
    ) -> dict:
        """POST /codi/qr -> 201 {id (IDC), qrString, qrImage|None}. amount=0 => monto libre."""
        self._guard_amount(amount)
        if concept is not None and len(concept) > 40:
            raise ValueError("concept: máximo 40 caracteres")
        if expiration != 0 and expiration < 360:
            raise ValueError("expiration debe ser 0 (sin expirar) o >= 360 segundos")
        if not _NUMREF_RE.match(str(num_ref)):
            raise ValueError("numRef: 1 a 7 dígitos")
        body: dict = {"amount": amount, "expiration": expiration, "numRef": str(num_ref)}
        if concept is not None:
            body["concept"] = concept
        if bank_account_id:
            body["bankAccountId"] = bank_account_id
        if generate_image:
            body["generateImage"] = True
        m = _meta(metadata)
        if m:
            body["metadata"] = m
        return self._request("POST", "/codi/qr", body)

    # --------------------------------------------------------------- CoDi push
    def create_push(
        self,
        amount: float,
        phone_number: str,
        *,
        concept: Optional[str] = None,
        expiration: int = 360,
        num_ref: str = "0",
        bank_account_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> dict:
        """POST /codi/pn -> 200 {transactionId, codiId}. OJO: la notificación NO llega a todos los bancos."""
        self._guard_amount(amount)
        if not (0 < amount <= 1_000_000):
            raise ValueError("amount push: > 0 y <= 1,000,000")
        if not _PHONE_RE.match(str(phone_number)):
            raise ValueError("phoneNumber: exactamente 10 dígitos")
        if expiration < 360:
            raise ValueError("expiration push: mínimo 360 segundos")
        if not _NUMREF_RE.match(str(num_ref)):
            raise ValueError("numRef: 1 a 7 dígitos")
        body: dict = {"amount": amount, "phoneNumber": str(phone_number), "expiration": expiration, "numRef": str(num_ref)}
        if concept:
            body["concept"] = concept
        if bank_account_id:
            body["bankAccountId"] = bank_account_id
        m = _meta(metadata)
        if m:
            body["metadata"] = m
        return self._request("POST", "/codi/pn", body)

    # ------------------------------------------------------------ bank account
    def register_bank_account(self, alias: str, name: str, clabe: str, *, entity: str = "PERSON", tax_id: Optional[str] = None) -> dict:
        """POST /bank-account -> {id, codiStatus: PENDING|PROCESSING|ACTIVE|ERROR}. Hasta 5 días hábiles en ACTIVE."""
        if not (1 <= len(alias) <= 255 and 1 <= len(name) <= 255):
            raise ValueError("alias y name: 1 a 255 caracteres")
        if not is_valid_clabe(clabe):
            raise ValueError("CLABE inválida (18 dígitos con dígito verificador)")
        if entity not in ("PERSON", "BUSINESS"):
            raise ValueError("entity: PERSON o BUSINESS")
        body = {"alias": alias, "name": name, "clabe": clabe, "entity": entity}
        if tax_id:
            if len(tax_id) not in (12, 13):
                raise ValueError("taxId (RFC): 12 o 13 caracteres")
            body["taxId"] = tax_id
        return self._request("POST", "/bank-account", body)

    def get_bank_account(self, bank_account_id: str) -> dict:
        return self._request("GET", f"/bank-account/{bank_account_id}")

    # ------------------------------------------------------------ transactions
    def get_transaction(self, transaction_id: str) -> dict:
        """GET /transaction/{id} -> {status: PENDING|PAID, amount, paymentMethod, payableType, datePaid, metadata, ...}"""
        return self._request("GET", f"/transaction/{transaction_id}")

    def list_qr_transactions(self, codi_qr_id: str, next_token: Optional[str] = None) -> dict:
        """GET /transaction/codi/qr/{idc} (20 por página). Nombre del parámetro de paginación: nextToken (sin verificar)."""
        return self._request("GET", f"/transaction/codi/qr/{codi_qr_id}", query={"nextToken": next_token})

    def list_api_key_transactions(self, next_token: Optional[str] = None) -> dict:
        """GET /transaction/api-key (hasta 80 por página)."""
        return self._request("GET", "/transaction/api-key", query={"nextToken": next_token})

    def list_bank_account_transactions(self, bank_account_id: str, next_token: Optional[str] = None) -> dict:
        return self._request("GET", f"/transaction/bank-account/{bank_account_id}", query={"nextToken": next_token})

    # ----------------------------------------------------------- payment links
    def create_payment_link(
        self,
        amount: float,
        success_url: str,
        back_url: str,
        *,
        client_reference_id: Optional[str] = None,
        metadata: Optional[dict] = None,
        is_multiple_payments: bool = False,
        has_tip: bool = False,
    ) -> dict:
        """POST /payment-link/create -> {id, url}. successUrl/backUrl deben ser HTTPS. Liquida a la cuenta de la API key."""
        self._guard_amount(amount)
        if amount <= 0:
            raise ValueError("amount > 0")
        if not (success_url.startswith("https://") and back_url.startswith("https://")):
            raise ValueError("successUrl/backUrl deben ser HTTPS")
        body: dict = {"amount": amount, "successUrl": success_url, "backUrl": back_url, "hasTip": has_tip, "isMultiplePayments": is_multiple_payments}
        if client_reference_id:
            body["clientReferenceId"] = client_reference_id[:255]
        m = _meta(metadata)
        if m:
            body["metadata"] = m
        return self._request("POST", "/payment-link/create", body)

    def get_payment_link(self, link_id: str) -> dict:
        return self._request("GET", f"/payment-link/{link_id}")
