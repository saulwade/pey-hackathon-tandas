"""API REST (API Gateway proxy). Rutas:

  GET  /health
  POST /tandas                                           -> crea tanda
  GET  /tandas/{id}                                      -> ledger público (sin teléfonos/CLABEs)
  GET  /tandas/{id}/events                               -> bitácora pública
  POST /tandas/{id}/members                              -> unirse (devuelve memberToken + memberTokenExpiresAt)
  POST /tandas/{id}/members/{memberId}/token             -> [ese miembro] rota su token (invalida el anterior)
  POST /tandas/{id}/slots/{n}/recover                    -> [organizador] reemite el acceso de quien está en el lugar n
  POST /tandas/{id}/start                                -> [organizador] inicia (requiere CLABEs ACTIVE)
  POST /tandas/{id}/rounds/{n}/charge                    -> [miembro] genera su QR de cuota
  POST /tandas/{id}/rounds/{n}/push                      -> [miembro] cobro CoDi a SU celular registrado ("Pagar desde este cel")
  POST /tandas/{id}/rounds/{n}/confirm                   -> [receptor] confirma "recibí"
  POST /tandas/{id}/rounds/{n}/dispute                   -> [receptor] reporta problema

Autenticación: X-Member-Id + X-Member-Token (token firmado con expiración, ver tanda_core/security.py).
Errores: {error, message[, retryAfterSeconds, peyType]}; 429 con header retry-after cuando se excede el límite.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import time

from tanda_core.logs import log
from tanda_core.security import RateLimited, RateLimiter, app_secret_ok
from tanda_core.service import TandaError
from tanda_core.validation import MAX_BODY_BYTES

from . import orders_api, wiring

CORS = {"access-control-allow-origin": "*", "access-control-allow-headers": "content-type,x-member-token,x-member-id,x-store-id,x-store-token",
        "access-control-allow-methods": "GET,POST,OPTIONS", "content-type": "application/json"}

_STATUS = {"unauthorized": 401, "token_expired": 401, "not_found": 404, "tanda_not_found": 404,
           "contribution_not_found": 404, "round_not_found": 404, "pey_not_configured": 500,
           "body_too_large": 413, "unsupported_media_type": 415}

_ID = r"[A-Za-z0-9_-]{1,64}"


class _BadRequest(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.status = code, status


def _resp(code: int, body, extra_headers: dict | None = None) -> dict:
    return {"statusCode": code, "headers": {**CORS, **(extra_headers or {})}, "body": json.dumps(body, ensure_ascii=False)}


def _err(code: int, error: str, message: str = "", *, retry_after=None, extra: dict | None = None) -> dict:
    body = {"error": error, "message": message or error}
    headers = {}
    if retry_after:
        body["retryAfterSeconds"] = int(retry_after)
        headers["retry-after"] = str(int(retry_after))
    for k, val in (extra or {}).items():
        if val is not None:
            body[k] = val
    return _resp(code, body, headers)


def _parse_body(event) -> dict:
    raw = event.get("body")
    if raw in (None, ""):
        return {}
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError, TypeError):
            raise _BadRequest("bad_json", "Cuerpo inválido")
    size = len(raw) if isinstance(raw, (bytes, bytearray)) else len(str(raw).encode("utf-8", "surrogatepass"))
    if size > MAX_BODY_BYTES:
        raise _BadRequest("body_too_large", "El cuerpo de la petición es demasiado grande", 413)
    try:
        body = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError, TypeError):
        raise _BadRequest("bad_json", "JSON mal formado")
    if not isinstance(body, dict):
        raise _BadRequest("bad_json", "Se esperaba un objeto JSON")
    return body


def _headers(event) -> dict:
    return {str(k).lower(): v for k, v in (event.get("headers") or {}).items()}


def _source_ip(event) -> str:
    ctx = (event.get("requestContext") or {}).get("identity") or {}
    return str(ctx.get("sourceIp") or "unknown")


def _auth(event, svc, limiter: RateLimiter, secret: str, tanda_id: str) -> str:
    """Autentica al miembro; los fallos cuentan para el límite por IP y por memberId (429 al excederse)."""
    h = _headers(event)
    mid, tok = h.get("x-member-id", ""), h.get("x-member-token", "")
    ip = _source_ip(event)
    limiter.check("auth_fail_ip", ip)
    if mid:
        limiter.check("auth_fail_member", f"{tanda_id}:{mid}")
    try:
        svc.authenticate_member(tanda_id, mid, tok, secret)
    except TandaError:
        limiter.hit("auth_fail_ip", ip)
        if mid:
            limiter.hit("auth_fail_member", f"{tanda_id}:{mid}")
        log("auth_failed", "warning", tanda=tanda_id)
        raise
    return mid


def _route(event, method: str, path: str, svc, secret: str, limiter: RateLimiter):
    if path == "/health":
        return _resp(200, {"ok": True})
    is_orders = path == "/orders" or path.startswith("/orders/")
    if (is_orders or (method == "POST" and path != "/tandas")) and not app_secret_ok(secret):
        # fail-closed (hallazgo G-1): sin APP_SECRET válido no se emiten ni aceptan tokens de miembro/tienda
        log("server_misconfigured", "error", reason="APP_SECRET")
        raise TandaError("server_misconfigured", "El servicio no está configurado; intenta más tarde.", http_status=503)
    if is_orders:
        return orders_api.route(event, method, path, _parse_body(event) if method == "POST" else {}, secret, _resp,
                                limiter=limiter, ip=_source_ip(event))
    body = _parse_body(event) if method == "POST" else {}
    ip = _source_ip(event)

    if method == "POST" and path == "/tandas":
        limiter.hit("create_tanda_ip", ip)
        t = svc.create_tanda(name=body.get("name"), contribution_mxn=body.get("contributionMxn"),
                             frequency=body.get("frequency"), max_members=body.get("maxMembers"),
                             mode=body.get("mode", "direct"))
        return _resp(201, {"id": t.id, "status": t.status})
    m = re.fullmatch(rf"/tandas/({_ID})", path)
    if m and method == "GET":
        return _resp(200, svc.public_ledger(m.group(1)))
    m = re.fullmatch(rf"/tandas/({_ID})/events", path)
    if m and method == "GET":
        return _resp(200, svc.public_events(m.group(1)))
    m = re.fullmatch(rf"/tandas/({_ID})/members", path)
    if m and method == "POST":
        tid = m.group(1)
        limiter.hit("join_ip", ip)
        limiter.hit("join_tanda", tid)
        mem = svc.add_member(tid, name=body.get("name"), phone=body.get("phone"), clabe=body.get("clabe"),
                             consent=body.get("consent"), slot=body.get("slot"))
        tok = svc.issue_member_token(tid, mem.id, secret)
        return _resp(201, {"memberId": mem.id, "slot": mem.slot, "bankStatus": mem.bank_status, **tok})
    m = re.fullmatch(rf"/tandas/({_ID})/members/({_ID})/token", path)
    if m and method == "POST":
        tid, target = m.group(1), m.group(2)
        mid = _auth(event, svc, limiter, secret, tid)
        if mid != target:
            raise TandaError("unauthorized", http_status=401)
        limiter.hit("rotate_member", f"{tid}:{mid}")
        return _resp(200, svc.rotate_member_token(tid, mid, secret))
    m = re.fullmatch(rf"/tandas/({_ID})/slots/(\d{{1,3}})/recover", path)
    if m and method == "POST":
        tid, slot = m.group(1), int(m.group(2))
        mid = _auth(event, svc, limiter, secret, tid)
        limiter.hit("recover_member", tid)
        return _resp(200, svc.recover_member_access(tid, mid, slot, secret))
    m = re.fullmatch(rf"/tandas/({_ID})/start", path)
    if m and method == "POST":
        tid = m.group(1)
        mid = _auth(event, svc, limiter, secret, tid)
        if mid != svc._tanda(tid).organizer_member_id:
            raise TandaError("not_organizer", "Solo quien organiza puede iniciar la tanda", http_status=403)
        t = svc.start_tanda(tid, start_date=body.get("startDate"),
                            allow_pending_accounts=body.get("allowPendingAccounts") is True)
        return _resp(200, {"status": t.status, "currentRound": t.current_round})
    m = re.fullmatch(rf"/tandas/({_ID})/rounds/(\d{{1,3}})/(charge|push|confirm|dispute)", path)
    if m and method == "POST":
        tid, n, action = m.group(1), int(m.group(2)), m.group(3)
        mid = _auth(event, svc, limiter, secret, tid)
        if action == "charge":
            limiter.hit("charge_member", f"{tid}:{mid}")
            return _resp(200, svc.create_charge(tid, n, mid))
        if action == "push":
            limiter.hit("push_member", f"{tid}:{mid}")
            return _resp(200, svc.send_push(tid, n, mid))  # el celular sale del registro, nunca del cuerpo
        if action == "confirm":
            r = svc.confirm_receipt(tid, n, mid)
            return _resp(200, {"round": r.number, "status": r.status})
        r = svc.dispute_round(tid, n, mid, body.get("note", ""))
        return _resp(200, {"round": r.number, "status": r.status})
    return _err(404, "not_found", "Ruta no encontrada")


def lambda_handler(event, context=None):
    started = time.time()
    method = event.get("httpMethod", "GET")
    path = (event.get("path") or "/").rstrip("/") or "/"
    if method == "OPTIONS":
        return _resp(204, {})
    try:
        svc = wiring.get_service()
        secret = wiring.get_secrets()["APP_SECRET"]
        limiter = RateLimiter(svc.repo, svc.clock)
        res = _route(event, method, path, svc, secret, limiter)
    except _BadRequest as exc:
        res = _err(exc.status, exc.code, str(exc))
    except RateLimited as exc:
        log("rate_limited", "warning", bucket=exc.bucket)
        res = _err(429, "rate_limited", "Demasiados intentos; espera un momento e intenta de nuevo.", retry_after=exc.retry_after)
    except TandaError as exc:
        status = exc.http_status or _STATUS.get(exc.code, 400)
        res = _err(status, exc.code, str(exc), retry_after=exc.retry_after, extra=exc.extra)
    except Exception as exc:  # noqa: BLE001 - nunca filtrar trazas al cliente
        log("unhandled_error", "error", errorType=type(exc).__name__, path=_template(path))
        res = _err(500, "internal", "Error interno")
    body = res.get("body") or "{}"
    log("http_request", method=method, path=_template(path), status=res["statusCode"],
        ms=int((time.time() - started) * 1000),
        error=(json.loads(body).get("error") if res["statusCode"] >= 400 else None),
        requestId=((event.get("requestContext") or {}).get("requestId")))
    return res


def _template(path: str) -> str:
    """Ruta sin ids (para logs agregables y sin datos de usuario)."""
    p = re.sub(r"^/tandas/[^/]+", "/tandas/{id}", path)
    p = re.sub(r"/members/[^/]+/token$", "/members/{memberId}/token", p)
    p = re.sub(r"/slots/\d+/recover$", "/slots/{n}/recover", p)
    p = re.sub(r"/rounds/\d+/", "/rounds/{n}/", p)
    p = re.sub(r"^/orders/[^/]+", "/orders/{id}", p)
    return p[:80]
