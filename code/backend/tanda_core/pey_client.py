"""Cliente mínimo (stdlib) para la API de Pey (https://api.pey.mx).

Fuente de verdad: https://docs.pey.mx/openapi.json ("CoDi API", info.version 2026-10-20, leída el 2026-12-06)
y las páginas de webhooks/tipos de docs.pey.mx. Reglas verificadas en el OpenAPI:

  - Auth: `Authorization: Bearer <PEY_API_KEY>` (components.securitySchemes, scheme bearer). Base `https://api.pey.mx`.
  - NO hay sandbox: se prueba en producción con $0.01 MXN.
  - NO hay idempotency key -> NO reintentar POST a ciegas. Timeout/corte/5xx (salvo 503) en un POST => resultado
    desconocido (PeyUnknownOutcome): conciliar con GET antes de reintentar.
  - Montos: `amount` es `number` en **pesos MXN** (no centavos). Internamente usamos centavos enteros; el que llama
    convierte con `models.to_pesos(cents)` / `models.to_cents(pesos)`. Este cliente rechaza montos con más de 2
    decimales (fracciones de centavo) para que la conversión sea exacta.
  - POST /codi/qr: amount >= 0 (0 = monto libre); expiration entero en SEGUNDOS, 0 = sin expirar, si se envía >= 360;
    numRef ^[0-9]{1,7}$ (default "0"); concept <= 40 chars; generateImage (qrImage = PNG base64, o null si falló).
    Respuesta 201 {id (IDC de Banxico), qrString, qrImage}. Un QR puede pagarse VARIAS veces hasta expirar.
  - POST /codi/pn: 0 < amount <= 1,000,000; phoneNumber ^[0-9]{10}$; expiration >= 360 (default 360).
    Respuesta 200 {transactionId, codiId}.
  - metadata (QR, push, payment link): <= 50 pares; clave <= 40; valor escalar <= 500; Pey lo devuelve como string
    en `metadata.externalMetadata` de la transacción/webhook.
  - bankAccountId solo existe en CoDi QR y CoDi push (la cuenta debe estar `codiStatus: ACTIVE`).
  - Listados de transacciones: query `nextToken`; respuesta {items: [...], nextToken: string|null}.
    QR: 20 por página; api-key y bank-account: 80 por página.
  - Errores: {"error": {"type", "message", "requestId"}}.
"""
from __future__ import annotations

import http.client
import json
import math
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Iterator, Optional

from .clabe import is_valid_clabe

BASE_URL = "https://api.pey.mx"
_NUMREF_RE = re.compile(r"^[0-9]{1,7}$")
_PHONE_RE = re.compile(r"^[0-9]{10}$")
_CLABE_RE = re.compile(r"^[0-9]{18}$")

QR_CONCEPT_MAX = 40
EXPIRATION_MIN_SECONDS = 360
PUSH_AMOUNT_MAX = 1_000_000
CLIENT_REFERENCE_MAX = 255
QR_TX_PAGE_SIZE = 20
API_KEY_TX_PAGE_SIZE = 80
BANK_ACCOUNT_TX_PAGE_SIZE = 80


class PeyError(Exception):
    def __init__(self, status: int, type_: str = "", message: str = "", request_id: str = "", body: Any = None):
        super().__init__(f"Pey {status} {type_}: {message} (requestId={request_id})")
        self.status = status
        self.type = type_
        self.message = message
        self.request_id = request_id
        self.body = body

    @property
    def retriable(self) -> bool:
        """True si repetir la MISMA petición es seguro y puede funcionar (red/429/5xx en GET)."""
        return self.status == 0 or self.status == 429 or self.status >= 500


class PeyUnknownOutcome(PeyError):
    """Timeout/corte/5xx después de enviar un POST: no sabemos si Pey lo procesó. Conciliar con GET."""

    def __init__(self, detail: str = "", *, status: int = 0, type_: str = "UNKNOWN_OUTCOME", request_id: str = "", body: Any = None):
        super().__init__(status, type_, detail, request_id, body)

    @property
    def retriable(self) -> bool:  # nunca reintentar a ciegas
        return False


class _Secret:
    """Guarda la API key sin exponerla en repr/str/vars()."""

    __slots__ = ("_v",)

    def __init__(self, value: str):
        self._v = value

    def reveal(self) -> str:
        return self._v

    def __repr__(self) -> str:
        return "***"

    __str__ = __repr__


Transport = Callable[[str, str, dict, Optional[bytes], float], "tuple[int, Any]"]


def _decode(raw: bytes) -> Any:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {"raw": raw[:500].decode(errors="replace")}


def _urllib_transport(method: str, url: str, headers: dict, body: Optional[bytes], timeout: float):
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (https fija)
            return resp.status, _decode(resp.read())
    except urllib.error.HTTPError as err:
        return err.code, _decode(err.read())


