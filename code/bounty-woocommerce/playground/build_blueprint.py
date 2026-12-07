#!/usr/bin/env python3
"""Genera el blueprint de WordPress Playground de la tienda demo y su enlace público. Solo stdlib.

El token de tienda NO se guarda en git: se calcula aquí (HMAC con APP_SECRET, igual que el backend) o se pasa por
STORE_TOKEN, y solo se escribe en playground/blueprint.local.json (ignorado por git) y en el enlace que imprime.

APP_SECRET se toma del entorno o de code/backend/.env (como make secrets).
Uso (tienda dedicada a la demo pública; ver code/bounty-woocommerce/DEMO.md):
  APP_SECRET=... python3 code/bounty-woocommerce/playground/build_blueprint.py            # enlace con el plugin de GitHub (main)
  APP_SECRET=... python3 code/bounty-woocommerce/playground/build_blueprint.py --inline   # incrusta el plugin local (probar sin push)
  python3 code/bounty-woocommerce/playground/build_blueprint.py --fake-token --inline     # prueba de humo: token falso (el backend responde 401)
Opciones: --api-base URL (por defecto el API desplegado) · --store-id ID (por defecto demo-playground) · --ref main
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.abspath(os.path.join(HERE, "..", "pey-codi-gateway"))
REPO = "https://github.com/saulwade/pey-hackathon-tandas"
PLUGIN_PATH_IN_REPO = "code/bounty-woocommerce/pey-codi-gateway"
DEFAULT_API = "https://fjmr06g7y4.execute-api.us-east-1.amazonaws.com/prod"
PLUGIN_EXT = (".php", ".js", ".css", ".txt")


def plugin_tree(root: str) -> dict:
    """FileTree ({nombre: texto | subárbol}) para un recurso literal:directory (solo texto del plugin)."""
    out = {}
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if os.path.isdir(path):
            out[name] = plugin_tree(path)
        elif name.endswith(PLUGIN_EXT):
            with open(path, encoding="utf-8") as fh:
                out[name] = fh.read()
    return out


def build(api_base: str, store_id: str, token: str, inline: bool, ref: str) -> dict:
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(/[A-Za-z0-9._-]+)*", api_base):
        sys.exit("api-base debe ser https sin query ni comillas")
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,40}", store_id):
        sys.exit("store-id inválido")
    if not re.fullmatch(r"[a-f0-9]{64}", token):
        sys.exit("token inválido (64 hex)")
    with open(os.path.join(HERE, "setup.php"), encoding="utf-8") as fh:
        setup = fh.read().replace("__API_BASE__", api_base).replace("__STORE_ID__", store_id).replace("__STORE_TOKEN__", token)
    with open(os.path.join(HERE, "demo-mu-plugin.php"), encoding="utf-8") as fh:
        mu = fh.read()
    if inline:
        plugin = {"resource": "literal:directory", "name": "pey-codi-gateway", "files": plugin_tree(PLUGIN_DIR)}
    else:
        plugin = {"resource": "git:directory", "url": REPO, "ref": ref, "path": PLUGIN_PATH_IN_REPO}
    return {
        "$schema": "https://playground.wordpress.net/blueprint-schema.json",
        "meta": {"title": "Tienda demo CoDi (Pey) · WooCommerce", "author": "tandaclara",
                 "description": "WooCommerce + Pey CoDi Gateway contra el backend en AWS. Cobros reales de $1 MXN o menos."},
        "landingPage": "/",
        "preferredVersions": {"php": "8.3", "wp": "latest"},
        "features": {"networking": True},
        "login": True,
        "steps": [
            {"step": "installPlugin", "pluginData": {"resource": "wordpress.org/plugins", "slug": "woocommerce"},
             "options": {"activate": True}, "progress": {"caption": "Instalando WooCommerce"}},
            {"step": "installPlugin", "pluginData": plugin, "options": {"activate": True},
             "progress": {"caption": "Instalando Pey CoDi Gateway"}},
            {"step": "writeFile", "path": "/wordpress/wp-content/mu-plugins/tienda-demo-codi.php", "data": mu},
            {"step": "setSiteLanguage", "language": "es_MX"},
            {"step": "runPHP", "code": setup, "progress": {"caption": "Creando productos y configurando CoDi"}},
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api-base", default=os.environ.get("API_BASE", DEFAULT_API))
    ap.add_argument("--store-id", default=os.environ.get("STORE_ID", "demo-playground"))
    ap.add_argument("--ref", default="main", help="rama/tag/commit del repo público para el plugin")
    ap.add_argument("--inline", action="store_true", help="incrustar el plugin local en vez de bajarlo de GitHub")
    ap.add_argument("--fake-token", action="store_true", help="token falso (solo para probar la tienda; no cobra)")
    ap.add_argument("--out", default=os.path.join(HERE, "blueprint.local.json"))
    a = ap.parse_args()
    # Igual que los scripts del backend: lee code/backend/.env si existe (no imprime valores ni pisa el entorno).
    sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "backend", "scripts")))
    try:
        from _env import load_env  # noqa: E402
        load_env()
    except ImportError:
        pass

    if a.fake_token:
        token = "0" * 64
    elif os.environ.get("STORE_TOKEN"):
        token = os.environ["STORE_TOKEN"].strip()
    elif os.environ.get("APP_SECRET"):
        token = hmac.new(os.environ["APP_SECRET"].encode(), f"store:{a.store_id}".encode(), hashlib.sha256).hexdigest()
    else:
        sys.exit("Define APP_SECRET (o STORE_TOKEN) o ponlo en code/backend/.env; o usa --fake-token")

    bp = build(a.api_base.rstrip("/"), a.store_id, token, a.inline, a.ref)
    old = os.umask(0o077)
    try:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(bp, fh, ensure_ascii=False, indent=1)
    finally:
        os.umask(old)
    url = "https://playground.wordpress.net/#" + urllib.parse.quote(json.dumps(bp, ensure_ascii=False, separators=(",", ":")))
    print(f"Blueprint: {a.out}  ({len(url)} caracteres de enlace)", file=sys.stderr)
    print(url)


if __name__ == "__main__":
    main()
