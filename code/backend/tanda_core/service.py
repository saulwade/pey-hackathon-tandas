"""Lógica de negocio de Tanda Clara (independiente de AWS).

Principios (ver docs/05 y docs/10):
  1. Nunca custodiamos dinero. Modo `direct`: cada cuota se cobra con CoDi (vía Pey) a la CLABE registrada de
     quien le toca recibir esa ronda (bankAccountId). Es el ÚNICO modo para usuarios: las reglas del hackatón (§7)
     prohíben concentrar pagos de terceros. El modo `collector` (todo a la cuenta de la API key) solo existe detrás de
     `TandaService(allow_collector=True)` para pruebas internas; producción (handlers/wiring.py) lo deja apagado.
  2. El webhook es una SEÑAL; la API de Pey (GET /transaction/{id}) es la fuente de verdad antes de marcar pagado.
  3. Idempotencia y carreras: webhook-id, claim único de transactionId y escrituras CONDICIONALES de
     contribución (no pisar una cuota pagada) y de ronda (transiciones collecting->funded->closed una sola vez).
  4. El ledger público nunca expone teléfono ni CLABE. Los logs tampoco (tanda_core.logs).
  5. Pey no tiene idempotency key: ante resultado desconocido de un POST NO se reintenta a ciegas.
Los campos de Pey se leen solo vía `tanda_core.peyfields`.
"""
from __future__ import annotations

import calendar
import hashlib
import re
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

from . import peyfields as pf
from . import validation as v
from . import webhooks
from .logs import log
from .models import (
    BANK_ACTIVE, BANK_ERROR, BANK_PENDING, BANK_PROCESSING, CONTRIB_MISMATCH, CONTRIB_PAID, CONTRIB_PENDING,
    FREQUENCIES, MODES, ROUND_CLOSED, ROUND_COLLECTING, ROUND_DISPUTED, ROUND_FUNDED, ROUND_PENDING,
    TANDA_ACTIVE, TANDA_COMPLETED, TANDA_OPEN, Contribution, Event, Member, Round, Tanda, to_cents, to_pesos,
)
from .pey_client import PeyClient, PeyError, PeyUnknownOutcome
from .security import (TOKEN_MAX_TTL_SECONDS, TOKEN_REFRESH_HINT_SECONDS, TOKEN_TTL_SECONDS, check_member_token,
                       make_member_token)

MX_TZ = timezone(timedelta(hours=-6))  # México no usa horario de verano desde 2022
MIN_MEMBERS = v.MIN_MEMBERS
CHARGE_EXPIRATION_SECONDS = 3600  # QR de cuota: 1 h (regenerable). Vigencia máxima de Pey: sin verificar.
REMINDER_COOLDOWN_SECONDS = 24 * 3600
UNKNOWN_OUTCOME_COOLDOWN_SECONDS = 60  # tras un timeout de Pey al crear QR, esperar antes de crear otro
PUSH_EXPIRATION_SECONDS = 600  # notificación CoDi "Pagar desde este cel": 10 min (mínimo de Pey: 360 s)
PUSH_UNKNOWN_COOLDOWN_SECONDS = PUSH_EXPIRATION_SECONDS  # la push en duda pudo llegar: no mandar otra mientras viva
START_DATE_MAX_PAST_DAYS = 31
START_DATE_MAX_FUTURE_DAYS = 366
RECONCILE_MAX_PAGES = 5
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class TandaError(Exception):
    """Error de regla de negocio. `http_status` opcional (si no, el handler decide; por defecto 400)."""

    def __init__(self, code: str, message: str = "", *, http_status: Optional[int] = None,
                 retry_after: Optional[int] = None, extra: Optional[dict] = None):
        super().__init__(message or code)
        self.code = code
        self.http_status = http_status
        self.retry_after = retry_after
        self.extra = extra or {}


def _check(fn, *args):
    """Ejecuta un validador y convierte ValidationError en TandaError (400)."""
    try:
        return fn(*args)
    except v.ValidationError as exc:
        raise TandaError(exc.code, str(exc)) from exc


def pey_error_to_tanda(exc: Exception, *, op: str, rejected_code: str) -> TandaError:
    """Traduce errores del cliente Pey a códigos HTTP claros (y loguea sin PII).

    PeyUnknownOutcome -> 503 pey_unknown_outcome (no reintentar a ciegas)
    PeyError 0/5xx    -> 503 pey_unavailable      · 429 -> 503 pey_rate_limited
    PeyError 401/403  -> 502 pey_auth_failed (problema de configuración nuestro)
    PeyError otro 4xx -> 422 <rejected_code> con `peyType`
    ValueError        -> 422 charge_not_allowed (validación local del cliente, p.ej. tope de seguridad)
    """
    if isinstance(exc, PeyUnknownOutcome):
        log("pey_unknown_outcome", "warning", op=op)
        return TandaError("pey_unknown_outcome",
                          "Pey no respondió a tiempo; no sabemos si la operación se completó. Espera un momento antes de reintentar.",
                          http_status=503, retry_after=UNKNOWN_OUTCOME_COOLDOWN_SECONDS)
    if isinstance(exc, PeyError):
        log("pey_error", "warning", op=op, peyStatus=exc.status, peyType=exc.type, requestId=exc.request_id)
        if exc.status == 0 or exc.status >= 500:
            return TandaError("pey_unavailable", "Pey no está disponible en este momento; intenta en unos minutos.",
                              http_status=503, retry_after=30)
        if exc.status == 429:
            return TandaError("pey_rate_limited", "Pey está recibiendo demasiadas solicitudes; intenta en un momento.",
                              http_status=503, retry_after=30)
        if exc.status in (401, 403):
            log("pey_auth_failed", "error", op=op)
            return TandaError("pey_auth_failed", "Error de configuración con Pey.", http_status=502)
        return TandaError(rejected_code, f"Pey rechazó la operación ({exc.type or exc.status})", http_status=422,
                          extra={"peyType": exc.type or None})
    if isinstance(exc, ValueError):
        log("pey_request_blocked", "warning", op=op, reason=str(exc)[:120])
        return TandaError("charge_not_allowed", "La operación excede los límites permitidos.", http_status=422)
    raise exc


def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def due_date_for(start: date, frequency: str, index: int) -> date:
    if frequency == "weekly":
        return start + timedelta(days=7 * index)
    if frequency == "biweekly":
        return start + timedelta(days=14 * index)
    if frequency == "monthly":
        return add_months(start, index)
    raise TandaError("bad_frequency")


_PERIOD_DAYS = {"weekly": 7, "biweekly": 14, "monthly": 31}