def _check_amount(amount: Any, field: str = "amount") -> float:
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError(f"{field}: debe ser número (pesos MXN)")
    if not math.isfinite(amount):
        raise ValueError(f"{field}: no finito")
    if abs(amount * 100 - round(amount * 100)) > 1e-6:
        raise ValueError(f"{field}: máximo 2 decimales (centavos)")
    return amount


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
        # Pey guarda y devuelve todo como string; lo convertimos aquí para que el valor de ida y vuelta sea idéntico.
        v = str(v)
        if len(v) > 500:
            raise ValueError("metadata: valor > 500 chars")
        out[k] = v
    return out


def _path_id(value: str, field: str = "id") -> str:
    if not value or not isinstance(value, str):
        raise ValueError(f"{field} vacío")
    if value in (".", ".."):  # quote() no codifica puntos: /transaction/.. podría normalizarse a otra ruta
        raise ValueError(f"{field} inválido")
    return urllib.parse.quote(value, safe="")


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
        get_attempts: int = 3,
    ):
        if not api_key:
            raise ValueError("PEY_API_KEY vacío")
        self._api_key = _Secret(api_key)
        self.base_url = base_url.rstrip("/")
        self._transport = transport or _urllib_transport
        self.timeout = timeout
        # Tope de seguridad: no hay sandbox, todo es producción. En dev usa 1.0 (un peso).
        self.max_amount_mxn = max_amount_mxn
        self._sleep = sleep
        self.get_attempts = max(1, get_attempts)

    def __repr__(self) -> str:  # nunca imprimir la llave
        return f"PeyClient(base_url={self.base_url!r}, api_key=***)"

    __str__ = __repr__

    # ------------------------------------------------------------------ http
    def _request(self, method: str, path: str, body: Optional[dict] = None, query: Optional[dict] = None):
        url = self.base_url + path
        if query:
            q = {k: v for k, v in query.items() if v is not None}
            if q:
                url += "?" + urllib.parse.urlencode(q)
        headers = {"Authorization": f"Bearer {self._api_key.reveal()}", "Accept": "application/json"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        is_get = method == "GET"
        # GET: reintentos con backoff. POST: solo 1 reintento ante 503 (OpenAPI: "endpoint temporarily under
        # maintenance" -> no procesado). Cualquier otra falla de POST no se reintenta.
        attempts = self.get_attempts if is_get else 2
        last_detail = ""
        for attempt in range(attempts):
            try:
                status, payload = self._transport(method, url, headers, data, self.timeout)
            except (TimeoutError, socket.timeout, OSError, http.client.HTTPException) as exc:
                # TimeoutError, URLError, ConnectionResetError, RemoteDisconnected, IncompleteRead...
                kind = "timeout" if isinstance(exc, (TimeoutError, socket.timeout)) else "error de red"
                reason = getattr(exc, "reason", None) or type(exc).__name__
                last_detail = f"{kind} en {method} {path}: {reason}"
                if not is_get:
                    raise PeyUnknownOutcome(last_detail) from exc
                if attempt < attempts - 1:
                    self._sleep(0.5 * (2 ** attempt))
                continue
            if 200 <= status < 300:
                return payload
            err = payload.get("error") if isinstance(payload, dict) else None
            err = err if isinstance(err, dict) else {}
            etype, emsg, rid = str(err.get("type", "")), str(err.get("message", "")), str(err.get("requestId", ""))
            retriable = (status in (429, 500, 502, 503, 504)) if is_get else status == 503
            if retriable and attempt < attempts - 1:
                self._sleep(0.5 * (2 ** attempt))
                continue
            if not is_get and status >= 500 and status != 503:
                # 500/502/504 tras enviar el POST: pudo haberse procesado.
                raise PeyUnknownOutcome(f"HTTP {status} en {method} {path}: {emsg}", status=status,
                                        type_=etype or "UNKNOWN_OUTCOME", request_id=rid, body=payload)
            raise PeyError(status, etype, emsg, rid, payload)
        raise PeyError(0, "NETWORK", last_detail)

    # --------------------------------------------------------------- guards
    def _guard_amount(self, amount: Any) -> float:
        amount = _check_amount(amount)
        if amount < 0:
            raise ValueError("amount negativo")
        if self.max_amount_mxn is not None and amount > self.max_amount_mxn:
            raise ValueError(f"amount {amount} excede el tope de seguridad {self.max_amount_mxn} (no hay sandbox)")
        return amount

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
        """POST /codi/qr -> 201 {id (IDC), qrString, qrImage (PNG base64 | null)}. amount en pesos; 0 = monto libre."""
        self._guard_amount(amount)
        if concept is not None and len(concept) > QR_CONCEPT_MAX:
            raise ValueError("concept: máximo 40 caracteres")
        if isinstance(expiration, bool) or not isinstance(expiration, int):
            raise ValueError("expiration: entero en segundos")
        if expiration != 0 and expiration < EXPIRATION_MIN_SECONDS:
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
        expiration: int = EXPIRATION_MIN_SECONDS,
        num_ref: str = "0",
        bank_account_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> dict:
        """POST /codi/pn -> 200 {transactionId, codiId}. OJO: la notificación NO llega a todos los bancos."""
        self._guard_amount(amount)
        if not (0 < amount <= PUSH_AMOUNT_MAX):
            raise ValueError("amount push: > 0 y <= 1,000,000")
        if not _PHONE_RE.match(str(phone_number)):
            raise ValueError("phoneNumber: exactamente 10 dígitos")
        if isinstance(expiration, bool) or not isinstance(expiration, int) or expiration < EXPIRATION_MIN_SECONDS:
            raise ValueError("expiration push: entero, mínimo 360 segundos")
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
        """POST /bank-account -> 200 {id, codiStatus: PENDING|PROCESSING|ACTIVE|ERROR}. Hasta 5 días hábiles en ACTIVE."""
        if not (1 <= len(alias) <= 255 and 1 <= len(name) <= 255):
            raise ValueError("alias y name: 1 a 255 caracteres")
        if not (_CLABE_RE.match(clabe or "") and is_valid_clabe(clabe)):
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
        """GET /bank-account/{id} -> {id, alias, name, clabe, entity, taxId?, codiStatus, errorMessage?, dateCreated}."""
        return self._request("GET", f"/bank-account/{_path_id(bank_account_id)}")

    # ------------------------------------------------------------ transactions
    def get_transaction(self, transaction_id: str) -> dict:
        """GET /transaction/{id} -> {id, status: PENDING|PAID, amount (pesos), amountBreakdown, currency, paymentMethod,
        payableType, payableId, description, applicationFee, dateCreated, datePaid?, metadata}.
        Ojo: el id de un QR (IDC) NO es una transacción; usa list_qr_transactions."""
        return self._request("GET", f"/transaction/{_path_id(transaction_id)}")

    def list_qr_transactions(self, codi_qr_id: str, next_token: Optional[str] = None) -> dict:
        """GET /transaction/codi/qr/{idc}?nextToken= -> {items: [...20 máx, más nuevas primero], nextToken: str|null}."""
        return self._request("GET", f"/transaction/codi/qr/{_path_id(codi_qr_id)}", query={"nextToken": next_token})

    def list_api_key_transactions(self, next_token: Optional[str] = None) -> dict:
        """GET /transaction/api-key?nextToken= -> {items: [...80 máx], nextToken: str|null}."""
        return self._request("GET", "/transaction/api-key", query={"nextToken": next_token})

    def list_bank_account_transactions(self, bank_account_id: str, next_token: Optional[str] = None) -> dict:
        """GET /transaction/bank-account/{id}?nextToken= -> {items: [...80 máx, solo PAID], nextToken: str|null}."""
        return self._request("GET", f"/transaction/bank-account/{_path_id(bank_account_id)}", query={"nextToken": next_token})

    @staticmethod
    def iter_pages(fetch: Callable[[Optional[str]], dict], *, max_pages: int = 50) -> Iterator[dict]:
        """Recorre `items` siguiendo `nextToken` hasta null. Uso: iter_pages(lambda t: c.list_qr_transactions(qr, t))."""
        token: Optional[str] = None
        seen: set = set()
        for _ in range(max_pages):
            page = fetch(token) or {}
            yield from page.get("items") or []
            token = page.get("nextToken")
            if not token or token in seen:
                return
            seen.add(token)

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
        """POST /payment-link/create -> 200 {id, url}. successUrl/backUrl HTTPS. Liquida a la cuenta de la API key."""
        self._guard_amount(amount)
        if amount <= 0:
            raise ValueError("amount > 0")
        if not (success_url.startswith("https://") and back_url.startswith("https://")):
            raise ValueError("successUrl/backUrl deben ser HTTPS")
        body: dict = {"amount": amount, "successUrl": success_url, "backUrl": back_url, "hasTip": has_tip, "isMultiplePayments": is_multiple_payments}
        if client_reference_id:
            if len(client_reference_id) > CLIENT_REFERENCE_MAX:
                raise ValueError("clientReferenceId: máximo 255 caracteres")
            body["clientReferenceId"] = client_reference_id
        m = _meta(metadata)
        if m:
            body["metadata"] = m
        return self._request("POST", "/payment-link/create", body)

    def update_payment_link(self, link_id: str, amount: float) -> dict:
        """POST /payment-link/update {paymentLinkId, amount} -> 200 {id, amount}. Solo mientras esté PENDING (409 si no)."""
        if not link_id:
            raise ValueError("paymentLinkId vacío")
        self._guard_amount(amount)
        if amount <= 0:
            raise ValueError("amount > 0")
        return self._request("POST", "/payment-link/update", {"paymentLinkId": link_id, "amount": amount})

    def get_payment_link(self, link_id: str) -> dict:
        """GET /payment-link/{id} -> {id, amount, status: PENDING|PROCESSING|PAID|PARTIAL, ..., transactions: [...]}."""
        return self._request("GET", f"/payment-link/{_path_id(link_id)}")
