#!/usr/bin/env python3
"""Registra una CLABE en Pey para recibir cobros CoDi (tarda hasta 5 días hábiles en quedar ACTIVE).
  PEY_API_KEY=... python3 scripts/register_bank_account.py --alias Saul --name "NOMBRE LEGAL" --clabe 18dígitos
  PEY_API_KEY=... python3 scripts/register_bank_account.py --status BANK_ACCOUNT_ID"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _env import load_env  # noqa: E402
load_env()
if not os.environ.get("PEY_API_KEY"):
    sys.exit("Falta PEY_API_KEY: pégala en code/backend/.env")
from tanda_core.pey_client import PeyClient

ap = argparse.ArgumentParser()
ap.add_argument("--alias"); ap.add_argument("--name"); ap.add_argument("--clabe"); ap.add_argument("--status")
a = ap.parse_args()
c = PeyClient(os.environ["PEY_API_KEY"])
if a.status:
    print(c.get_bank_account(a.status))
else:
    if not (a.alias and a.name and a.clabe): sys.exit("Faltan --alias --name --clabe")
    print(c.register_bank_account(a.alias, a.name, a.clabe))
