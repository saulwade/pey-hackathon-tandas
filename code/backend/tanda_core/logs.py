"""Logs estructurados JSON (una línea por evento, CloudWatch) SIN PII ni secretos (dueño: agente B).

Uso: `from tanda_core.logs import log; log("charge_created", tanda="abc", round=2)`.
Reglas de enmascarado (se aplican siempre, también a valores anidados):
  - Claves sensibles (phone, clabe, token, secret, api_key, authorization, signature, password) -> "***<últimos 2>"
    o "***" si no es texto.
  - En cualquier texto: `whsec_...`, `Bearer ...`, secuencias de 10+ dígitos (teléfonos, CLABEs) y hex largos
    (tokens/HMAC) se reemplazan por "***<últimos 4/2>".
Nunca loguear cuerpos completos de peticiones ni respuestas de Pey.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Any

_SENSITIVE_KEY = re.compile(r"phone|tel[eé]fono|celular|clabe|token|secret|api_?key|authorization|signature|password|whsec", re.I)
_PATTERNS = [
    (re.compile(r"whsec_[A-Za-z0-9+/=]+"), lambda m: "whsec_***"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-+/=]+"), lambda m: "Bearer ***"),
    (re.compile(r"v1\.\d+\.\d+\.[0-9a-f]{16,}"), lambda m: "v1.***"),           # tokens de miembro
    (re.compile(r"\b[0-9a-f]{32,}\b", re.I), lambda m: "***" + m.group(0)[-2:]),  # HMAC / hashes
    (re.compile(r"\+?\d[\d\s\-]{8,}\d"), lambda m: _mask_digits(m.group(0))),    # teléfonos / CLABEs
]

_LEVELS = {"debug": 10, "info": 20, "warning": 30, "error": 40}
_MIN_LEVEL = _LEVELS.get(os.environ.get("LOG_LEVEL", "info").lower(), 20)


def _mask_digits(s: str) -> str:
    digits = re.sub(r"\D", "", s)
    return s if len(digits) < 10 else "***" + digits[-4:]


def mask_text(s: str) -> str:
    for rx, fn in _PATTERNS:
        s = rx.sub(fn, s)
    return s


def redact(value: Any, key: str = "") -> Any:
    if key and _SENSITIVE_KEY.search(key):
        if isinstance(value, str) and len(value) >= 6:
            return "***" + value[-2:]
        return "***" if value not in (None, "") else value
    if isinstance(value, dict):
        return {str(k): redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return mask_text(str(value))


def log(event: str, level: str = "info", **fields: Any) -> dict:
    """Escribe una línea JSON y la devuelve (útil en tests)."""
    rec = {"ts": round(time.time(), 3), "level": level, "event": event, **redact(fields)}
    if _LEVELS.get(level, 20) >= _MIN_LEVEL:
        # stdout -> CloudWatch en Lambda (se resuelve sys.stdout en cada llamada para que pytest lo capture)
        sys.stdout.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    return rec
