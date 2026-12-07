#!/usr/bin/env python3
"""Backend SIMULADO para probar el plugin en WordPress local. Solo stdlib. NO llama a Pey.

Reutiliza el código real (handlers/api.py -> handlers/orders_api.py -> OrdersService + InMemoryRepo) con un
FakePey local que genera QRs falsos. Las rutas /orders son exactamente las del Lambda.

Rutas extra SOLO de desarrollo (no existen en producción):
  POST /dev/pay/{orderId}?amount=<pesos>&late=1   simula que el cliente pagó (registra la transacción en FakePey y
                                                  manda el webhook FIRMADO por la ruta real handlers/webhook.py)
  POST /dev/expire/{orderId}                      adelanta el reloj de esa orden para que expire
  GET  /dev/orders                                lista órdenes (depuración)

Uso:
  export APP_SECRET=$(python3 -c 'import secrets;print(secrets.token_hex(32))')   # aleatorio, NO se guarda
  python3 code/bounty-woocommerce/dev/backend_sim.py --port 8787
  APP_SECRET=$APP_SECRET python3 code/backend/scripts/make_store_token.py tienda-demo
Desde Docker el plugin lo alcanza en http://host.docker.internal:8787 (activa "modo desarrollo" en el plugin,
que permite http SOLO para hosts locales).
"""
from __future__ import annotations

import argparse
import base64
import itertools
import json
import os
import re
import sys
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "backend")))

from handlers import api, webhook, wiring  # noqa: E402
from orders_core.service import OrdersService  # noqa: E402
from tanda_core import webhooks  # noqa: E402
from tanda_core.repo import InMemoryRepo  # noqa: E402
from tanda_core.service import TandaService  # noqa: E402

WEBHOOK_SECRET = "whsec_" + base64.b64encode(os.urandom(24)).decode()  # efímero, solo en memoria


def _png_qr_placeholder(text: str) -> str:
    """PNG 29x29 (escalable) con patrón determinista a partir del texto: NO es un QR CoDi real, solo visual."""
    import hashlib
    n, bits = 29, hashlib.sha256(text.encode()).digest() * 4
    rows = []
    for y in range(n):
        row = bytearray([0])
        for x in range(n):
            corner = next(((x0, y0) for x0, y0 in ((0, 0), (n - 7, 0), (0, n - 7))
                           if x0 <= x < x0 + 7 and y0 <= y < y0 + 7), None)
            if corner:
                fx, fy = x - corner[0], y - corner[1]
                on = fx in (0, 6) or fy in (0, 6) or (2 <= fx <= 4 and 2 <= fy <= 4)
            else:
                on = (bits[(y * n + x) // 8 % len(bits)] >> (x % 8)) & 1
            row.append(0 if on else 255)
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows))

    def chunk(t, d):
        import struct
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    import struct
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 0, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")
    return base64.b64encode(png).decode()


class FakePey:
    """Igual en espíritu a tests/conftest.FakePey. Nunca toca la red."""

    def __init__(self):
        self.counter = itertools.count(1)
        self.transactions, self.qr_transactions, self.qrs = {}, {}, {}

    def create_qr(self, amount, **kw):
        n = next(self.counter)
        qid = f"IDCSIM{n:06d}"
        qs = f"SIMULADO|{qid}|{amount:.2f}|{kw.get('num_ref')}"
        self.qrs[qid] = {"amount": amount, "metadata": kw.get("metadata") or {}}
        return {"id": qid, "qrString": qs, "qrImage": _png_qr_placeholder(qs) if kw.get("generate_image") else None}

    def get_transaction(self, tx_id):
        from tanda_core.pey_client import PeyError
        if tx_id not in self.transactions:
            raise PeyError(404, "NOT_FOUND")
        return self.transactions[tx_id]

    def list_qr_transactions(self, qr_id, next_token=None):
        return {"items": self.qr_transactions.get(qr_id, []), "nextToken": None}


FAKE = FakePey()
REPO = InMemoryRepo()
TX = itertools.count(1)


