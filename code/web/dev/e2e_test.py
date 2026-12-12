#!/usr/bin/env python3
"""Prueba de punta a punta del front de Tanda Clara con Playwright contra el API simulado (backend real en memoria).

Recorre: crear → unirse 3 → iniciar → pagar (QR) → "¿Quién falta?" por WhatsApp → pagar desde este cel (push CoDi)
→ se pone verde sola → recibí → siguiente ronda,
en móvil (390x844) y escritorio (1280x860). Guarda capturas en docs/screenshots/.

    pip install playwright && python -m playwright install chromium
    python3 code/web/dev/e2e_test.py              # levanta el mock solo en un puerto libre
    python3 code/web/dev/e2e_test.py --headed     # para verlo
Opcional: si opencv-python-headless está instalado, decodifica el QR dibujado y verifica que sea el qrString.
"""
from __future__ import annotations

import argparse
import json
import re
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
SHOTS = ROOT / "docs" / "screenshots"  # se puede cambiar con --shots DIR


def clabe(prefix17: str) -> str:
    w = (3, 7, 1)
    total = sum((int(d) * w[i % 3]) % 10 for i, d in enumerate(prefix17))
    return prefix17 + str((10 - total % 10) % 10)


PEOPLE = [  # datos ficticios de prueba
    {"name": "Saul Wade", "phone": "5512345601", "clabe": "012180015826225713"},
    {"name": "Ana Gómez", "phone": "5512345602", "clabe": clabe("07218000123456789")},
    {"name": "Beto Ramírez", "phone": "5512345603", "clabe": clabe("13818000987654321")},
]


MOBILE = (390, 844)  # --mobile 375x812 para probar celulares chicos


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_up(url: str, timeout=10):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            urllib.request.urlopen(url + "health", timeout=1)
            return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("el mock no arrancó")


def wait_js(page, expr: str, timeout=5000):
    """Como page.wait_for_function, pero con page.evaluate en un ciclo: el CSP de index.html (sin 'unsafe-eval')
    bloquea el sondeo por string de wait_for_function."""
    t0 = time.time()
    while True:
        if page.evaluate(expr):
            return
        if (time.time() - t0) * 1000 > timeout:
            raise TimeoutError(f"no se cumplió: {expr}")
        page.wait_for_timeout(150)


def try_decode_qr(png_path: Path):
    try:
        import cv2  # noqa: PLC0415
    except ImportError:
        return None
    img = cv2.imread(str(png_path))
    txt, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    return txt


