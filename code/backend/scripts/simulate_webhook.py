#!/usr/bin/env python3
"""Firma y envía un webhook 'codi.qr.payment_received' simulado a tu endpoint (dev/demo local).
  python3 scripts/simulate_webhook.py --url https://.../prod/webhooks/pey --secret whsec_... \
      --tanda ID --round 1 --member MID --amount 100 [--tx TX123]
OJO: la Lambda verifica el pago con GET /transaction en Pey; un tx simulado dará 'not_confirmed'
salvo que apuntes a un servicio con verify_with_api=False (modo demo local)."""
import argparse, json, os, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tanda_core import webhooks

ap = argparse.ArgumentParser()
for k in ("url", "secret", "tanda", "member"):
    ap.add_argument(f"--{k}", required=True)
ap.add_argument("--round", type=int, default=1); ap.add_argument("--amount", type=float, default=100.0)
ap.add_argument("--tx", default=f"SIM{int(time.time())}")
a = ap.parse_args()
body = json.dumps({"amount": a.amount, "transactionId": a.tx, "type": "codi.qr.payment_received", "datePaid": int(time.time()),
                   "metadata": {"trackingKey": "SIM", "externalMetadata": {"tandaId": a.tanda, "round": str(a.round), "memberId": a.member}}})
mid, ts = f"msg_{a.tx}", int(time.time())
req = urllib.request.Request(a.url, data=body.encode(), method="POST", headers={
    "content-type": "application/json", "webhook-id": mid, "webhook-timestamp": str(ts),
    "webhook-signature": webhooks.sign(a.secret, mid, ts, body)})
try:
    with urllib.request.urlopen(req, timeout=20) as r: print(r.status, r.read().decode())
except urllib.error.HTTPError as e: print(e.code, e.read().decode())
