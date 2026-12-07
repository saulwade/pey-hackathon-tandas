#!/usr/bin/env python3
"""Smoke test REAL contra Pey: crea un QR de $0.01 MXN y consulta sus transacciones.
No hay sandbox: esto toca producción. Requiere --yes. Uso:
  PEY_API_KEY=... python3 scripts/smoke_pey.py --yes [--bank-account-id ID]
Pagar el QR desde tu app bancaria para ver el webhook llegar (el $0.01 no se devuelve).
"""
import argparse, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _env import load_env  # noqa: E402
load_env()
if not os.environ.get("PEY_API_KEY"):
    sys.exit("Falta PEY_API_KEY: pégala en code/backend/.env")
from tanda_core.pey_client import PeyClient

ap = argparse.ArgumentParser()
ap.add_argument("--yes", action="store_true", help="confirmo que esto crea un cobro real de $0.01")
ap.add_argument("--bank-account-id")
ap.add_argument("--poll", type=int, default=0, help="segundos a sondear transacciones del QR")
a = ap.parse_args()
if not a.yes:
    sys.exit("Falta --yes (crea un QR real de $0.01 MXN).")
c = PeyClient(os.environ["PEY_API_KEY"], max_amount_mxn=1.0)
qr = c.create_qr(0.01, concept="Smoke test", expiration=3600, num_ref="1", bank_account_id=a.bank_account_id, generate_image=False)
print("QR id:", qr["id"]); print("qrString:", qr["qrString"])
end = time.time() + a.poll
while time.time() < end:
    print(c.list_qr_transactions(qr["id"])); time.sleep(5)
