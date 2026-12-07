#!/usr/bin/env python3
"""Cuenta palabras de los textos de entrega y falla (exit 1) si alguno excede su límite.

Uso:  python3 submission/count_words.py        (desde cualquier carpeta; solo stdlib)

Criterio de conteo (conservador, para no pasarse del límite del formulario):
  - SE CUENTAN: títulos markdown (#), viñetas, tablas y placeholders [ASÍ], porque
    probablemente se peguen tal cual en el formulario.
  - NO SE CUENTAN: comentarios HTML <!-- ... --> (notas internas para Saul que no se
    pegan) ni bloques de código cercados con ``` (comandos; en instrucciones-prueba.md
    se reportan aparte por si el formulario sí los cuenta).
  - Una "palabra" es un token separado por espacios que contiene al menos una letra o
    dígito (así "·", "→", "|" o "-" sueltos no cuentan).
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
LIMITS = {  # archivo -> límite de palabras (None = solo informativo)
    "descripcion.md": 500,
    "instrucciones-prueba.md": 1000,
    "componentes-previos.md": None,
    "integrantes.md": None,
}
WORD = re.compile(r"\w", re.UNICODE)


def split_text(text: str) -> tuple[str, str]:
    """Devuelve (prosa, código) sin comentarios HTML."""
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    prose, code, in_code = [], [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        (code if in_code else prose).append(line)
    return "\n".join(prose), "\n".join(code)


def count(text: str) -> int:
    return sum(1 for tok in text.split() if WORD.search(tok))


def main() -> int:
    failed = False
    print(f"{'archivo':28} {'palabras':>8} {'código':>7} {'límite':>7}  estado")
    for name, limit in LIMITS.items():
        path = HERE / name
        if not path.exists():
            print(f"{name:28} {'-':>8} {'-':>7} {str(limit or '-'):>7}  FALTA")
            failed = True
            continue
        prose, code = split_text(path.read_text(encoding="utf-8"))
        n, nc = count(prose), count(code)
        ok = limit is None or n <= limit
        warn = "" if limit is None or n + nc <= limit else " (con código excedería)"
        print(f"{name:28} {n:>8} {nc:>7} {str(limit or '-'):>7}  {'OK' if ok else 'EXCEDE'}{warn}")
        failed |= not ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
