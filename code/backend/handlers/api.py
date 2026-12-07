"""API REST (API Gateway proxy). Rutas:

  GET  /health
  POST /tandas                                           -> crea tanda (devuelve organizerToken tras unirse el organizador)
  GET  /tandas/{id}                                      -> ledger público (sin teléfonos/CLABEs)
  GET  /tandas/{id}/events                               -> bitácora pública
  POST /tandas/{id}/members                              -> unirse (devuelve memberToken)
  POST /tandas/{id}/start                                -> [organizador] inicia (requiere CLABEs ACTIVE)
  POST /tandas/{id}/rounds/{n}/charge                    -> [miembro] genera su QR de cuota
  POST /tandas/{id}/rounds/{n}/confirm                   -> [receptor] confirma "recibí"
  POST /tandas/{id}/rounds/{n}/dispute                   -> [receptor] reporta problema

Autenticación sin sesiones: token = HMAC(APP_SECRET, "tandaId:memberId"), en header X-Member-Token.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import date

from tanda_core.service import TandaError

from . import orders_api, wiring

CORS = {"access-control-allow-origin": "*", "access-control-allow-headers": "content-type,x-member-token,x-member-id",
        "access-control-allow-methods": "GET,POST,OPTIONS", "content-type": "application/json"}


def make_token(app_secret: str, tanda_id: str, member_id: str) -> str:
    return hmac.new(app_secret.encode(), f"{tanda_id}:{member_id}".encode(), hashlib.sha256).hexdigest()


def _auth(event, tanda_id: str) -> str:
    h = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    mid, tok = h.get("x-member-id", ""), h.get("x-member-token", "")
    if not mid or not tok or not hmac.compare_digest(tok, make_token(wiring.get_secrets()["APP_SECRET"], tanda_id, mid)):
        raise TandaError("unauthorized")
    return mid


def _resp(code: int, body) -> dict:
    return {"statusCode": code, "headers": CORS, "body": json.dumps(body)}


_STATUS = {"unauthorized": 401, "tanda_not_found": 404, "contribution_not_found": 404, "round_not_found": 404,
           "pey_charge_failed": 502, "pey_bank_account_failed": 502, "pey_not_configured": 500}


def lambda_handler(event, context=None):
    method = event.get("httpMethod", "GET")
    path = (event.get("path") or "/").rstrip("/") or "/"
    if method == "OPTIONS":
        return _resp(204, {})
    body = json.loads(event.get("body") or "{}") if event.get("body") else {}
    svc = wiring.get_service()
    secret = wiring.get_secrets()["APP_SECRET"]
    try:
        if path == "/health":
            return _resp(200, {"ok": True})
        if path == "/orders" or path.startswith("/orders/"):
            return orders_api.route(event, method, path, body, secret, _resp)
        if method == "POST" and path == "/tandas":
            t = svc.create_tanda(name=body.get("name", ""), contribution_mxn=body.get("contributionMxn", 0),
                                 frequency=body.get("frequency", ""), max_members=int(body.get("maxMembers", 0)),
                                 mode=body.get("mode", "direct"))
            return _resp(201, {"id": t.id, "status": t.status})
        m = re.fullmatch(r"/tandas/([\w-]+)", path)
        if m and method == "GET":
            return _resp(200, svc.public_ledger(m.group(1)))
        m = re.fullmatch(r"/tandas/([\w-]+)/events", path)
        if m and method == "GET":
            return _resp(200, svc.public_events(m.group(1)))
        m = re.fullmatch(r"/tandas/([\w-]+)/members", path)
        if m and method == "POST":
            tid = m.group(1)
            mem = svc.add_member(tid, name=body.get("name", ""), phone=body.get("phone", ""), clabe=body.get("clabe"),
                                 consent=bool(body.get("consent")), slot=body.get("slot"))
            return _resp(201, {"memberId": mem.id, "slot": mem.slot, "bankStatus": mem.bank_status,
                               "memberToken": make_token(secret, tid, mem.id)})
        m = re.fullmatch(r"/tandas/([\w-]+)/start", path)
        if m and method == "POST":
            tid = m.group(1)
            mid = _auth(event, tid)
            if mid != svc._tanda(tid).organizer_member_id:
                raise TandaError("unauthorized")
            t = svc.start_tanda(tid, start_date=date.fromisoformat(body["startDate"]),
                                allow_pending_accounts=bool(body.get("allowPendingAccounts")))
            return _resp(200, {"status": t.status, "currentRound": t.current_round})
        m = re.fullmatch(r"/tandas/([\w-]+)/rounds/(\d+)/(charge|confirm|dispute)", path)
        if m and method == "POST":
            tid, n, action = m.group(1), int(m.group(2)), m.group(3)
            mid = _auth(event, tid)
            if action == "charge":
                return _resp(200, svc.create_charge(tid, n, mid))
            if action == "confirm":
                r = svc.confirm_receipt(tid, n, mid)
                return _resp(200, {"round": r.number, "status": r.status})
            r = svc.dispute_round(tid, n, mid, body.get("note", ""))
            return _resp(200, {"round": r.number, "status": r.status})
        return _resp(404, {"error": "not_found"})
    except TandaError as exc:
        return _resp(_STATUS.get(exc.code, 400), {"error": exc.code, "message": str(exc)})
