#!/usr/bin/env python3
"""API simulada para desarrollar y probar el front de Tanda Clara SIN tocar Pey ni AWS.

Reutiliza el backend REAL (handlers/api.py + TandaService + InMemoryRepo) con un Pey falso en memoria,
así el front se prueba contra el contrato verdadero (mismas rutas, mismos errores, mismo ledger).
Además sirve los archivos estáticos de code/web en el mismo origen.

Uso:
    python3 code/web/dev/mock_server.py                 # http://127.0.0.1:8787
    python3 code/web/dev/mock_server.py --port 9000 --autopay 4

Simulación de pagos (solo en este servidor de desarrollo):
  * --autopay N  : N segundos después de cada POST .../charge llega un webhook firmado "codi.qr.payment_received"
                   (0 = desactivado). Pasa por TandaService.handle_webhook (firma, verificación con GET /transaction).
  * --autopay también aplica a POST .../push ("Pagar desde este cel"): llega "codi.pn.payment_received".
  * POST /dev/autopay {"charge": bool, "push": bool} : activa/desactiva el autopago por QR o por push.
  * POST /dev/pay {"tandaId", "round", "memberId", "kind": "qr"|"pn"}  : paga ya la cuota indicada.
  * POST /dev/bank-status {"status": "ACTIVE"|"PENDING"|...} : estado con que Pey "registra" las CLABEs nuevas.

Nada de esto toca dinero real. Requiere solo la stdlib (y lo que ya importa el backend: boto3 no se usa aquí,
pero `handlers.wiring` lo importa de forma perezosa).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import itertools
import json
import secrets
import struct
import sys
import threading
import time
import zlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

WEB_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = WEB_DIR.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from handlers import api, wiring  # noqa: E402
from tanda_core import webhooks  # noqa: E402
from tanda_core.repo import InMemoryRepo  # noqa: E402
from tanda_core.service import TandaService  # noqa: E402

# Secretos SOLO de desarrollo, generados al arrancar (nunca se escriben a disco).
WEBHOOK_SECRET = "whsec_" + base64.b64encode(secrets.token_bytes(24)).decode()
APP_SECRET = secrets.token_hex(16)
LOCK = threading.RLock()


# --------------------------------------------------------------------------- PNG de muestra
def _png(size_px: int, modules: list[list[bool]], scale: int) -> bytes:
    """PNG en escala de grises (1 byte por píxel) sin dependencias."""
    rows = []
    for y in range(size_px):
        my = y // scale
        row = bytearray([0])  # filtro None
        for x in range(size_px):
            mx = x // scale
            on = 0 <= my < len(modules) and 0 <= mx < len(modules) and modules[my][mx]
            row.append(0x1E if on else 0xFF)
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size_px, size_px, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def sample_qr_png(seed: str) -> str:
    """Imagen con ASPECTO de QR (patrones de posición + módulos pseudoaleatorios). NO es escaneable: es de muestra."""
    n, quiet, scale = 29, 3, 8
    rnd = hashlib.sha256(seed.encode()).digest()
    bits = itertools.cycle(b >> i & 1 for b in rnd * 4 for i in range(8))
    grid = [[False] * (n + 2 * quiet) for _ in range(n + 2 * quiet)]
    for y in range(n):
        for x in range(n):
            grid[y + quiet][x + quiet] = bool(next(bits))
    for oy, ox in ((0, 0), (0, n - 7), (n - 7, 0)):
        for y in range(-1, 8):
            for x in range(-1, 8):
                yy, xx = oy + y, ox + x
                if not (0 <= yy < n and 0 <= xx < n):
                    continue
                ring = max(abs(y - 3), abs(x - 3))
                grid[yy + quiet][xx + quiet] = ring in (0, 1, 3) if y in range(7) and x in range(7) else False
    total = (n + 2 * quiet) * scale
    return base64.b64encode(_png(total, grid, scale)).decode()


# --------------------------------------------------------------------------- Pey falso
class DevPey:
    """Imita las respuestas que consume TandaService (mismos nombres de campo que FakePey de tests/conftest.py)."""

    def __init__(self):
        self.counter = itertools.count(1)
        self.bank_status = "ACTIVE"  # en real tarda hasta 5 días hábiles; aquí se activa al momento
        self.transactions: dict[str, dict] = {}
        self.qrs: dict[str, dict] = {}
        self.pushes: list[dict] = []  # solo últimos 4 dígitos: ni el mock guarda teléfonos completos
        self.qr_image = "none"  # "none": como Pey cuando no manda imagen (el front dibuja el QR) | "sample"

    def register_bank_account(self, alias, name, clabe, **kw):
        return {"id": f"BANKDEV{next(self.counter):04d}", "codiStatus": self.bank_status}

    def get_bank_account(self, bank_id):
        return {"id": bank_id, "codiStatus": self.bank_status}

    def create_qr(self, amount, **kw):
        n = next(self.counter)
        qr_id = f"qrdev{n:04d}"
        qr_string = f"DEMO-CODI|{qr_id}|{amount:.2f}|{kw.get('num_ref') or ''}"
        self.qrs[qr_id] = {"amount": amount, "metadata": kw.get("metadata") or {}}
        return {"id": qr_id, "qrString": qr_string,
                "qrImage": sample_qr_png(qr_string) if kw.get("generate_image") and self.qr_image == "sample" else None}

    def create_push(self, amount, phone, **kw):
        self.pushes.append({"amount": amount, "last4": str(phone)[-4:], "metadata": kw.get("metadata") or {}})
        return {"transactionId": f"PUSHDEV{next(self.counter)}", "codiId": "0" * 20}

    def get_transaction(self, tx_id):
        return self.transactions[tx_id]

    def list_qr_transactions(self, qr_id, next_token=None):
        # Forma real de Pey (ver docs/CONTRACTS.md "Cambios de A"): {"items": [...], "nextToken": null}
        return {"items": [dict(t) for t in self.transactions.values() if t.get("qrId") == qr_id], "nextToken": None}


PEY = DevPey()
SERVICE = TandaService(InMemoryRepo(), PEY)
wiring.set_service(SERVICE, {"APP_SECRET": APP_SECRET, "PEY_API_KEY": "", "PEY_WEBHOOK_SECRET": WEBHOOK_SECRET})


def simulate_payment(tanda_id: str, rnd: int, member_id: str, kind: str = "qr") -> dict:
    """Envía al servicio un webhook firmado como lo haría Pey y deja la transacción consultable (status PAID)."""
    with LOCK:
        c = SERVICE.repo.get_contribution(tanda_id, rnd, member_id)
        if c is None:
            return {"status": "unmatched"}
        amount = c.expected_cents / 100
        tx_id = "TXDEV" + secrets.token_hex(6).upper()
        tracking = "CODI" + time.strftime("%y%m%d") + secrets.token_hex(5).upper()
        now = int(time.time())
        is_pn = kind == "pn"
        PEY.transactions[tx_id] = {"id": tx_id, "status": "PAID", "amount": amount, "datePaid": now,
                                   "qrId": None if is_pn else c.qr_id}
        event = {
            "amount": amount, "transactionId": tx_id, "datePaid": now, "concept": "Tanda",
            "type": "codi.pn.payment_received" if is_pn else "codi.qr.payment_received",
            "metadata": {"trackingKey": tracking,
                         "externalMetadata": {"tandaId": tanda_id, "round": str(rnd), "memberId": member_id}},
        }
        if not is_pn:
            event["codiQrId"] = c.qr_id or ""  # solo los pagos de QR traen codiQrId
        body = json.dumps(event)
        mid = f"msg_{tx_id}"
        headers = {"webhook-id": mid, "webhook-timestamp": str(now),
                   "webhook-signature": webhooks.sign(WEBHOOK_SECRET, mid, now, body)}
        return SERVICE.handle_webhook(headers, body, WEBHOOK_SECRET)


# --------------------------------------------------------------------------- HTTP
API_PREFIXES = ("/health", "/tandas", "/orders")


class Handler(SimpleHTTPRequestHandler):
    server_version = "TandaClaraDev/1.0"
    autopay = 5.0
    autopay_kinds = {"charge": True, "push": True}

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(WEB_DIR), **kw)

    def log_message(self, fmt, *args):  # logs cortos, sin headers (no imprimir tokens)
        sys.stderr.write("[dev] %s %s\n" % (self.command, urlsplit(self.path).path))

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, code: int, payload, extra_headers: dict | None = None):
        data = json.dumps(payload).encode()
        self.send_response(code)
        for k, v in (extra_headers or {}).items():
            if k.lower() != "content-type":
                self.send_header(k, v)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> str:
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n).decode() if n else ""

    def _is_api(self, path: str) -> bool:
        return any(path == p or path.startswith(p + "/") for p in API_PREFIXES)

    def _lambda(self, method: str, path: str):
        body = self._body() if method == "POST" else ""
        event = {"httpMethod": method, "path": path, "headers": dict(self.headers.items()), "body": body or None,
                 "requestContext": {"identity": {"sourceIp": self.client_address[0]}, "requestId": secrets.token_hex(6)}}
        delay = float(self.headers.get("X-Dev-Delay-Ms") or 0) / 1000  # para ver skeletons en pruebas
        if delay:
            time.sleep(min(delay, 5))
        with LOCK:
            try:
                res = api.lambda_handler(event)
            except Exception as exc:  # noqa: BLE001 — el server de desarrollo no debe caerse
                self._send_json(500, {"error": "internal", "message": type(exc).__name__})
                return
        payload = json.loads(res["body"]) if res.get("body") else {}
        if method == "POST" and res["statusCode"] == 200 and path.endswith("/charge"):
            payload["simulated"] = True  # campo extra SOLO del mock: el front muestra "Modo desarrollo"
        self._send_json(res["statusCode"], payload, res.get("headers"))
        action = path.rsplit("/", 1)[-1]
        if (method == "POST" and res["statusCode"] == 200 and action in ("charge", "push") and self.autopay > 0
                and self.autopay_kinds.get(action)):
            parts = path.strip("/").split("/")  # tandas/{id}/rounds/{n}/charge|push
            mid = {k.lower(): v for k, v in self.headers.items()}.get("x-member-id", "")
            kind = "pn" if action == "push" else "qr"
            t = threading.Timer(self.autopay, simulate_payment, args=(parts[1], int(parts[3]), mid, kind))
            t.daemon = True
            t.start()

    def do_OPTIONS(self):
        path = urlsplit(self.path).path
        if self._is_api(path):
            return self._lambda("OPTIONS", path)
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        path = urlsplit(self.path).path.rstrip("/") or "/"
        if self._is_api(path):
            return self._lambda("GET", path)
        return super().do_GET()

    def do_POST(self):
        path = urlsplit(self.path).path.rstrip("/") or "/"
        if path == "/dev/pay":
            d = json.loads(self._body() or "{}")
            return self._send_json(200, simulate_payment(d.get("tandaId", ""), int(d.get("round", 0)), d.get("memberId", ""),
                                                         "pn" if d.get("kind") == "pn" else "qr"))
        if path == "/dev/autopay":
            d = json.loads(self._body() or "{}")
            for k in ("charge", "push"):
                if k in d:
                    Handler.autopay_kinds[k] = bool(d[k])
            return self._send_json(200, dict(Handler.autopay_kinds))
        if path == "/dev/pushes":
            return self._send_json(200, {"pushes": PEY.pushes})
        if path == "/dev/bank-status":
            d = json.loads(self._body() or "{}")
            PEY.bank_status = str(d.get("status", "ACTIVE"))
            return self._send_json(200, {"bankStatus": PEY.bank_status})
        if self._is_api(path):
            return self._lambda("POST", path)
        self._send_json(404, {"error": "not_found"})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--autopay", type=float, default=5.0, help="segundos tras el QR para simular el pago (0 = no)")
    ap.add_argument("--qr-image", choices=("none", "sample"), default="none",
                    help="none = qrImage null (el front genera el QR desde qrString); sample = PNG de muestra no escaneable")
    args = ap.parse_args()
    Handler.autopay = args.autopay
    PEY.qr_image = args.qr_image
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Tanda Clara (dev) en http://{args.host}:{args.port}/  · autopay={args.autopay}s · Ctrl+C para salir", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
