"""Validación y normalización de entradas (dueño: agente B).

Todas las funciones reciben valores CRUDOS (tal como vienen del JSON) y devuelven el valor normalizado o lanzan
`ValidationError(code, mensaje)`. `service.py` las envuelve en `TandaError` con el mismo código (HTTP 400).
Mensajes en español de México; nunca incluyen el valor recibido (podría ser PII).
"""
from __future__ import annotations

import math
import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from .clabe import is_valid_clabe

MIN_CONTRIBUTION_CENTS = 1            # $0.01: las pruebas reales con Pey se hacen con un centavo
MAX_CONTRIBUTION_CENTS = 5_000_000    # $50,000.00 por cuota (el tope operativo real lo pone PEY_MAX_AMOUNT_MXN)
MIN_MEMBERS, MAX_MEMBERS = 2, 30
NAME_MIN, NAME_MAX = 2, 60
NOTE_MAX = 300
# Los nombres son PÚBLICOS (ledger, eventos, concepto del cobro): no deben poder cargar un celular ni una CLABE.
PERSON_NAME_MAX_DIGITS = 4
TANDA_NAME_MAX_DIGITS = 6
MAX_BODY_BYTES = 16 * 1024

# Letras (incluye acentos/ñ), dígitos, espacio y puntuación común en nombres de grupos y personas.
_TANDA_NAME_RE = re.compile(r"^[\w .,'´’\-#&()!¡?¿/:+]+$", re.UNICODE)
_PERSON_NAME_RE = re.compile(r"^[^\W_](?:[^\W_]|[ .'´’\-])*$", re.UNICODE)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ValidationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _clean_text(value: Any, code: str, label: str) -> str:
    if not isinstance(value, str):
        raise ValidationError(code, f"{label}: se esperaba texto")
    value = unicodedata.normalize("NFC", value)
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs") for ch in value):
        raise ValidationError(code, f"{label}: contiene caracteres no permitidos")
    return " ".join(value.split())  # colapsa espacios


def tanda_name(value: Any) -> str:
    v = _clean_text(value, "bad_name", "Nombre de la tanda")
    if not (NAME_MIN <= len(v) <= NAME_MAX):
        raise ValidationError("bad_name", f"El nombre debe tener entre {NAME_MIN} y {NAME_MAX} caracteres")
    if not _TANDA_NAME_RE.match(v) or "_" in v:
        raise ValidationError("bad_name", "El nombre solo puede tener letras, números, espacios y puntuación básica")
    if sum(ch.isdigit() for ch in v) > TANDA_NAME_MAX_DIGITS:
        raise ValidationError("bad_name", "El nombre es público: no pongas teléfonos ni cuentas")
    return v


def person_name(value: Any) -> str:
    v = _clean_text(value, "bad_name", "Nombre")
    if not (NAME_MIN <= len(v) <= NAME_MAX):
        raise ValidationError("bad_name", f"El nombre debe tener entre {NAME_MIN} y {NAME_MAX} caracteres")
    if not _PERSON_NAME_RE.match(v) or not any(ch.isalpha() for ch in v):
        raise ValidationError("bad_name", "El nombre solo puede tener letras, números, espacios, punto, guion y apóstrofo")
    if sum(ch.isdigit() for ch in v) > PERSON_NAME_MAX_DIGITS:
        raise ValidationError("bad_name", "El nombre es público: no pongas teléfonos ni cuentas")
    return v


def amount_cents(value: Any) -> int:
    """Pesos (número o texto) -> centavos. Rechaza bool, NaN/inf, más de 2 decimales y fuera de rango."""
    if isinstance(value, bool) or value is None:
        raise ValidationError("bad_amount", "Monto inválido")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValidationError("bad_amount", "Monto inválido")
    if not isinstance(value, (int, float, str)):
        raise ValidationError("bad_amount", "Monto inválido")
    try:
        d = Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValidationError("bad_amount", "Monto inválido") from exc
    if not d.is_finite():
        raise ValidationError("bad_amount", "Monto inválido")
    cents = d * 100
    if cents != cents.to_integral_value():
        raise ValidationError("bad_amount", "El monto admite máximo 2 decimales (centavos)")
    cents = int(cents)
    if not (MIN_CONTRIBUTION_CENTS <= cents <= MAX_CONTRIBUTION_CENTS):
        raise ValidationError("bad_amount", "La cuota debe estar entre $0.01 y $50,000.00")
    return cents


