#!/usr/bin/env python3
"""Genera el token de una tienda (bounties). APP_SECRET debe ser el mismo del Secrets Manager.
  APP_SECRET=... python3 scripts/make_store_token.py mi-tienda"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from orders_core.service import store_token
print(store_token(os.environ["APP_SECRET"], sys.argv[1]))
