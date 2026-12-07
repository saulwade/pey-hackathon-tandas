"""Modelos de dominio de Tanda Clara.

Reglas de diseño:
  - Dinero SIEMPRE en centavos enteros (`*_cents`). Pey recibe/devuelve pesos (number): convertir en la frontera.
  - NUNCA guardamos la CLABE completa: Pey la guarda; nosotros solo `bank_account_id` (ULID) y `clabe_last4`.
  - El ledger público nunca expone teléfono ni CLABE.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

# Estados
TANDA_OPEN, TANDA_ACTIVE, TANDA_COMPLETED, TANDA_CANCELLED = "open", "active", "completed", "cancelled"
ROUND_PENDING, ROUND_COLLECTING, ROUND_FUNDED, ROUND_CLOSED, ROUND_DISPUTED = (
    "pending", "collecting", "funded", "closed", "disputed")
CONTRIB_PENDING, CONTRIB_PAID, CONTRIB_MISMATCH = "pending", "paid", "mismatch"
BANK_PENDING, BANK_PROCESSING, BANK_ACTIVE, BANK_ERROR = "PENDING", "PROCESSING", "ACTIVE", "ERROR"

FREQUENCIES = ("weekly", "biweekly", "monthly")
MODES = ("direct", "collector")  # collector: solo tests (TandaService(allow_collector=True)); prohibido para usuarios


def to_cents(pesos: Any) -> int:
    """Convierte pesos (int/float/str) a centavos sin errores de punto flotante."""
    return int((Decimal(str(pesos)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def to_pesos(cents: int) -> float:
    return float(Decimal(cents) / 100)


@dataclass
class Tanda:
    id: str
    name: str
    contribution_cents: int
    frequency: str
    max_members: int
    mode: str  # direct = cada cuota va a la CLABE de quien le toca (único permitido) | collector = solo tests
    status: str
    code3: int  # prefijo numérico (3 dígitos) para numRef
    created_at: int
    start_date: Optional[str] = None
    recipient_pays_self: bool = False
    grace_days: int = 2
    current_round: int = 0
    organizer_member_id: str = ""


@dataclass
class Member:
    id: str
    tanda_id: str
    name: str
    slot: int
    phone: str
    clabe_last4: str
    bank_account_id: Optional[str]
    bank_status: str
    consent_at: int
    joined_at: int
    token_gen: int = 0  # generación del token de miembro; rotar la incrementa (invalida tokens previos)


@dataclass
class Round:
    tanda_id: str
    number: int
    recipient_member_id: str
    due_date: str  # YYYY-MM-DD
    status: str = ROUND_PENDING
    opened_at: Optional[int] = None
    funded_at: Optional[int] = None
    closed_at: Optional[int] = None
    dispute_note: Optional[str] = None


@dataclass
class Contribution:
    tanda_id: str
    round: int
    member_id: str
    expected_cents: int
    status: str = CONTRIB_PENDING
    qr_id: Optional[str] = None
    qr_created_at: Optional[int] = None
    transaction_id: Optional[str] = None
    paid_at: Optional[int] = None
    paid_cents: Optional[int] = None
    tracking_key: Optional[str] = None
    paid_on_time: Optional[bool] = None
    last_reminder_at: Optional[int] = None
    charge_unknown_at: Optional[int] = None  # Pey no respondió al crear el QR (resultado desconocido)
    past_qr_ids: list = field(default_factory=list)  # QRs anteriores de esta cuota (aún pagables); máx. 10
    push_sent_at: Optional[int] = None  # última notificación CoDi "Pagar desde este cel" enviada
    push_unknown_at: Optional[int] = None  # Pey no respondió al enviar la push (pudo haber llegado)


@dataclass
class Event:
    tanda_id: str
    ts: int
    type: str
    data: dict = field(default_factory=dict)


def item_of(obj: Any) -> dict:
    return asdict(obj)