def member_token_ttl(frequency: str, max_members: int) -> int:
    """Vigencia del token: toda la tanda + 30 días de margen, entre 90 y 420 días (hallazgo G-7).

    Antes era fijo a 90 días: en una tanda mensual de 4+ meses, quien no abría la app perdía el acceso.
    """
    days = _PERIOD_DAYS.get(frequency, 31) * max(1, int(max_members or 1)) + 30
    return max(TOKEN_TTL_SECONDS, min(TOKEN_MAX_TTL_SECONDS, days * 86400))


def _mask_name(name: str) -> str:
    parts = name.strip().split()
    if not parts:
        return "?"
    return parts[0] + (f" {parts[-1][0]}." if len(parts) > 1 else "")


class TandaService:
    def __init__(
        self,
        repo,
        pey: Optional[PeyClient],
        *,
        clock: Callable[[], float] = time.time,
        id_factory: Callable[[], str] = lambda: secrets.token_hex(5),
        verify_with_api: bool = True,
        allow_collector: bool = False,
        api_key_account_clabes=(),
    ):
        self.repo = repo
        # Solo tests: el modo collector concentra pagos y está prohibido para usuarios (ver docstring del módulo).
        self.allow_collector = allow_collector is True
        # CLABEs cuya cuenta ya está ACTIVA y conectada a la API key en portal.pey.mx (p. ej. la cuenta de prueba
        # que Pey da a cada equipo). Pey no deja usarlas por id desde la API (GET/QR → 404), pero un cobro sin
        # bankAccountId liquida justo en esa cuenta. Así quien recibe con esa CLABE no espera 5 días hábiles.
        self.api_key_account_clabes = self._clean_key_clabes(api_key_account_clabes)
        self.pey = pey
        self.clock = clock
        self.new_id = id_factory
        self.verify_with_api = verify_with_api

    @staticmethod
    def _clean_key_clabes(values) -> frozenset:
        """Normaliza como al unirse (espacios/guiones fuera, dígito verificador). Antes "0121 8001..." o una CLABE con
        guiones en API_KEY_ACCOUNT_CLABES se descartaba en silencio y esa persona quedaba PENDING días."""
        out, dropped = set(), 0
        for c in values or ():
            try:
                out.add(v.clabe(c))
            except v.ValidationError:
                dropped += 1
        if dropped:
            log("api_key_clabe_ignored", "warning", count=dropped)  # sin la CLABE (dato sensible)
        return frozenset(out)

    # ------------------------------------------------------------------ util
    def _now(self) -> int:
        return int(self.clock())

    def _event(self, tanda_id: str, type_: str, **data) -> None:
        self.repo.append_event(Event(tanda_id=tanda_id, ts=self._now(), type=type_, data=data))

    def _tanda(self, tanda_id: str) -> Tanda:
        t = self.repo.get_tanda(tanda_id) if isinstance(tanda_id, str) and _ID_RE.match(tanda_id) else None
        if not t:
            raise TandaError("tanda_not_found")
        return t

    def _need_pey(self) -> PeyClient:
        if self.pey is None:
            raise TandaError("pey_not_configured", "Falta PEY_API_KEY")
        return self.pey

    @staticmethod
    def num_ref(tanda: Tanda, round_no: int, slot: int) -> str:
        """numRef = código de tanda (3) + ronda (2) + slot (2) = 7 dígitos máx (límite de Pey)."""
        return f"{tanda.code3:03d}{round_no:02d}{slot:02d}"

    # ----------------------------------------------------------------- tandas
    def create_tanda(
        self, *, name, contribution_mxn, frequency, max_members, mode="direct",
        recipient_pays_self: bool = False, grace_days: int = 2,
    ) -> Tanda:
        """Valida entradas crudas (tal como llegan del JSON) y crea la tanda."""
        name = _check(v.tanda_name, name)
        cents = _check(v.amount_cents, contribution_mxn)
        frequency = _check(v.choice, frequency, FREQUENCIES, "bad_frequency", "Frecuencia")
        max_members = _check(v.max_members, max_members)
        mode = _check(v.choice, mode, MODES, "bad_mode", "Modo")
        if mode != "direct" and not self.allow_collector:
            raise TandaError("mode_not_allowed",
                             "Solo se permiten tandas directas: cada cuota llega a la CLABE de quien recibe la ronda. "
                             "No concentramos pagos de terceros en una cuenta.", http_status=400)
        if not (isinstance(grace_days, int) and 0 <= grace_days <= 7):
            raise TandaError("bad_grace_days", "Días de gracia entre 0 y 7")
        t = Tanda(
            id=self.new_id(), name=name, contribution_cents=cents, frequency=frequency, max_members=max_members,
            mode=mode, status=TANDA_OPEN, code3=100 + secrets.randbelow(900), created_at=self._now(),
            recipient_pays_self=bool(recipient_pays_self), grace_days=grace_days,
        )
        self.repo.put_tanda(t)
        self._event(t.id, "tanda_created", name=t.name, mode=mode, max_members=max_members)
        log("tanda_created", tanda=t.id, mode=mode, maxMembers=max_members)
        return t

    def add_member(self, tanda_id: str, *, name, phone, clabe, consent, slot=None) -> Member:
        t = self._tanda(tanda_id)
        if t.status != TANDA_OPEN:
            raise TandaError("tanda_not_open", "Los lugares se bloquean al iniciar (evita lugares revendidos)", http_status=409)
        if consent is not True:
            raise TandaError("consent_required", "Se requiere consentimiento (aviso de privacidad y reglas)")
        phone = _check(v.phone, phone)
        name = _check(v.person_name, name)
        slot = _check(v.slot, slot, t.max_members)
        if t.mode == "direct":
            clabe = _check(v.clabe, clabe)
        members = self.repo.list_members(tanda_id)
        if len(members) >= t.max_members:
            raise TandaError("tanda_full", http_status=409)
        if any(m.phone == phone for m in members):
            raise TandaError("phone_already_joined", "Ese celular ya está en la tanda", http_status=409)
        taken = {m.slot for m in members}
        if slot in taken:
            raise TandaError("slot_taken", http_status=409)
        # Reservas únicas (escritura condicional) ANTES de llamar a Pey: dos "unirse" simultáneos ya no pueden quedar
        # en el mismo lugar ni pasar del cupo (antes la tanda quedaba con N+1 integrantes y nunca podía iniciar).
        mid = self.new_id()
        if slot is None:
            slot = next((s for s in range(1, t.max_members + 1) if s not in taken and self._claim_join(t.id, f"SLOT#{s:03d}", mid)), None)
            if slot is None:
                raise TandaError("tanda_full", http_status=409)
        elif not self._claim_join(t.id, f"SLOT#{slot:03d}", mid):
            raise TandaError("slot_taken", http_status=409)
        claims = [f"SLOT#{slot:03d}"]
        phone_claim = "PHONE#" + hashlib.sha256(phone.encode()).hexdigest()[:32]
        if not self._claim_join(t.id, phone_claim, mid):
            self._release_join(t.id, claims, mid)
            raise TandaError("phone_already_joined", "Ese celular ya está en la tanda", http_status=409)
        claims.append(phone_claim)
        bank_id, bank_status, last4 = None, BANK_PENDING, ""
        try:
            if t.mode == "direct" and clabe in self.api_key_account_clabes:
                last4, bank_status = clabe[-4:], BANK_ACTIVE  # bank_id None → el cobro va a la cuenta de la API key
                log("member_api_key_account", tanda=tanda_id, slot=slot)
            elif t.mode == "direct":
                last4 = clabe[-4:]
                try:
                    res = self._need_pey().register_bank_account(
                        alias=f"{t.name[:30]}-{slot}", name=name, clabe=clabe, entity="PERSON")
                except (PeyError, ValueError) as exc:
                    raise pey_error_to_tanda(exc, op="register_bank_account", rejected_code="pey_bank_account_failed") from exc
                bank_id = pf.bank_account_id(res)
                if not bank_id:
                    log("pey_bad_response", "error", op="register_bank_account")
                    raise TandaError("pey_bad_response", "Respuesta inesperada de Pey", http_status=502)
                bank_status = pf.bank_status(res, BANK_PENDING)
            if self.repo.get_tanda(tanda_id).status != TANDA_OPEN:
                raise TandaError("tanda_not_open", "Los lugares se bloquean al iniciar (evita lugares revendidos)", http_status=409)
        except BaseException:
            self._release_join(t.id, claims, mid)
            raise
        m = Member(
            id=mid, tanda_id=tanda_id, name=name, slot=slot, phone=phone, clabe_last4=last4,
            bank_account_id=bank_id, bank_status=bank_status, consent_at=self._now(), joined_at=self._now(),
        )
        self.repo.put_member(m)
        # condicional: con un put_tanda de la copia leída al inicio, un "unirse" lento podía regresar a `open` una
        # tanda que otro ya había iniciado, o dos primeros integrantes creerse organizadores.
        self.repo.set_organizer_if_empty(tanda_id, m.id)
        self._event(tanda_id, "member_joined", slot=slot, name=_mask_name(m.name), bank_status=bank_status)
        log("member_joined", tanda=tanda_id, slot=slot, bankStatus=bank_status)
        return m

    JOIN_CLAIM_STALE_SECONDS = 300  # reserva sin integrante (p.ej. el Lambda murió esperando a Pey): se puede retomar

    def _claim_join(self, tid: str, name: str, mid: str) -> bool:
        now = self._now()
        if self.repo.claim(tid, name, mid, now):
            return True
        cur = self.repo.get_claim(tid, name) or {}
        owner = cur.get("owner") or ""
        if (owner and now - int(cur.get("at") or 0) > self.JOIN_CLAIM_STALE_SECONDS
                and self.repo.get_member(tid, owner) is None):
            return self.repo.claim(tid, name, mid, now, replace_owner=owner)
        return False

    def _release_join(self, tid: str, names: list, mid: str) -> None:
        for name in names:
            try:
                self.repo.release_claim(tid, name, mid)
            except Exception as exc:  # noqa: BLE001 - la reserva vieja se retoma tras JOIN_CLAIM_STALE_SECONDS
                log("join_release_failed", "warning", tanda=tid, errorType=type(exc).__name__)

    def sync_bank_accounts(self, tanda_id: Optional[str] = None) -> int:
        """Consulta a Pey las cuentas en PENDING/PROCESSING (el webhook bank.account.updated NO avisa de ERROR)."""
        updated = 0
        tandas = [self._tanda(tanda_id)] if tanda_id else self.repo.list_tandas((TANDA_OPEN, TANDA_ACTIVE))
        for t in tandas:
            for m in self.repo.list_members(t.id):
                if m.bank_account_id and m.bank_status in (BANK_PENDING, BANK_PROCESSING):
                    try:
                        res = self._need_pey().get_bank_account(m.bank_account_id)
                    except PeyError as exc:
                        log("bank_sync_failed", "warning", tanda=t.id, slot=m.slot, peyStatus=exc.status)
                        continue
                    new = pf.bank_status(res, m.bank_status)
                    if new != m.bank_status:
                        m.bank_status = new
                        self.repo.set_member_bank_status(t.id, m.id, new)  # sin pisar token_gen (rotación)
                        self._event(t.id, "bank_account_status", slot=m.slot, status=new)
                        updated += 1
        return updated

    def start_tanda(self, tanda_id: str, *, start_date, allow_pending_accounts: bool = False) -> Tanda:
        t = self._tanda(tanda_id)
        start_date = _check(v.iso_date, start_date)
        today = datetime.fromtimestamp(self._now(), MX_TZ).date()
        if not (today - timedelta(days=START_DATE_MAX_PAST_DAYS) <= start_date <= today + timedelta(days=START_DATE_MAX_FUTURE_DAYS)):
            raise TandaError("bad_start_date", "La fecha de inicio debe estar dentro del próximo año")
        if t.status != TANDA_OPEN:
            raise TandaError("tanda_not_open", http_status=409)
        members = self.repo.list_members(tanda_id)
        if len(members) != t.max_members:
            raise TandaError("tanda_not_full", f"Faltan {t.max_members - len(members)} integrantes", http_status=409)
        if t.mode == "direct" and not allow_pending_accounts:
            not_ready = [m.slot for m in members if m.bank_status != BANK_ACTIVE]
            if not_ready:
                raise TandaError("accounts_not_active", f"CLABEs aún no activas en CoDi (lugares {not_ready}); registro Pey hasta 5 días hábiles", http_status=409)
        t.status, t.start_date, t.current_round = TANDA_ACTIVE, start_date.isoformat(), 0
        if not self.repo.put_tanda(t, expected_status=TANDA_OPEN):  # dos "iniciar" simultáneos: gana uno
            raise TandaError("tanda_not_open", http_status=409)
        for i, m in enumerate(members):  # el orden de cobro es el slot (público y fijo desde el inicio)
            self.repo.put_round(Round(tanda_id, i + 1, m.id, due_date_for(start_date, t.frequency, i).isoformat()))
        self._event(tanda_id, "tanda_started", start_date=t.start_date)
        log("tanda_started", tanda=tanda_id)
        self._open_round(t, 1)
        return self.repo.get_tanda(tanda_id)

    def _open_round(self, t: Tanda, number: int) -> None:
        r = self.repo.get_round(t.id, number)
        r.status, r.opened_at = ROUND_COLLECTING, self._now()
        if not self.repo.put_round(r, expected_status=ROUND_PENDING):
            return  # ya la abrió otro proceso
        for m in self.repo.list_members(t.id):
            if m.id == r.recipient_member_id and not t.recipient_pays_self:
                continue
            if self.repo.get_contribution(t.id, number, m.id) is None:
                self.repo.put_contribution(Contribution(t.id, number, m.id, t.contribution_cents))
        t = self.repo.get_tanda(t.id)
        t.current_round = number
        self.repo.put_tanda(t, expected_status=TANDA_ACTIVE)
        self._event(t.id, "round_opened", round=number, due=r.due_date)

    # --------------------------------------------------------- tokens miembro
    def issue_member_token(self, tanda_id: str, member_id: str, app_secret: str) -> dict:
        m = self.repo.get_member(tanda_id, member_id)
        if not m:
            raise TandaError("unauthorized", http_status=401)
        t = self.repo.get_tanda(tanda_id)
        ttl = member_token_ttl(t.frequency, t.max_members) if t else TOKEN_TTL_SECONDS
        tok, exp = make_member_token(app_secret, tanda_id, member_id, now=self._now(), gen=m.token_gen, ttl=ttl)
        return {"memberToken": tok, "memberTokenExpiresAt": exp}

    def authenticate_member(self, tanda_id: str, member_id: str, token: str, app_secret: str) -> Member:
        """Valida X-Member-Id/X-Member-Token. Lanza TandaError 401 (unauthorized | token_expired)."""
        m = None
        if isinstance(member_id, str) and _ID_RE.match(member_id) and isinstance(tanda_id, str) and _ID_RE.match(tanda_id):
            m = self.repo.get_member(tanda_id, member_id)
        chk = check_member_token(app_secret, tanda_id, member_id or "", token or "", now=self._now(),
                                 current_gen=m.token_gen if m else None)
        if not chk.ok:
            if chk.reason == "expired":
                raise TandaError("token_expired", "Tu acceso expiró", http_status=401)
            raise TandaError("unauthorized", http_status=401)
        return m

    def rotate_member_token(self, tanda_id: str, member_id: str, app_secret: str) -> dict:
        """Incrementa la generación (invalida el token anterior) y emite uno nuevo. Requiere autenticación previa."""
        m = self.repo.get_member(tanda_id, member_id)
        if not m:
            raise TandaError("unauthorized", http_status=401)
        # ADD atómico (no put_member de una copia): un sync de CLABE concurrente ya no puede revivir el token viejo
        if self.repo.bump_token_gen(tanda_id, member_id) is None:
            raise TandaError("unauthorized", http_status=401)
        log("member_token_rotated", tanda=tanda_id, slot=m.slot)
        out = self.issue_member_token(tanda_id, member_id, app_secret)
        out["refreshAfter"] = out["memberTokenExpiresAt"] - TOKEN_REFRESH_HINT_SECONDS
        return out

    def recover_member_access(self, tanda_id: str, organizer_id: str, slot: int, app_secret: str) -> dict:
        """Quien organiza reemite el acceso de un integrante que lo perdió (cambió de cel, borró datos, venció).

        Se identifica por lugar (`slot`), que es lo único que la vista pública muestra; el memberId no es público.
        Invalida el token anterior de ese integrante (sube su generación). Hallazgo G-7. La autenticación del
        organizador la hace el handler; aquí se vuelve a verificar que `organizer_id` sea quien organiza.
        """
        t = self._tanda(tanda_id)
        if organizer_id != t.organizer_member_id:
            raise TandaError("not_organizer", "Solo quien organiza puede reenviar accesos", http_status=403)
        m = next((x for x in self.repo.list_members(tanda_id) if x.slot == slot), None)
        if not m:
            raise TandaError("not_found", "Integrante no encontrado", http_status=404)
        if self.repo.bump_token_gen(tanda_id, m.id) is None:
            raise TandaError("not_found", "Integrante no encontrado", http_status=404)
        log("member_access_recovered", tanda=tanda_id, slot=m.slot)
        out = self.issue_member_token(tanda_id, m.id, app_secret)
        out.update({"memberId": m.id, "slot": m.slot})
        return out

    # ----------------------------------------------------------------- cobros
    def _payable(self, tanda_id: str, round_no, member_id: str):
        """Validaciones comunes a QR y push: ronda cobrando, cuota no pagada (concilia QRs previos), no receptor,
        sin cobro QR en duda y CLABE de quien recibe activa. Devuelve (tanda, ronda, contribución, pagador, receptor, bank_id)."""
        t = self._tanda(tanda_id)
        round_no = _check(v.round_number, round_no)
        r = self.repo.get_round(tanda_id, round_no)
        c = self.repo.get_contribution(tanda_id, round_no, member_id)
        if not r or not c:
            raise TandaError("contribution_not_found")  # incluye a quien recibe (no tiene cuota que pagar)
        if r.status != ROUND_COLLECTING:
            raise TandaError("round_not_collecting", http_status=409)
        if c.status == CONTRIB_PAID:
            raise TandaError("already_paid", "Esta cuota ya está pagada", http_status=409)
        if c.qr_id and self.pey is not None:
            try:
                if self._reconcile_contribution(t.id, round_no, c):
                    raise TandaError("already_paid", "Tu pago ya se registró", http_status=409)
            except PeyError as exc:
                log("charge_reconcile_failed", "warning", tanda=tanda_id, round=round_no, peyStatus=exc.status)
            c = self.repo.get_contribution(tanda_id, round_no, member_id)
        if c.charge_unknown_at and self._now() - c.charge_unknown_at < UNKNOWN_OUTCOME_COOLDOWN_SECONDS:
            wait = UNKNOWN_OUTCOME_COOLDOWN_SECONDS - (self._now() - c.charge_unknown_at)
            raise TandaError("charge_in_doubt", "Estamos confirmando tu cobro anterior con Pey; intenta en unos segundos.",
                             http_status=503, retry_after=wait)
        payer = self.repo.get_member(tanda_id, member_id)
        recipient = self.repo.get_member(tanda_id, r.recipient_member_id)
        if not payer or not recipient or payer.id == recipient.id and not t.recipient_pays_self:
            raise TandaError("contribution_not_found")
        bank_id = None
        if t.mode == "direct":
            if recipient.bank_status != BANK_ACTIVE:
                raise TandaError("recipient_account_not_active", "La CLABE de quien recibe aún no está activa en CoDi", http_status=409)
            bank_id = recipient.bank_account_id
        elif not self.allow_collector:
            raise TandaError("mode_not_allowed", "Esta tanda no cobra directo a la CLABE de quien recibe.", http_status=409)
        return t, round_no, c, payer, recipient, bank_id

    def create_charge(self, tanda_id: str, round_no: int, member_id: str, *, generate_image: bool = True) -> dict:
        """Crea el QR CoDi de la cuota de `member_id` hacia quien recibe la ronda.

        Sin idempotency key en Pey: si un intento previo quedó en resultado desconocido, durante
        UNKNOWN_OUTCOME_COOLDOWN_SECONDS respondemos 503 en vez de crear otro QR. Si ya había un QR conocido,
        antes de crear otro conciliamos por GET (list_qr_transactions) por si ya se pagó.
        """
        t, round_no, c, payer, recipient, bank_id = self._payable(tanda_id, round_no, member_id)
        try:
            res = self._need_pey().create_qr(
                to_pesos(c.expected_cents),
                concept=f"Tanda {t.name}"[:40],
                expiration=CHARGE_EXPIRATION_SECONDS,
                num_ref=self.num_ref(t, round_no, payer.slot),
                bank_account_id=bank_id,
                generate_image=generate_image,
                metadata={"tandaId": tanda_id, "round": round_no, "memberId": member_id, "slot": payer.slot, "kind": "cuota"},
            )
        except PeyUnknownOutcome as exc:
            # NO reintentar: el QR pudo haberse creado. Nadie lo vio, así que no puede pagarse; esperamos y avisamos.
            c.charge_unknown_at = self._now()
            self._update_contrib(c, charge_unknown_at=c.charge_unknown_at)
            self._event(tanda_id, "charge_unknown_outcome", round=round_no, slot=payer.slot)
            raise pey_error_to_tanda(exc, op="create_qr", rejected_code="pey_charge_failed") from exc
        except (PeyError, ValueError) as exc:
            raise pey_error_to_tanda(exc, op="create_qr", rejected_code="pey_charge_failed") from exc
        qid, qstr = pf.qr_id(res), pf.qr_string(res)
        if not qid or not qstr:
            log("pey_bad_response", "error", op="create_qr")
            raise TandaError("pey_bad_response", "Respuesta inesperada de Pey", http_status=502)
        c = self._record_qr(c, qid)
        self._event(tanda_id, "charge_created", round=round_no, slot=payer.slot)
        log("charge_created", tanda=tanda_id, round=round_no, slot=payer.slot)
        return {"qrId": qid, "qrString": qstr, "qrImage": pf.qr_image(res),
                "amountMxn": to_pesos(c.expected_cents), "expiresInSeconds": CHARGE_EXPIRATION_SECONDS,
                "expiresAt": c.qr_created_at + CHARGE_EXPIRATION_SECONDS,
                "recipientSlot": recipient.slot, "numRef": self.num_ref(t, round_no, payer.slot)}

    def _update_contrib(self, c: Contribution, **fields) -> bool:
        """Escritura por campos (condicional a que la cuota no esté pagada). Antes se hacía PutItem de la copia leída
        al inicio: un recordatorio o webhook lento borraba el `qr_id` de un QR creado mientras tanto y ese pago real
        ya no se podía confirmar (payableId fuera de los QRs de la cuota) ni conciliar."""
        return self.repo.update_contribution(c.tanda_id, c.round, c.member_id, fields, unless_status=CONTRIB_PAID)

    def _record_qr(self, c: Contribution, qid: str) -> Contribution:
        """Guarda el QR nuevo moviendo el anterior a past_qr_ids, con control optimista sobre `qr_id`: dos cobros
        simultáneos no se pierden el QR uno al otro (los dos pueden pagarse)."""
        for _ in range(5):
            past = list(c.past_qr_ids or [])
            if c.qr_id and c.qr_id != qid:
                past = ([x for x in past if x != c.qr_id] + [c.qr_id])[-10:]
            fields = {"qr_id": qid, "qr_created_at": self._now(), "charge_unknown_at": None, "past_qr_ids": past}
            if self.repo.update_contribution(c.tanda_id, c.round, c.member_id, fields, unless_status=CONTRIB_PAID,
                                             expect={"qr_id": c.qr_id}):
                for k, val in fields.items():
                    setattr(c, k, val)
                return c
            cur = self.repo.get_contribution(c.tanda_id, c.round, c.member_id)
            if cur is None or cur.status == CONTRIB_PAID:
                break
            c = cur
        log("charge_record_conflict", "warning", tanda=c.tanda_id, round=c.round)
        c.qr_id, c.qr_created_at = qid, self._now()
        return c

    def send_push(self, tanda_id: str, round_no: int, member_id: str) -> dict:
        """"Pagar desde este cel": notificación de cobro CoDi (POST /codi/pn) al celular REGISTRADO de `member_id`.

        Nunca a un número que venga en la petición. Mismo destino y metadata que el QR (bankAccountId de quien
        recibe; {tandaId, round, memberId, slot, kind:"cuota"}) para que `codi.pn.payment_received` acredite igual.
        La notificación NO llega a todos los bancos: el QR sigue siendo la alternativa. Sin idempotency key: si Pey
        no responde, la push pudo llegar; durante PUSH_UNKNOWN_COOLDOWN_SECONDS no se manda otra (503 push_in_doubt).
        Respuesta sin PII: solo los últimos 4 dígitos del celular.
        """
        t, round_no, c, payer, recipient, bank_id = self._payable(tanda_id, round_no, member_id)
        if c.push_unknown_at and self._now() - c.push_unknown_at < PUSH_UNKNOWN_COOLDOWN_SECONDS:
            wait = PUSH_UNKNOWN_COOLDOWN_SECONDS - (self._now() - c.push_unknown_at)
            raise TandaError("push_in_doubt", "No supimos si tu banco recibió la notificación anterior. Revisa tu app "
                             "del banco o paga con el QR.", http_status=503, retry_after=wait)
        if not payer.phone:
            raise TandaError("push_not_available", "No tenemos un celular registrado para enviarte el cobro.", http_status=409)
        try:
            self._need_pey().create_push(
                to_pesos(c.expected_cents), payer.phone,
                concept=f"Tanda {t.name}"[:40],
                expiration=PUSH_EXPIRATION_SECONDS,
                num_ref=self.num_ref(t, round_no, payer.slot),
                bank_account_id=bank_id,
                metadata={"tandaId": tanda_id, "round": round_no, "memberId": member_id, "slot": payer.slot, "kind": "cuota"},
            )
        except PeyUnknownOutcome as exc:
            c.push_unknown_at = self._now()
            self._update_contrib(c, push_unknown_at=c.push_unknown_at)
            self._event(tanda_id, "push_unknown_outcome", round=round_no, slot=payer.slot)
            raise pey_error_to_tanda(exc, op="create_push", rejected_code="pey_push_failed") from exc
        except (PeyError, ValueError) as exc:
            raise pey_error_to_tanda(exc, op="create_push", rejected_code="pey_push_failed") from exc
        c.push_sent_at, c.push_unknown_at = self._now(), None
        self._update_contrib(c, push_sent_at=c.push_sent_at, push_unknown_at=None)
        self._event(tanda_id, "push_sent", round=round_no, slot=payer.slot)
        log("push_sent", tanda=tanda_id, round=round_no, slot=payer.slot)
        return {"sent": True, "phoneLast4": payer.phone[-4:], "amountMxn": to_pesos(c.expected_cents),
                "expiresInSeconds": PUSH_EXPIRATION_SECONDS}

    # --------------------------------------------------------------- webhooks
    def handle_webhook(self, headers: dict, raw_body: bytes | str, secret: str, *, now: Optional[float] = None) -> dict:
        """Verifica firma, rutea el evento y devuelve un resumen. Lanza WebhookVerificationError si la firma falla.
        Lanza TandaError (-> 500, Pey reintenta) si no se pudo confirmar contra la API de Pey."""
        parsed = webhooks.verify(secret, headers, raw_body, now=now)
        event, wid = parsed["event"], parsed["id"]
        if not isinstance(event, dict):
            return {"status": "ignored", "reason": "cuerpo no es objeto", "webhookId": wid}
        etype = pf.event_type(event)
        if etype in ("codi.qr.payment_received", "codi.pn.payment_received"):
            result = self._apply_payment(event)
        elif etype == "bank.account.updated":
            result = {"status": "bank_account_event", "synced": self._sync_from_event(event)}
        else:
            result = {"status": "ignored", "type": etype}
        self.repo.claim_webhook(wid)  # contabilidad; la idempotencia real vive en tx/contribución
        result["webhookId"] = wid
        log("webhook_processed", type=etype, result=result.get("status"), webhookId=wid)
        return result

    def _sync_from_event(self, event: dict) -> int:
        """Payload de bank.account.updated sin verificar: buscamos un id y consultamos la API."""
        bank_id = pf.event_bank_account_id(event)
        n = 0
        if bank_id and self.pey:
            for t in self.repo.list_tandas((TANDA_OPEN, TANDA_ACTIVE)):
                for m in self.repo.list_members(t.id):
                    if m.bank_account_id == bank_id:
                        try:
                            res = self.pey.get_bank_account(bank_id)
                        except PeyError as exc:
                            raise TandaError("pey_verify_failed", "No pudimos confirmar con Pey; intenta en unos minutos.",
                                             http_status=503, retry_after=30) from exc  # webhook -> 500, Pey reintenta
                        new = pf.bank_status(res, m.bank_status)
                        if new != m.bank_status:
                            m.bank_status = new
                            self.repo.set_member_bank_status(t.id, m.id, new)
                            self._event(t.id, "bank_account_status", slot=m.slot, status=new)
                        n += 1
        return n

    def _record_double_payment(self, tid: str, rnd: int, mid: str, tx_id: str, key: str) -> dict:
        """Otra transacción ya pagó esta cuota: la persona pagó dos veces. Se registra (una vez) para devolución."""
        if self.repo.claim_transaction(f"{tx_id}#double", key):  # registro único por transacción
            self._event(tid, "double_payment", round=rnd, slot=self._slot(tid, mid))
            log("double_payment", "warning", tanda=tid, round=rnd)
        return {"status": "double_payment", "transactionId": tx_id}

    def _slot(self, tid: str, mid: str) -> Optional[int]:
        m = self.repo.get_member(tid, mid)
        return m.slot if m else None

    def _apply_payment(self, event: dict) -> dict:
        ext = pf.event_external_metadata(event)
        tid, rnd, mid = ext.get("tandaId"), ext.get("round"), ext.get("memberId")
        tx_id = pf.event_tx_id(event)
        if not (tid and rnd and mid and tx_id):
            return {"status": "unmatched", "reason": "sin metadata de tanda"}
        try:
            rnd = int(rnd)
        except (TypeError, ValueError):
            return {"status": "unmatched", "reason": "ronda inválida"}
        if not (isinstance(tid, str) and _ID_RE.match(tid) and isinstance(mid, str) and _ID_RE.match(mid)):
            return {"status": "unmatched", "reason": "ids inválidos"}
        c = self.repo.get_contribution(tid, rnd, mid)
        if not c:
            return {"status": "unmatched", "reason": "contribución no existe"}
        key = f"{tid}/{rnd}/{mid}"
        if c.status == CONTRIB_PAID:
            if c.transaction_id == tx_id:
                return {"status": "duplicate", "transactionId": tx_id}
            owner = self.repo.get_tx_key(tx_id)
            if owner not in (None, key):
                return {"status": "duplicate_other", "transactionId": tx_id}
            return self._record_double_payment(tid, rnd, mid, tx_id, key)
        paid_cents = pf.event_amount_cents(event)
        if paid_cents is None:
            return {"status": "unmatched", "reason": "monto ilegible"}
        if c.status == CONTRIB_MISMATCH and c.transaction_id == tx_id:
            return {"status": "duplicate", "transactionId": tx_id}  # reintento de Pey: sin eventos repetidos
        if paid_cents != c.expected_cents:
            if not self.repo.claim_transaction(tx_id, key) and self.repo.get_tx_key(tx_id) != key:
                return {"status": "duplicate_other", "transactionId": tx_id}
            c.status, c.paid_cents, c.transaction_id = CONTRIB_MISMATCH, paid_cents, tx_id
            if self._update_contrib(c, status=c.status, paid_cents=paid_cents, transaction_id=tx_id):
                self._event(tid, "payment_mismatch", round=rnd, expected=c.expected_cents, got=paid_cents)
            return {"status": "mismatch", "expected": c.expected_cents, "got": paid_cents}
        date_paid = pf.event_date_paid(event)
        if self.verify_with_api:
            if self.pey is None:
                # fail-closed (hallazgo G-4): sin cliente Pey no hay fuente de verdad; el webhook solo NO acredita
                log("webhook_unverifiable", "error", reason="pey_not_configured")
                return {"status": "not_confirmed", "transactionId": tx_id}
            try:
                tx = self.pey.get_transaction(tx_id)
            except PeyError as exc:
                log("webhook_verify_failed", "warning", peyStatus=exc.status, peyType=exc.type)
                # webhook -> 500 para que Pey reintente; en "cobrar" (conciliación previa) -> 503, no 400
                raise TandaError("pey_verify_failed", "No pudimos confirmar tu pago con Pey; intenta en unos minutos.",
                                 http_status=503, retry_after=30) from exc
            except ValueError:  # id de transacción inválido para la ruta (p.ej. "..")
                log("webhook_bad_tx_id", "warning")
                return {"status": "not_confirmed", "transactionId": tx_id}
            if not pf.tx_is_paid(tx) or pf.tx_amount_cents(tx) != c.expected_cents:
                return {"status": "not_confirmed", "transactionId": tx_id}
            # releer: un QR creado mientras esperábamos a Pey también debe contar como de esta cuota
            if not self._tx_matches(tx, tid, rnd, mid, self.repo.get_contribution(tid, rnd, mid) or c):
                log("webhook_tx_mismatch", "warning", tanda=tid, round=rnd)
                return {"status": "not_confirmed", "transactionId": tx_id}
            date_paid = pf.tx_date_paid(tx) or date_paid  # la API es la fuente de verdad (a tiempo / tarde)
        if not self.repo.claim_transaction(tx_id, key) and self.repo.get_tx_key(tx_id) != key:
            return {"status": "duplicate_other", "transactionId": tx_id}
        paid_at = int(date_paid or self._now())
        c.status, c.transaction_id, c.paid_at, c.paid_cents = CONTRIB_PAID, tx_id, paid_at, paid_cents
        c.tracking_key = pf.event_tracking_key(event)
        c.paid_on_time = paid_at <= self._deadline_ts(self.repo.get_round(tid, rnd), self._tanda(tid))
        if not self._update_contrib(c, status=c.status, transaction_id=tx_id, paid_at=paid_at, paid_cents=paid_cents,
                                    tracking_key=c.tracking_key, paid_on_time=c.paid_on_time):
            # carrera: otro webhook acreditó la cuota entre nuestra lectura y esta escritura
            cur = self.repo.get_contribution(tid, rnd, mid)
            if cur and cur.transaction_id == tx_id:
                return {"status": "duplicate", "transactionId": tx_id}
            return self._record_double_payment(tid, rnd, mid, tx_id, key)
        self._event(tid, "contribution_paid", round=rnd, member=mid, on_time=c.paid_on_time, tracking=c.tracking_key)
        self._maybe_fund_round(tid, rnd)
        return {"status": "paid", "transactionId": tx_id, "round": rnd}

    @staticmethod
    def _tx_matches(tx: dict, tid: str, rnd: int, mid: str, c: Optional[Contribution] = None) -> bool:
        """Defensa en profundidad (hallazgo G-3): el tx confirmado por GET debe ser de ESTA cuota, aunque el webhook
        (p.ej. firmado con un whsec filtrado) diga otra cosa.
        - Pago de QR (`payableType` API_CODI_QR, verificado en producción): `payableId` debe ser un QR de esta cuota
          (el actual o uno anterior aún pagable).
        - Si Pey llegara a devolver nuestra metadata, también debe coincidir."""
        ptype, pid = pf.tx_payable(tx)
        if c is not None and ptype == "API_CODI_QR" and pid:
            if pid not in {c.qr_id, *(c.past_qr_ids or [])}:
                return False
        ext = pf.tx_external_metadata(tx)
        if not ext:
            return True
        if "orderId" in ext:
            return False
        want = {"tandaId": tid, "round": str(rnd), "memberId": mid}
        return all(str(ext[k]) == v for k, v in want.items() if k in ext)

    @staticmethod
    def _deadline_ts(r: Round, t: Tanda) -> int:
        d = date.fromisoformat(r.due_date)
        end = datetime(d.year, d.month, d.day, tzinfo=MX_TZ) + timedelta(days=t.grace_days + 1)
        return int(end.timestamp())

    def _maybe_fund_round(self, tid: str, rnd: int) -> None:
        r = self.repo.get_round(tid, rnd)
        if r.status != ROUND_COLLECTING:
            return
        if all(c.status == CONTRIB_PAID for c in self.repo.list_contributions(tid, rnd)):
            r.status, r.funded_at = ROUND_FUNDED, self._now()
            if self.repo.put_round(r, expected_status=ROUND_COLLECTING):  # solo un webhook dispara "funded"
                self._event(tid, "round_funded", round=rnd)

    # ------------------------------------------------------- cierre de ronda
    def confirm_receipt(self, tanda_id: str, round_no: int, member_id: str) -> Round:
        """Quien recibe confirma que el dinero llegó. Cierra la ronda y abre la siguiente (una sola vez)."""
        t = self._tanda(tanda_id)
        round_no = _check(v.round_number, round_no)
        r = self.repo.get_round(tanda_id, round_no)
        if not r:
            raise TandaError("round_not_found")
        if member_id != r.recipient_member_id:
            raise TandaError("not_recipient", http_status=403)
        if r.status == ROUND_CLOSED:
            raise TandaError("already_confirmed", "Esta ronda ya se confirmó", http_status=409)
        if r.status != ROUND_FUNDED:
            raise TandaError("round_not_funded", http_status=409)
        r.status, r.closed_at = ROUND_CLOSED, self._now()
        if not self.repo.put_round(r, expected_status=ROUND_FUNDED):
            raise TandaError("already_confirmed", "Esta ronda ya se confirmó", http_status=409)
        self._event(tanda_id, "round_closed", round=round_no)
        if round_no >= t.max_members:
            t = self.repo.get_tanda(tanda_id)
            t.status = TANDA_COMPLETED
            if self.repo.put_tanda(t, expected_status=TANDA_ACTIVE):
                self._event(tanda_id, "tanda_completed")
        else:
            self._open_round(t, round_no + 1)
        log("round_closed", tanda=tanda_id, round=round_no)
        return r

    def dispute_round(self, tanda_id: str, round_no: int, member_id: str, note) -> Round:
        self._tanda(tanda_id)
        round_no = _check(v.round_number, round_no)
        note = _check(v.note, note)
        r = self.repo.get_round(tanda_id, round_no)
        if not r:
            raise TandaError("round_not_found")
        if member_id != r.recipient_member_id:
            raise TandaError("not_recipient", http_status=403)
        if r.status not in (ROUND_COLLECTING, ROUND_FUNDED):
            raise TandaError("round_not_disputable", http_status=409)
        prev = r.status
        r.status, r.dispute_note = ROUND_DISPUTED, note
        if not self.repo.put_round(r, expected_status=prev):
            raise TandaError("round_not_disputable", http_status=409)
        self._event(tanda_id, "round_disputed", round=round_no)
        return r

    # --------------------------------------------- recordatorios y conciliación
    def run_reminders(self, *, today: Optional[date] = None) -> list:
        """Push CoDi (una vez cada 24 h) a quien no ha pagado y la ronda vence en <= 1 día o ya venció."""
        today = today or datetime.fromtimestamp(self._now(), MX_TZ).date()
        sent = []
        for t in self.repo.list_active_tandas():
            try:
                self._remind_tanda(t, today, sent)
            except Exception as exc:  # noqa: BLE001 - una tanda rota no debe dejar sin recordatorio a las demás
                log("reminder_tanda_failed", "error", tanda=t.id, errorType=type(exc).__name__)
        return sent

    def _remind_tanda(self, t: Tanda, today: date, sent: list) -> None:
        r = self.repo.get_round(t.id, t.current_round)
        if not r or r.status != ROUND_COLLECTING:
            return
        if t.mode != "direct" and not self.allow_collector:
            return  # nunca cobrar a una cuenta concentradora fuera de pruebas
        if date.fromisoformat(r.due_date) - today > timedelta(days=1):
            return
        recipient = self.repo.get_member(t.id, r.recipient_member_id)
        for c in self.repo.list_contributions(t.id, r.number):
            if c.status == CONTRIB_PAID:
                continue
            if c.last_reminder_at and self._now() - c.last_reminder_at < REMINDER_COOLDOWN_SECONDS:
                continue
            # la persona pidió "Pagar desde este cel" hace poco (o quedó en duda): otra push de cobro podría
            # pagarse dos veces (sin idempotency key en Pey)
            if c.push_unknown_at and self._now() - c.push_unknown_at < PUSH_UNKNOWN_COOLDOWN_SECONDS:
                continue
            if c.push_sent_at and self._now() - c.push_sent_at < PUSH_EXPIRATION_SECONDS:
                continue
            # tiene un QR vigente (lo está pagando ahora): una push encima podía pagarse además del QR (doble cobro)
            if c.qr_id and c.qr_created_at and self._now() - c.qr_created_at < CHARGE_EXPIRATION_SECONDS:
                continue
            payer = self.repo.get_member(t.id, c.member_id)
            if not payer or not recipient:
                continue
            if t.mode == "direct" and recipient.bank_status != BANK_ACTIVE:
                continue
            try:
                res = self._need_pey().create_push(
                    to_pesos(c.expected_cents), payer.phone,
                    concept=f"Tanda {t.name} r{r.number}"[:40], expiration=360 * 10,
                    num_ref=self.num_ref(t, r.number, payer.slot),
                    bank_account_id=recipient.bank_account_id if t.mode == "direct" else None,
                    metadata={"tandaId": t.id, "round": r.number, "memberId": c.member_id, "slot": payer.slot, "kind": "recordatorio"},
                )
            except PeyUnknownOutcome:
                # pudo haberse enviado: marcamos como enviado para no duplicar la push
                res = {}
                log("reminder_unknown_outcome", "warning", tanda=t.id, slot=payer.slot)
            except (PeyError, ValueError) as exc:
                log("reminder_failed", "warning", tanda=t.id, slot=payer.slot, peyStatus=getattr(exc, "status", None))
                continue  # la push no llega a todos los bancos; el QR sigue disponible
            c.last_reminder_at = self._now()
            self._update_contrib(c, last_reminder_at=c.last_reminder_at)
            self._event(t.id, "reminder_sent", round=r.number, slot=payer.slot)
            sent.append({"tanda": t.id, "slot": payer.slot, "codiId": pf.push_codi_id(res)})

    def _reconcile_contribution(self, tanda_id: str, round_no: int, c: Contribution) -> bool:
        """Busca por GET una transacción pagada del QR de la contribución y la aplica. Devuelve True si quedó pagada."""
        for qid in [c.qr_id, *reversed(c.past_qr_ids or [])]:
            if not qid:
                continue
            token = None
            for _ in range(RECONCILE_MAX_PAGES):
                page = self._need_pey().list_qr_transactions(qid, token) if token else self._need_pey().list_qr_transactions(qid)
                for tx in pf.tx_list(page):
                    if pf.tx_is_paid(tx):  # los items pueden venir PENDING: solo PAID cuenta
                        ev = {"type": "codi.qr.payment_received", "amount": tx.get("amount"), "transactionId": pf.tx_id(tx),
                              "datePaid": pf.tx_date_paid(tx),
                              "metadata": {"externalMetadata": {"tandaId": tanda_id, "round": str(round_no), "memberId": c.member_id}}}
                        if self._apply_payment(ev).get("status") in ("paid", "duplicate"):
                            return True
                token = pf.next_token(page)
                if not token:
                    break
        return False

    def reconcile_round(self, tanda_id: str, round_no: int) -> int:
        """Recupera pagos cuyo webhook se perdió: consulta transacciones de cada QR creado."""
        found = 0
        for c in self.repo.list_contributions(tanda_id, round_no):
            if c.status == CONTRIB_PAID or not c.qr_id:
                continue
            try:
                if self._reconcile_contribution(tanda_id, round_no, c):
                    found += 1
            except (PeyError, TandaError) as exc:
                log("reconcile_failed", "warning", tanda=tanda_id, round=round_no, error=getattr(exc, "code", None) or getattr(exc, "status", None))
        return found

    # ------------------------------------------------------------ vista pública
    def trust_score(self, tanda_id: str, member_id: str) -> Optional[float]:
        paid = on_time = 0
        for r in self.repo.list_rounds(tanda_id):
            c = self.repo.get_contribution(tanda_id, r.number, member_id)
            if c and c.status == CONTRIB_PAID:
                paid += 1
                on_time += 1 if c.paid_on_time else 0
        return round(on_time / paid, 2) if paid else None

    def public_ledger(self, tanda_id: str) -> dict:
        """Vista pública: sin teléfonos, sin CLABEs, nombres abreviados."""
        t = self._tanda(tanda_id)
        members = self.repo.list_members(tanda_id)
        names = {m.id: _mask_name(m.name) for m in members}
        slots = {m.id: m.slot for m in members}
        stats = {m.id: [0, 0] for m in members}  # [pagadas, a tiempo]
        rounds = []
        for r in self.repo.list_rounds(tanda_id):
            contribs = self.repo.list_contributions(tanda_id, r.number)
            paid = [c for c in contribs if c.status == CONTRIB_PAID]
            for c in paid:
                if c.member_id in stats:
                    stats[c.member_id][0] += 1
                    stats[c.member_id][1] += 1 if c.paid_on_time else 0
            rounds.append({
                "round": r.number, "status": r.status, "dueDate": r.due_date,
                "recipient": {"slot": slots[r.recipient_member_id], "name": names[r.recipient_member_id]},
                "potMxn": to_pesos(sum(c.expected_cents for c in contribs)),
                "collectedMxn": to_pesos(sum(c.paid_cents or 0 for c in paid)),
                "contributions": [
                    {"slot": slots[c.member_id], "name": names[c.member_id], "status": c.status,
                     "paidAt": c.paid_at, "onTime": c.paid_on_time, "trackingKey": c.tracking_key}
                    for c in sorted(contribs, key=lambda c: slots[c.member_id])],
            })
        return {
            "tanda": {"id": t.id, "name": t.name, "status": t.status, "mode": t.mode, "frequency": t.frequency,
                      "contributionMxn": to_pesos(t.contribution_cents), "maxMembers": t.max_members,
                      "currentRound": t.current_round, "startDate": t.start_date},
            "members": [{"slot": m.slot, "name": names[m.id], "accountStatus": m.bank_status,
                         "trustScore": round(stats[m.id][1] / stats[m.id][0], 2) if stats[m.id][0] else None}
                        for m in members],
            "rounds": rounds,
        }

    def public_events(self, tanda_id: str) -> list:
        self._tanda(tanda_id)
        return [{"ts": e.ts, "type": e.type, "data": {k: v for k, v in e.data.items() if k != "member"}}
                for e in self.repo.list_events(tanda_id)]