def strict_int(value: Any, code: str, label: str) -> int:
    """Entero estricto: acepta int, float entero (3.0) o texto de dígitos; rechaza bool."""
    if isinstance(value, bool) or value is None:
        raise ValidationError(code, f"{label}: se esperaba un número entero")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and re.fullmatch(r"\s*[0-9]{1,4}\s*", value):
        return int(value)
    raise ValidationError(code, f"{label}: se esperaba un número entero")


def max_members(value: Any) -> int:
    n = strict_int(value, "bad_max_members", "Integrantes")
    if not (MIN_MEMBERS <= n <= MAX_MEMBERS):
        raise ValidationError("bad_max_members", f"Entre {MIN_MEMBERS} y {MAX_MEMBERS} integrantes")
    return n


def choice(value: Any, options, code: str, label: str) -> str:
    if not isinstance(value, str) or value not in options:
        raise ValidationError(code, f"{label}: usa una de {', '.join(options)}")
    return value


def _ascii_digits(value: str) -> str:
    """Convierte dígitos Unicode (de ancho completo "５", arábigos "٥", etc.) a ASCII. Sin esto "５５…" y "55…"
    serían celulares distintos (se saltaba `phone_already_joined`) y Pey los rechaza ([0-9] ASCII)."""
    return "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() and not ch.isascii() else ch for ch in value)


def phone(value: Any) -> str:
    """Celular MX de 10 dígitos. Tolera espacios, guiones, paréntesis y prefijo +52 / 52."""
    if not isinstance(value, str):
        raise ValidationError("bad_phone", "Celular de 10 dígitos")
    digits = re.sub(r"[\s\-().]", "", _ascii_digits(value))
    if digits.startswith("+52"):
        digits = digits[3:]
    elif len(digits) == 12 and digits.startswith("52"):
        digits = digits[2:]
    if not re.fullmatch(r"[0-9]{10}", digits):
        raise ValidationError("bad_phone", "Celular de 10 dígitos")
    return digits


def clabe(value: Any) -> str:
    if not isinstance(value, str):
        raise ValidationError("bad_clabe", "CLABE inválida (18 dígitos con dígito verificador)")
    v = re.sub(r"[\s\-]", "", _ascii_digits(value))
    if not re.fullmatch(r"[0-9]{18}", v) or not is_valid_clabe(v):
        raise ValidationError("bad_clabe", "CLABE inválida (18 dígitos con dígito verificador)")
    return v


def slot(value: Any, max_slot: int) -> Optional[int]:
    if value is None or value == "":
        return None
    n = strict_int(value, "bad_slot", "Lugar")
    if not (1 <= n <= max_slot):
        raise ValidationError("bad_slot", f"El lugar debe estar entre 1 y {max_slot}")
    return n


def iso_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not _DATE_RE.match(value):
        raise ValidationError("bad_start_date", "Fecha con formato AAAA-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError("bad_start_date", "Fecha inexistente") from exc


def note(value: Any) -> str:
    if value is None:
        return ""
    v = _clean_text(value, "bad_note", "Nota")
    if len(v) > NOTE_MAX:
        raise ValidationError("bad_note", f"La nota admite máximo {NOTE_MAX} caracteres")
    return v


def round_number(value: Any) -> int:
    n = strict_int(value, "bad_round", "Ronda")
    if not (1 <= n <= MAX_MEMBERS):
        raise ValidationError("bad_round", "Ronda inválida")
    return n
