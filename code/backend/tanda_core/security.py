"""Tokens de miembro (firmados, con expiración y rotación) y límite de intentos (dueño: agente B).

Token de miembro (opaco para el front):  v1.<exp>.<gen>.<sig>
  exp  = segundos Unix en que expira
  gen  = generación del token del miembro (Member.token_gen); rotar la incrementa e invalida los anteriores
  sig  = HMAC-SHA256(APP_SECRET, "member-token|v1|<tandaId>|<memberId>|<exp>|<gen>") en hex
Comparación en tiempo constante (hmac.compare_digest). El formato anterior (HMAC sin expiración) ya NO se acepta.

Límite de intentos: ventana fija por clave con contador atómico en el repo (DynamoDB ADD + ttl).
"""
from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from typing import Optional

TOKEN_VERSION = "v1"
_DIGITS = re.compile(r"[0-9]{1,12}")
TOKEN_TTL_SECONDS = 90 * 86400      # mínimo; el servicio lo escala a la duración de la tanda (G-7)
TOKEN_MAX_TTL_SECONDS = 420 * 86400  # tope: tanda mensual de 12 + margen
TOKEN_REFRESH_HINT_SECONDS = 15 * 86400

# Marcadores públicos (CDK, .env.example, docs): si APP_SECRET es uno de estos, cualquiera que lea el repo podría
# firmar tokens de miembro y de tienda. Se tratan como "no configurado" (fail-closed). Hallazgo G-1.
PLACEHOLDER_SECRETS = frozenset({"cambiar", "cambia-esto-por-32-bytes-aleatorios", "changeme", "change-me",
                                 "secret", "secreto", "app_secret", "whsec_...", "whsec_", "..."})
MIN_APP_SECRET_LEN = 12        # piso duro (primitivas). El cargador de producción exige más (wiring).


def app_secret_ok(app_secret) -> bool:
    return (isinstance(app_secret, str) and len(app_secret) >= MIN_APP_SECRET_LEN
            and app_secret.strip().lower() not in PLACEHOLDER_SECRETS)


def _sig(app_secret: str, tanda_id: str, member_id: str, exp: int, gen: int) -> str:
    msg = f"member-token|{TOKEN_VERSION}|{tanda_id}|{member_id}|{exp}|{gen}".encode()
    return hmac.new(app_secret.encode(), msg, hashlib.sha256).hexdigest()


def make_member_token(app_secret: str, tanda_id: str, member_id: str, *, now: int, gen: int = 0,
                      ttl: int = TOKEN_TTL_SECONDS) -> tuple[str, int]:
    if not app_secret_ok(app_secret):
        raise ValueError("APP_SECRET no configurado")
    exp = int(now) + int(ttl)
    return f"{TOKEN_VERSION}.{exp}.{gen}.{_sig(app_secret, tanda_id, member_id, exp, gen)}", exp


@dataclass
class TokenCheck:
    ok: bool
    reason: str = ""          # malformed | bad_signature | expired | revoked
    exp: Optional[int] = None


def check_member_token(app_secret: str, tanda_id: str, member_id: str, token: str, *, now: int,
                       current_gen: Optional[int]) -> TokenCheck:
    """Valida firma (tiempo constante), expiración y generación. `current_gen=None` = miembro inexistente."""
    if not app_secret_ok(app_secret) or not isinstance(token, str) or len(token) > 200:
        return TokenCheck(False, "malformed")
    parts = token.split(".")
    # [0-9] ASCII: str.isdigit() acepta "²" o "٣" y luego int() lanzaba ValueError (500 en vez de 401)
    if (len(parts) != 4 or parts[0] != TOKEN_VERSION or not _DIGITS.fullmatch(parts[1])
            or not _DIGITS.fullmatch(parts[2])):
        return TokenCheck(False, "malformed")
    exp, gen, sig = int(parts[1]), int(parts[2]), parts[3]
    expected = _sig(app_secret, tanda_id, member_id, exp, gen)
    if not hmac.compare_digest(sig.encode(), expected.encode()):
        return TokenCheck(False, "bad_signature")
    if current_gen is None or gen != current_gen:
        return TokenCheck(False, "revoked", exp)
    if exp <= now:
        return TokenCheck(False, "expired", exp)
    return TokenCheck(True, "", exp)


# ------------------------------------------------------------------ rate limit
@dataclass(frozen=True)
class Limit:
    max_hits: int
    window_seconds: int


# Generosos por IP: en México muchos celulares comparten IP (CGNAT del operador).
LIMITS = {
    "create_tanda_ip": Limit(20, 3600),
    "join_ip": Limit(60, 600),
    "join_tanda": Limit(40, 600),
    "auth_fail_ip": Limit(30, 600),
    "auth_fail_member": Limit(10, 600),
    "charge_member": Limit(6, 600),
    "push_member": Limit(3, 600),
    "rotate_member": Limit(5, 3600),
    "recover_member": Limit(20, 3600),
    "order_create_store": Limit(120, 600),
    "order_create_demo_store": Limit(30, 600),
    "order_create_demo_ip": Limit(10, 600),
}


class RateLimited(Exception):
    def __init__(self, bucket: str, retry_after: int):
        super().__init__(bucket)
        self.bucket = bucket
        self.retry_after = max(1, int(retry_after))


class RateLimiter:
    """Ventana fija. `hit` incrementa y lanza RateLimited si se excede; `check` solo consulta."""

    def __init__(self, repo, clock, limits: Optional[dict] = None):
        self.repo, self.clock, self.limits = repo, clock, dict(limits or LIMITS)

    def _window(self, bucket: str):
        lim = self.limits[bucket]
        now = int(self.clock())
        start = now - now % lim.window_seconds
        return lim, start, start + lim.window_seconds - now

    def _key(self, bucket: str, key: str) -> str:
        # la clave puede ser una IP: se guarda hasheada (no es PII en claro en la tabla)
        return f"{bucket}:{hashlib.sha256(str(key).encode()).hexdigest()[:24]}"

    def hit(self, bucket: str, key: str) -> int:
        lim, start, retry = self._window(bucket)
        n = self.repo.incr_counter(self._key(bucket, key), start, ttl=start + 2 * lim.window_seconds)
        if n > lim.max_hits:
            raise RateLimited(bucket, retry)
        return n

    def check(self, bucket: str, key: str) -> None:
        lim, start, retry = self._window(bucket)
        if self.repo.get_counter(self._key(bucket, key), start) >= lim.max_hits:
            raise RateLimited(bucket, retry)
