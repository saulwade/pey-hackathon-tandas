#!/usr/bin/env python3
"""Prueba E2E del plugin en WordPress local con Playwright (Chromium headless) + backend simulado.

Requisitos: WordPress levantado con setup_wp.sh y backend_sim.py corriendo en :8787.
  pip install playwright && python -m playwright install chromium
  python code/bounty-woocommerce/dev/e2e_playwright.py
Capturas en code/bounty-woocommerce/screenshots/. Imprime un resumen PASA/FALLA por verificación.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.abspath(os.path.join(HERE, "..", "screenshots"))
WP = os.environ.get("WP_URL", "http://localhost:8889")
SIM = os.environ.get("SIM_URL", "http://127.0.0.1:8787")
os.makedirs(SHOTS, exist_ok=True)
results = []


def check(cond, name):
    results.append((bool(cond), name))
    print(("PASA " if cond else "FALLA") + "  " + name, flush=True)


def wp_cli(*args) -> str:
    out = subprocess.run(["docker", "compose", "run", "--rm", "-T", "cli", "wp", *args], cwd=HERE,
                         capture_output=True, text=True)
    return out.stdout.strip()


def sim(method, path):
    req = urllib.request.Request(SIM + path, method=method)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def wc_php(code: str) -> str:
    return wp_cli("eval", code)


def order_status(wc_id: int) -> str:
    return wc_php(f"echo wc_get_order({int(wc_id)})->get_status();")


def order_notes(wc_id: int) -> str:
    return wc_php(f"foreach (wc_get_order_notes(['order_id' => {int(wc_id)}]) as $n) echo $n->content, PHP_EOL;")


def backend_order_for(wc_id: int) -> dict:
    """La orden del backend que el pedido de WooCommerce tiene guardada (meta, vía API de WC_Order / HPOS)."""
    oid = wc_php(f"echo wc_get_order({int(wc_id)})->get_meta('_pey_codi_order_id');")
    return next(o for o in sim("GET", "/dev/orders") if o["id"] == oid)


def shot(page, name):
    page.screenshot(path=os.path.join(SHOTS, name), full_page=True)


def place_classic_order(page, email="cliente@example.test") -> int:
    page.goto(f"{WP}/product/taza-codi/")
    page.click("button[name='add-to-cart']")
    page.wait_for_load_state("networkidle")
    page.goto(f"{WP}/pago-clasico/")
    page.fill("#billing_first_name", "Saul")
    page.fill("#billing_last_name", "Prueba")
    page.fill("#billing_email", email)
    for sel, val in (("#billing_address_1", "Calle 1"), ("#billing_city", "CDMX"), ("#billing_postcode", "06000"),
                     ("#billing_phone", "5500000000")):
        if page.locator(sel).count() and page.locator(sel).is_visible():
            page.fill(sel, val)
    if page.locator("select#billing_state").count():
        vals = page.eval_on_selector_all("select#billing_state option", "els => els.map(e => e.value).filter(Boolean)")
        page.select_option("select#billing_state", "CX" if "CX" in vals else vals[0])
    page.wait_for_selector("#payment_method_pey_codi", state="attached", timeout=20000)
    page.wait_for_timeout(1500)  # WooCommerce refresca el formulario (update_order_review)
    page.check("#payment_method_pey_codi", force=True)
    shot(page, "01-checkout-clasico.png")
    page.click("#place_order")
    page.wait_for_url(re.compile(r".*order-pay.*"), timeout=30000)
    return int(re.search(r"order-pay/(\d+)", page.url).group(1))


def ajax_status(page, order_id, key, nonce):
    return page.evaluate("""async ([url, o, k, n]) => {
        const r = await fetch(url, {method: 'POST', body: new URLSearchParams({action: 'pey_codi_status', order: o, key: k, nonce: n})});
        return {code: r.status, body: await r.text()};
    }""", [f"{WP}/wp-admin/admin-ajax.php", str(order_id), key, nonce])


def main():
    admin_pass = open(os.path.join(HERE, ".wp-admin-pass")).read().strip()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # ---------- 1) Ajustes: el token no aparece en el HTML
        adm = browser.new_context(viewport={"width": 1280, "height": 900}, locale="es-MX").new_page()
        adm.goto(f"{WP}/wp-login.php")
        adm.fill("#user_login", "admin")
        adm.fill("#user_pass", admin_pass)
        adm.click("#wp-submit")
        adm.wait_for_load_state("networkidle")
        adm.goto(f"{WP}/wp-admin/admin.php?page=wc-settings&tab=checkout&section=pey_codi")
        adm.wait_for_selector("#woocommerce_pey_codi_store_token")
        adm.wait_for_timeout(1500)
        token = json.loads(wp_cli("option", "get", "woocommerce_pey_codi_settings", "--format=json"))["store_token"]
        check(token not in adm.content(), "el token de tienda NO aparece en el HTML de ajustes")
        shot(adm, "00-ajustes-pasarela.png")
        # guardar con el campo de token vacío conserva el token
        adm.fill("#woocommerce_pey_codi_description", "Escanea el código QR con la app de tu banco (CoDi).")
        adm.click("button[name='save']")
        adm.wait_for_load_state("networkidle")
        token2 = json.loads(wp_cli("option", "get", "woocommerce_pey_codi_settings", "--format=json"))["store_token"]
        check(token2 == token, "guardar ajustes con token vacío conserva el token")
        # URL http no local es rechazada
        adm.fill("#woocommerce_pey_codi_api_base", "http://evil.example.com")
        adm.dispatch_event("#woocommerce_pey_codi_api_base", "change")
        adm.click("button[name='save']")
        adm.wait_for_load_state("networkidle")
        api = json.loads(wp_cli("option", "get", "woocommerce_pey_codi_settings", "--format=json"))["api_base"]
        check(api == "http://host.docker.internal:8787", "URL http no local rechazada (se conserva la anterior)")
        shot(adm, "00b-ajustes-error-url.png")

        # ---------- 2) Checkout clásico -> QR -> pago simulado -> processing
        ctx = browser.new_context(viewport={"width": 1100, "height": 1000}, locale="es-MX")
        page = ctx.new_page()
        oid = place_classic_order(page)
        page.wait_for_selector("#pey-codi-qr")
        check(page.locator("#pey-codi-qr").is_visible(), f"pedido {oid}: QR visible en order-pay")
        shot(page, "02-order-pay-qr.png")
        cfg = page.evaluate("window.PeyCoDi")
        check(token not in page.content(), "el token no aparece en la página del cliente")
        bo = backend_order_for(oid)
        check(bo["amount_cents"] == 14950 and bo["status"] == "pending", "backend: orden por 149.50 MXN pendiente")

        # negativos de permisos
        r = ajax_status(page, oid, "wc_order_malo", cfg["nonce"])
        check(r["code"] == 403, "sondeo con order key incorrecta -> 403")
        r = ajax_status(page, oid, cfg["key"], "nonce-malo")
        check(r["code"] == 403, "sondeo con nonce incorrecto -> 403")
        r = ajax_status(page, oid - 1 if oid > 1 else oid + 1, cfg["key"], cfg["nonce"])
        check(r["code"] == 403, "sondeo de un pedido ajeno -> 403")

        # pago con monto distinto: no se acredita
        sim("POST", f"/dev/pay/{bo['id']}?amount=1.00")
        time.sleep(6)
        st = order_status(oid)
        check("pending" in st, f"pago por monto distinto NO completa el pedido (estado: {st})")

        # pago correcto
        sim("POST", f"/dev/pay/{bo['id']}")
        page.wait_for_url(re.compile(r".*order-received.*"), timeout=30000)
        page.wait_for_load_state("networkidle")
        shot(page, "03-pedido-recibido.png")
        st = order_status(oid)
        check(st in ("processing", "completed"), f"pedido {oid} pasó a {st} por el sondeo")
        notes = order_notes(oid)
        check(notes.count("confirmado por el backend") == 1, "una sola nota de pago (idempotencia)")
        # sondeos repetidos no vuelven a completar
        r = ajax_status(page, oid, cfg["key"], cfg["nonce"])
        notes2 = order_notes(oid)
        check('"paid"' in r["body"] and notes2 == notes, "sondeo posterior: sigue pagado, sin notas nuevas")

        # ---------- 3) QR vencido -> generar nuevo -> pago tardío del QR viejo
        page2 = browser.new_context(viewport={"width": 1100, "height": 1000}, locale="es-MX").new_page()
        oid2 = place_classic_order(page2, "otra@example.test")
        bo2 = backend_order_for(oid2)
        sim("POST", f"/dev/expire/{bo2['id']}")
        page2.wait_for_selector("#pey-codi-renew:not([hidden])", timeout=30000)
        shot(page2, "04-qr-vencido.png")
        check(True, "QR vencido muestra botón 'Generar un QR nuevo'")
        page2.click("#pey-codi-renew")
        page2.wait_for_load_state("networkidle")
        page2.wait_for_selector("#pey-codi-qr")
        bo2b = backend_order_for(oid2)
        check(bo2b["id"] != bo2["id"] and bo2b["status"] == "pending", "se generó una orden/QR nueva en el backend")
        shot(page2, "05-qr-nuevo.png")
        sim("POST", f"/dev/pay/{bo2b['id']}")
        page2.wait_for_url(re.compile(r".*order-received.*"), timeout=30000)
        check(True, "el QR nuevo se paga y el pedido se confirma")

        # ---------- 4) Checkout de bloques
        page3 = browser.new_context(viewport={"width": 1100, "height": 1200}, locale="es-MX").new_page()
        page3.goto(f"{WP}/product/taza-codi/")
        page3.click("button[name='add-to-cart']")
        page3.wait_for_load_state("networkidle")
        page3.goto(f"{WP}/checkout/")
        try:
            page3.wait_for_selector("text=Pagar con CoDi", timeout=20000)
            page3.fill("#email", "bloques@example.test")
            for sel, val in (("#billing-first_name", "Saul"), ("#billing-last_name", "Bloques"),
                             ("#billing-address_1", "Calle 2"), ("#billing-city", "CDMX"), ("#billing-postcode", "06000")):
                if page3.locator(sel).count():
                    page3.fill(sel, val)
            st_sel = "select#billing-state"
            if page3.locator(st_sel).count():
                vals = page3.eval_on_selector_all("select#billing-state option", "els => els.map(e => e.value).filter(Boolean)")
                page3.select_option(st_sel, "CX" if "CX" in vals else vals[0])
            page3.click("text=Pagar con CoDi")
            shot(page3, "06-checkout-bloques.png")
            page3.click(".wc-block-components-checkout-place-order-button")
            page3.wait_for_url(re.compile(r".*order-pay.*"), timeout=30000)
            page3.wait_for_selector("#pey-codi-qr")
            shot(page3, "07-bloques-order-pay-qr.png")
            check(True, "checkout de bloques: CoDi aparece y lleva al QR")
            oid3 = int(re.search(r"order-pay/(\d+)", page3.url).group(1))
            sim("POST", f"/dev/pay/{backend_order_for(oid3)['id']}?late=1")  # pago real, fuera de vigencia
            page3.wait_for_url(re.compile(r".*order-received.*"), timeout=30000)
            check("después de la vigencia" in order_notes(oid3) and order_status(oid3) == "processing",
                  "pago tardío confirmado (paid_late): pedido completado con nota para revisión")
        except Exception as exc:  # noqa: BLE001
            shot(page3, "06-checkout-bloques-error.png")
            check(False, f"checkout de bloques: {type(exc).__name__}: {str(exc)[:200]}")

        # ---------- 5) Vista del pedido en el admin (HPOS) con las notas
        adm.goto(f"{WP}/wp-admin/admin.php?page=wc-orders&action=edit&id={oid}")
        adm.wait_for_load_state("networkidle")
        shot(adm, "08-admin-pedido-notas.png")
        browser.close()
    fails = [n for ok, n in results if not ok]
    print(f"\n{len(results) - len(fails)}/{len(results)} verificaciones pasan")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