class Run:
    def __init__(self, browser, base: str, kind: str):
        self.browser, self.base, self.kind = browser, base, kind
        self.errors: list[str] = []
        if kind == "mobile":
            self.ctx_args = dict(viewport={"width": MOBILE[0], "height": MOBILE[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="es-MX")
        else:
            self.ctx_args = dict(viewport={"width": 1280, "height": 860}, device_scale_factor=1, locale="es-MX")

    def page(self):
        ctx = self.browser.new_context(**self.ctx_args)
        ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=self.base.rstrip("/"))
        p = ctx.new_page()
        p.on("console", lambda m: m.type in ("error", "warning") and self.errors.append(f"{self.kind}: {m.text}"))
        p.on("pageerror", lambda e: self.errors.append(f"{self.kind}: pageerror {e}"))
        return p

    def shot(self, page, name: str, full=True):
        path = SHOTS / f"{self.kind}-{name}.png"
        page.wait_for_timeout(450)  # deja terminar transiciones
        if full and self.kind == "mobile":
            # La barra de acciones es fija abajo; en captura de página completa la dejamos al final del flujo.
            page.evaluate("document.querySelectorAll('.actionbar').forEach(a => a.style.position = 'static')")
        page.screenshot(path=str(path), full_page=full)
        if full and self.kind == "mobile":
            page.evaluate("document.querySelectorAll('.actionbar').forEach(a => a.style.position = '')")
        print("  captura", path)
        return path

    def join(self, page, person, *, shoot_errors=False):
        page.wait_for_selector("#j-name")
        if shoot_errors:
            page.fill("#j-name", person["name"])
            page.fill("#j-phone", "55123")
            page.fill("#j-clabe", "012180015826225710")  # dígito verificador incorrecto
            page.click("button[type=submit]")
            expect(page.locator("#j-clabe-err")).to_contain_text("no es válida")
            expect(page.locator("#j-consent-err")).to_contain_text("casilla")
            self.shot(page, "03-unirse-errores")
        page.fill("#j-name", person["name"])
        page.fill("#j-phone", person["phone"])
        page.fill("#j-clabe", person["clabe"])
        expect(page.locator(".ok")).to_contain_text("CLABE válida")
        page.check("#j-consent")
        if shoot_errors:
            self.shot(page, "04-unirse-listo")
        page.click("button[type=submit]")
        page.wait_for_selector(".tcard h1")

    def dev(self, path: str, body: dict):
        req = urllib.request.Request(self.base.rstrip("/") + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read())

    @staticmethod
    def capture_wa(page):
        # Sin hoja de compartir nativa: el front abre https://wa.me/?text=...; capturamos la URL en vez de abrirla.
        page.evaluate("""() => { Object.defineProperty(navigator, 'share', { value: undefined, configurable: true });
            window.__opened = []; window.open = (u) => { window.__opened.push(String(u)); return {}; }; }""")

    @staticmethod
    def last_wa_text(page) -> str:
        wait_js(page, "window.__opened && window.__opened.length > 0", timeout=5000)
        url = page.evaluate("window.__opened.pop()")
        assert url.startswith("https://wa.me/?text="), url
        return urllib.parse.unquote(url.split("text=", 1)[1])

    def pay_push(self, page, tid, n, person, others_paid):
        """Paga con "Pagar desde este cel": el autopago del QR se apaga para que SOLO la push (webhook pn) acredite."""
        self.dev("/dev/autopay", {"charge": False, "push": True})
        try:
            page.goto(f"{self.base}#/t/{tid}")
            page.wait_for_selector(".tcard h1")
            self.capture_wa(page)
            # "¿Quién falta?" en el libro: nombres abreviados de quien no ha pagado + link; nunca teléfonos
            page.locator('[data-fk="who-missing"]').click()
            txt = self.last_wa_text(page)
            assert "Beto R." in txt and f"#/t/{tid}" in txt, txt
            for name in others_paid:
                assert name not in txt, txt
            for p in PEOPLE:
                assert p["phone"] not in txt and p["clabe"][-4:] not in txt
            page.get_by_role("link", name=re.compile("Pagar mi cuota")).click()
            page.wait_for_selector(".qrbox > svg, .qrbox > img")
            btn = page.locator('[data-fk="push"]')
            if self.kind == "mobile":
                expect(btn).to_be_visible()  # en el cel es la opción principal, arriba del QR
                box_btn, box_qr = btn.bounding_box(), page.locator(".qrbox").bounding_box()
                assert box_btn["y"] < box_qr["y"], "el botón debe ir antes del QR en móvil"
            else:
                expect(btn).to_be_hidden()  # en escritorio el QR es lo principal; la push va en "¿Prefieres…?"
                page.locator(".push__alt > summary").click()
                expect(btn).to_be_visible()
            # Recordatorio por WhatsApp desde la vista de pago
            page.wait_for_timeout(600)
            page.locator('[data-fk="remind"]').click()
            txt = self.last_wa_text(page)
            assert "Beto R." in txt and person["phone"] not in txt, txt
            btn.click()
            msg = page.locator(".push__msg")
            expect(msg).to_contain_text("Abre la app de tu banco")
            expect(msg).to_contain_text("••" + person["phone"][-4:])
            pushes = self.dev("/dev/pushes", {})["pushes"]
            assert pushes and pushes[-1]["last4"] == person["phone"][-4:]
            # Tras la solicitud al cel, el QR se esconde detrás de "¿No te llegó? Paga con el QR" (evita pagar doble)
            expect(page.locator("#qr-section")).to_be_hidden()
            toggle = page.locator(".qrsec__toggle")
            expect(toggle).to_contain_text("¿No te llegó?")
            if self.kind == "mobile":
                self.shot(page, "06b-pagar-desde-este-cel", full=False)
            expect(page.locator(".waiting--paid")).to_contain_text("Pagada", timeout=20000)
            expect(page.locator("#qr-section")).to_be_visible()  # la palomita se ve aunque el QR estuviera escondido
            self.leave_paid(page, tid)
        finally:
            self.dev("/dev/autopay", {"charge": True, "push": True})

    def pay(self, page, tid, n, *, shoot=True, qr_check=False):
        page.goto(f"{self.base}#/t/{tid}")
        btn = page.get_by_role("link", name=re.compile("Pagar mi cuota"))
        expect(btn).to_be_visible()
        btn.click()
        page.wait_for_selector(".qrbox > svg, .qrbox > img")
        expect(page.locator(".waiting")).to_contain_text("Esperando")
        expect(page.locator(".pay__to")).to_contain_text("para #1")
        assert "null" not in page.locator(".pay").inner_text(), "texto 'null' suelto en la vista de pago"
        self.no_overflow(page, "pagar")
        save = page.locator('[data-fk="save-qr"]')
        expect(save).to_be_visible()
        if self.kind == "mobile":
            assert save.bounding_box()["y"] < page.locator(".qrbox").bounding_box()["y"], "guardar imagen va antes del QR en móvil"
            expect(page.locator(".savebox__steps")).to_contain_text("galería")
        # Sin hoja de compartir nativa (headless): cae a la descarga del PNG
        page.evaluate("Object.defineProperty(navigator, 'share', { value: undefined, configurable: true })")
        with page.expect_download() as dl:
            save.click()
        png = SHOTS / f".{self.kind}-qr-guardado.png"
        dl.value.save_as(str(png))
        assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", "la descarga debe ser un PNG"
        txt = try_decode_qr(png)
        png.unlink(missing_ok=True)
        if txt is not None:
            assert txt == page.locator(".qrtext").text_content(), "el PNG guardado debe ser el mismo QR"
            print("  PNG guardado decodificado OK")
        if shoot:
            self.shot(page, f"0{6 if n == 1 else 8}-pagar-qr")
        if qr_check:
            qp = SHOTS / ".qr-check.png"
            page.locator(".qrbox").screenshot(path=str(qp))
            txt = try_decode_qr(qp)
            qp.unlink(missing_ok=True)
            if txt is not None:
                expected = page.locator(".qrtext").text_content()
                assert txt == expected, f"QR decodificado {txt!r} != qrString {expected!r}"
                print("  QR decodificado OK:", txt)
        expect(page.locator(".waiting--paid")).to_contain_text("Pagada", timeout=20000)
        expect(page.locator(".qrbox > svg, .qrbox > img")).to_have_count(0)  # el QR se oculta tras pagar
        if shoot:
            self.shot(page, "07-pagado-celebracion", full=False)
        # "Avisar al grupo que ya pagué": nombre de la tanda, ronda y nombre abreviado; nunca teléfono ni CLABE
        self.capture_wa(page)
        page.locator('[data-fk="paid-wa"]').click()
        txt = self.last_wa_text(page)
        assert "Tanda de la oficina" in txt and f"ronda {n}" in txt and "Ana G." in txt, txt
        for p in PEOPLE:
            assert p["phone"] not in txt and p["clabe"] not in txt and p["clabe"][-4:] not in txt, txt
        self.no_overflow(page, "pagado")
        trk = page.locator(".waiting .trk").text_content()
        page.locator('[data-fk="paid-trk"]').click()
        page.wait_for_timeout(400)
        assert page.evaluate("navigator.clipboard.readText()") == trk, "debe copiar la clave de rastreo"
        self.leave_paid(page, tid)

    @staticmethod
    def no_overflow(page, where):
        w = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        assert w[0] <= w[1], f"desborde horizontal en {where}: {w}"

    def leave_paid(self, page, tid):
        page.wait_for_timeout(7500)  # antes se iba solo a los 6.5 s: ya no
        assert re.search(r"/pagar/\d+$", page.url), "la vista de pagado no debe redirigir sola"
        page.locator('[data-fk="paid-ledger"]').click()
        page.wait_for_url(re.compile(rf"#/t/{tid}$"), timeout=10000)


def flow(run: Run):
    print(f"== {run.kind}")
    org = run.page()
    org.goto(run.base)
    expect(org.get_by_role("heading", level=1)).to_contain_text("sin que nadie guarde")
    run.shot(org, "01-inicio")

    org.get_by_role("link", name="Crear una tanda").click()
    org.fill("#c-name", "Tanda de la oficina")
    org.fill("#c-amount", "500")
    if run.kind == "desktop":
        org.check("input[name=c-freq][value=biweekly]")
    org.fill("#c-members", "3")
    org.locator("#c-members").dispatch_event("input")
    expect(org.locator(".preview")).to_contain_text("$1,000.00")
    run.shot(org, "02-crear")
    org.get_by_role("button", name="Crear tanda").click()

    org.wait_for_url(re.compile(r"#/t/[\w-]+/unirme\?org=1"))
    tid = re.search(r"#/t/([\w-]+)/", org.url).group(1)
    run.join(org, PEOPLE[0], shoot_errors=True)
    expect(org.locator(".slot").first).to_contain_text("(tú)")
    org.wait_for_timeout(4500)  # que se vaya el aviso
    run.shot(org, "05-libro-abierto-organizador")

    friends = []
    for i, person in enumerate(PEOPLE[1:], start=1):
        p = run.page()
        p.goto(f"{run.base}#/t/{tid}")
        p.get_by_role("link", name="Unirme a esta tanda").click()
        if i == 1:
            p.wait_for_selector("#j-name")
            run.shot(p, "05b-invitacion-unirse")
        run.join(p, person)
        friends.append(p)

    # Organizador: el polling detecta que ya está llena → iniciar
    start = org.get_by_role("button", name="Iniciar tanda")
    expect(start).not_to_have_attribute("aria-disabled", "true", timeout=15000)
    start.click()
    expect(org.locator("dialog")).to_be_visible()
    run.shot(org, "05c-iniciar-dialogo", full=False)
    org.locator("dialog button[type=submit]").click()
    expect(org.locator("dialog")).to_contain_text("Avisa al grupo que ya pueden pagar", timeout=10000)
    run.shot(org, "05d-avisar-grupo-ronda1", full=False)
    run.capture_wa(org)
    org.locator("dialog button[type=submit]").click()
    txt = run.last_wa_text(org)
    assert "ronda 1" in txt and "Ana G." in txt and "Beto R." in txt, txt
    for p in PEOPLE:
        assert p["phone"] not in txt and p["clabe"][-4:] not in txt, txt
    expect(org.locator(".who__name")).to_contain_text("Saul W.")
    org.wait_for_timeout(4500)  # que se vayan el aviso y el confeti
    run.shot(org, "06a-libro-ronda1")
    if run.kind == "mobile":
        run.shot(org, "06a-libro-ronda1-pantalla", full=False)

    # Ana paga (QR) → se pone verde sola
    run.pay(friends[0], tid, 1, qr_check=True)
    row = friends[0].locator('.item[data-slot="2"]').first
    expect(row).to_have_class(re.compile("item--paid"))
    expect(row).to_contain_text("Rastreo")
    run.shot(friends[0], "07b-libro-fila-verde")

    # Beto paga "desde este cel" (push CoDi → webhook codi.pn.payment_received) → ronda fondeada
    run.pay_push(friends[1], tid, 1, PEOPLE[2], others_paid=["Ana G."])

    recv = org.get_by_role("button", name=re.compile("Recibí"))
    expect(recv).to_be_visible(timeout=15000)
    expect(org.locator(".chip--funded").first).to_be_visible()
    run.shot(org, "08-ronda-fondeada-recibi")
    recv.click()
    expect(org.locator("dialog")).to_contain_text("¿Recibiste")
    run.shot(org, "09-confirmar-recibi", full=False)
    org.locator("dialog button[type=submit]").click()
    expect(org.locator(".who__label")).to_contain_text("Ronda 2", timeout=10000)
    expect(org.locator(".who__name")).to_contain_text("Ana G.")
    expect(org.get_by_role("link", name=re.compile("Pagar mi cuota"))).to_be_visible()
    org.wait_for_timeout(4500)
    run.shot(org, "10-ronda2-siguiente")

    # Rotación de token: forzamos refreshAfter al pasado → al abrir el libro el front pide un token nuevo y lo guarda
    get_tok = "JSON.parse(localStorage.getItem('tandaClara:v1')).members[%r].token" % tid
    old_tok = org.evaluate(get_tok)
    assert old_tok.startswith("v1."), "se esperaba token opaco v1.* del backend real"
    org.evaluate("""(tid) => { const s = JSON.parse(localStorage.getItem('tandaClara:v1'));
        s.members[tid].tokenRefreshAfter = 1; localStorage.setItem('tandaClara:v1', JSON.stringify(s)); }""", tid)
    org.reload()
    wait_js(org, f"{get_tok} !== {old_tok!r}", timeout=10000)
    expect(org.get_by_role("link", name=re.compile("Pagar mi cuota"))).to_be_visible()  # el token nuevo sí autentica
    print("  rotación de token OK")

    # Recuperar acceso (G-7): el organizador reenvía el acceso de #3; en un celular nuevo funciona y el viejo ya no
    org.evaluate("Object.defineProperty(navigator, 'share', { value: undefined, configurable: true })")
    org.locator('[data-fk="recover-3"]').click()
    expect(org.locator("dialog")).to_contain_text("Reenviar acceso")
    org.locator("dialog button[type=submit]").click()
    wait_js(org, "navigator.clipboard.readText().then(t => t.includes('/acceso?'))", timeout=10000)
    link = org.evaluate("navigator.clipboard.readText()")
    assert "#/t/" in link and "&k=v1." in link
    nuevo = run.page()
    nuevo.goto(link)
    nuevo.wait_for_url(re.compile(rf"#/t/{tid}$"), timeout=10000)  # el token sale de la URL
    expect(nuevo.get_by_role("link", name=re.compile("Pagar mi cuota"))).to_be_visible(timeout=10000)
    friends[1].reload()
    friends[1].get_by_role("link", name=re.compile("Pagar mi cuota")).click()
    expect(friends[1].locator(".notice")).to_contain_text("reenvíe tu acceso", timeout=10000)
    friends[1].goto(f"{run.base}#/t/{tid}")
    if run.kind == "mobile":
        run.shot(org, "10b-reenviar-acceso", full=True)
    print("  recuperación de acceso OK")

    # Vista pública de alguien que no es integrante + error legible
    viewer = run.page()
    viewer.goto(f"{run.base}#/t/{tid}")
    viewer.wait_for_selector(".tcard h1")
    expect(viewer.locator(".actionbar__note")).to_contain_text("libro público")
    expect(viewer.locator(".actionbar__hint")).to_contain_text("Reenviar acceso")
    body = viewer.locator("body").inner_text()
    for p in PEOPLE:  # nunca teléfonos ni CLABEs en la vista pública
        assert p["phone"] not in body and p["clabe"] not in body and p["clabe"][-4:] not in body, "dato sensible visible"
    viewer.wait_for_timeout(800)
    run.shot(viewer, "11-libro-publico-visitante")
    viewer.goto(f"{run.base}#/t/noexiste123")
    expect(viewer.get_by_role("heading", level=1)).to_contain_text("No encontramos")
    run.shot(viewer, "12-error-tanda-no-existe")

    # Recibí de otro miembro → error mapeado (not_recipient no aplica: el botón no aparece); pagar fuera de turno:
    nuevo.goto(f"{run.base}#/t/{tid}/pagar/1")  # #3 ahora vive en el celular nuevo (el viejo quedó revocado)
    expect(nuevo.locator(".notice")).to_contain_text("no está recibiendo pagos", timeout=10000)

    # "Guarda tu link personal": mismo formato que lee AccessView; abre la tanda en otro navegador
    org.goto(f"{run.base}#/t/{tid}")
    org.wait_for_selector(".tcard h1")
    org.evaluate("Object.defineProperty(navigator, 'share', { value: undefined, configurable: true })")
    me_card = org.locator(".card.me")
    expect(me_card).to_contain_text("No lo reenvíes")
    run.no_overflow(org, "libro")
    org.locator('[data-fk="my-link"]').click()
    wait_js(org, "navigator.clipboard.readText().then(t => t.includes('/acceso?') && t.includes('k=v1.'))", timeout=5000)
    my_link = org.evaluate("navigator.clipboard.readText()")
    if run.kind == "mobile":
        me_card.scroll_into_view_if_needed()
        run.shot(org, "13-mi-link-personal", full=False)
        me_card.screenshot(path=str(SHOTS / f"{run.kind}-13b-mecard.png"))
    otro = run.page()
    otro.goto(my_link)
    otro.wait_for_url(re.compile(rf"#/t/{tid}$"), timeout=10000)
    expect(otro.locator(".card.me")).to_contain_text("Lugar #1")
    otro.context.close()
    print("  link personal OK")

    # QR vencido: el charge se responde con expiresAt a 3 s (sin autopago) → overlay "QR vencido" + "Generar un QR nuevo"
    run.dev("/dev/autopay", {"charge": False, "push": False})
    try:
        def short_exp(route):
            resp = route.fetch()
            d = resp.json()
            d["expiresAt"] = int(time.time()) + 3
            d.pop("expiresInSeconds", None)
            route.fulfill(response=resp, json=d)
        org.route(re.compile(r".*/rounds/\d+/charge$"), short_exp)
        org.goto(f"{run.base}#/t/{tid}/pagar/2")
        org.wait_for_selector(".qrbox > svg, .qrbox > img")
        expect(org.locator(".qrbox--expired .expired__tag")).to_contain_text("QR vencido", timeout=10000)
        expect(org.locator('[data-fk="save-qr"]')).to_be_disabled()
        run.no_overflow(org, "qr vencido")
        if run.kind == "mobile":
            org.locator(".qrbox").scroll_into_view_if_needed()
            run.shot(org, "14-qr-vencido", full=False)
        org.unroute(re.compile(r".*/rounds/\d+/charge$"))
        org.locator('[data-fk="new-qr"]').click()
        expect(org.locator(".qrbox--expired")).to_have_count(0, timeout=10000)
        expect(org.locator(".waiting")).to_contain_text("Esperando")
        print("  QR vencido OK")
    finally:
        run.dev("/dev/autopay", {"charge": True, "push": True})

    # Tolerancia: un día después del vencimiento la fila dice "Venció el … · aún a tiempo hasta …"
    led = json.loads(urllib.request.urlopen(f"{run.base}tandas/{tid}", timeout=5).read())
    r2 = next(r for r in led["rounds"] if r["round"] == 2)
    y, m, d = (int(x) for x in r2["dueDate"][:10].split("-"))
    import datetime as _dt
    late = _dt.datetime(y, m, d, 12) + _dt.timedelta(days=1)
    tol = run.page()
    tol.clock.set_fixed_time(late)
    tol.goto(f"{run.base}#/t/{tid}")
    tol.wait_for_selector(".roundcard")
    row = tol.locator('.roundcard .item[data-slot="3"]')
    expect(row).to_contain_text("Venció el")
    expect(row).to_contain_text("aún a tiempo hasta")
    expect(tol.locator(".who__sub")).to_contain_text("aún a tiempo hasta")
    tol.context.close()
    print("  copy de tolerancia OK")

    # Skeleton de carga: la petición del libro se deja colgada a propósito
    sk = run.page()
    sk.route(re.compile(r".*/tandas/[\w-]+$"), lambda route: None)
    sk.goto(f"{run.base}#/t/{tid}", wait_until="domcontentloaded")
    sk.wait_for_selector(".sk")
    run.shot(sk, "00-cargando-skeleton", full=False)

    for p in [org, viewer, sk, nuevo, *friends]:
        p.context.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--only", choices=("mobile", "desktop"))
    ap.add_argument("--shots", help="carpeta para las capturas (default docs/screenshots)")
    ap.add_argument("--mobile", default="390x844", help="viewport móvil ANCHOxALTO (p.ej. 375x812)")
    args = ap.parse_args()
    global SHOTS, MOBILE
    if args.shots:
        SHOTS = Path(args.shots).resolve()
    MOBILE = tuple(int(x) for x in args.mobile.lower().split("x"))
    SHOTS.mkdir(parents=True, exist_ok=True)
    port = free_port()
    srv = subprocess.Popen([sys.executable, str(HERE / "mock_server.py"), "--port", str(port), "--autopay", "3"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}/"
    errors = []
    try:
        wait_up(base)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=not args.headed)
            for kind in ("mobile", "desktop"):
                if args.only and kind != args.only:
                    continue
                run = Run(browser, base, kind)
                flow(run)
                errors += run.errors
            browser.close()
    finally:
        srv.terminate()
    # Errores 4xx esperados (p.ej. tanda inexistente) se ven como "Failed to load resource": se ignoran.
    real = [e for e in errors if "Failed to load resource" not in e]
    if real:
        print("Errores de consola:\n  " + "\n  ".join(real))
        sys.exit(1)
    print("OK: flujo completo en móvil y escritorio")


if __name__ == "__main__":
    main()