def setup():
    app_secret = os.environ.get("APP_SECRET")
    if not app_secret or len(app_secret) < 16:
        sys.exit("Define APP_SECRET (aleatorio, >=16 caracteres) en el entorno. No lo guardes en git.")
    wiring.set_service(TandaService(REPO, FAKE), {"APP_SECRET": app_secret, "PEY_WEBHOOK_SECRET": WEBHOOK_SECRET, "PEY_API_KEY": ""})
    wiring.set_orders(OrdersService(REPO, FAKE))


def dev_pay(oid: str, amount=None, late=False) -> dict:
    o = REPO.get_doc(f"ORDER#{oid}", "META")
    if not o:
        return {"error": "order_not_found"}
    pesos = float(amount) if amount is not None else o["amount_cents"] / 100
    tx_id = f"TXSIM{next(TX):06d}"
    date_paid = (o["expires_at"] + 3600) if late else int(time.time())
    tx = {"id": tx_id, "status": "PAID", "amount": pesos, "datePaid": date_paid, "metadata": {"trackingKey": f"SIMRASTREO{tx_id[-4:]}"}}
    FAKE.transactions[tx_id] = tx
    FAKE.qr_transactions.setdefault(o["qr_id"], []).append(tx)
    body = json.dumps({"amount": pesos, "codiQrId": o["qr_id"], "concept": "Pedido", "datePaid": date_paid,
                       "numRef": "1", "transactionId": tx_id, "type": "codi.qr.payment_received",
                       "metadata": {"trackingKey": tx["metadata"]["trackingKey"], "externalMetadata": {"orderId": oid}}})
    mid, ts = f"msg_{tx_id}", int(time.time())
    headers = {"webhook-id": mid, "webhook-timestamp": str(ts), "webhook-signature": webhooks.sign(WEBHOOK_SECRET, mid, ts, body)}
    res = webhook.lambda_handler({"headers": headers, "body": body})
    return {"transactionId": tx_id, "webhook": json.loads(res["body"])}


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # sin headers (no imprime tokens)
        sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0]))

    def _send(self, code, body, headers=None):
        data = body if isinstance(body, (bytes, str)) else json.dumps(body)
        data = data.encode() if isinstance(data, str) else data
        self.send_response(code)
        for k, v in (headers or {"content-type": "application/json"}).items():
            self.send_header(k, v)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _handle(self):
        u = urlparse(self.path)
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        length = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(length).decode() if length else ""
        m = re.fullmatch(r"/dev/pay/([\w-]+)", u.path)
        if m and self.command == "POST":
            return self._send(200, dev_pay(m.group(1), q.get("amount"), q.get("late") == "1"))
        m = re.fullmatch(r"/dev/expire/([\w-]+)", u.path)
        if m and self.command == "POST":
            o = REPO.get_doc(f"ORDER#{m.group(1)}", "META")
            if not o:
                return self._send(404, {"error": "order_not_found"})
            o["expires_at"] = int(time.time()) - 1000
            REPO.put_doc(f"ORDER#{o['id']}", "META", "order", o)
            return self._send(200, {"ok": True})
        if u.path == "/dev/orders":
            return self._send(200, [{k: v for k, v in d.items() if k not in ("qr_image",)}
                                    for (pk, _), d in REPO.docs.items() if pk.startswith("ORDER#")])
        event = {"httpMethod": self.command, "path": u.path, "headers": dict(self.headers.items()),
                 "queryStringParameters": q or None, "body": raw or None}
        try:
            res = api.lambda_handler(event)
        except json.JSONDecodeError:
            return self._send(400, {"error": "bad_json"})
        return self._send(res["statusCode"], res["body"], res.get("headers"))

    do_GET = do_POST = do_OPTIONS = _handle


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    a = ap.parse_args()
    setup()
    print(f"Backend simulado en http://{a.host}:{a.port} (sin Pey real; datos en memoria)", flush=True)
    ThreadingHTTPServer((a.host, a.port), H).serve_forever()


if __name__ == "__main__":
    main()
