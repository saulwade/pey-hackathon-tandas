"""Validación de CLABE (18 dígitos, dígito verificador).

Algoritmo estándar: pesos 3,7,1 repetidos sobre los primeros 17 dígitos;
cada producto se reduce mod 10; el dígito de control es (10 - suma mod 10) mod 10.
Pey exige "dígito verificador válido" y "banco con CoDi" (esto último solo lo valida Pey).
"""
from __future__ import annotations

_WEIGHTS = (3, 7, 1)


def check_digit(first17: str) -> int:
    if len(first17) != 17 or not (first17.isascii() and first17.isdigit()):
        raise ValueError("se requieren 17 dígitos")
    total = sum((int(d) * _WEIGHTS[i % 3]) % 10 for i, d in enumerate(first17))
    return (10 - (total % 10)) % 10


def is_valid_clabe(clabe: str) -> bool:
    if not isinstance(clabe, str) or len(clabe) != 18 or not (clabe.isascii() and clabe.isdigit()):
        return False
    return check_digit(clabe[:17]) == int(clabe[17])
