#!/usr/bin/env python3
"""Genera submission/deck/index.html autocontenido (imágenes en base64, sin CDNs).

Uso:  python3 submission/deck/build_html.py   (solo stdlib)
Fuente: src.html con marcadores {{IMG:nombre}} -> assets/nombre.jpg
Las capturas de assets/ salen de docs/screenshots/mobile-*.png (recortadas a 480 px de ancho).
"""
import base64
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent


def main() -> None:
    src = (HERE / "src.html").read_text(encoding="utf-8")

    def inline(m: re.Match) -> str:
        data = (HERE / "assets" / f"{m.group(1)}.jpg").read_bytes()
        return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")

    out = re.sub(r"\{\{IMG:([\w.-]+)\}\}", inline, src)
    assert "{{" not in out and "http://" not in out
    (HERE / "index.html").write_text(out, encoding="utf-8")
    print(f"index.html: {len(out) // 1024} KB")


if __name__ == "__main__":
    main()
