"""Lógica de negocio de Tanda Clara (independiente de AWS).

Principios (ver docs/05 y docs/10):
  1. Nunca custodiamos dinero. Modo `direct`: cada cuota se cobra con CoDi (vía Pey) a la CLABE registrada de
     quien le toca recibir esa ronda (bankAccountId). Modo `collector`: todo a la cuenta de la API key.
  2. El webhook es una SEÑAL; la API de Pey (GET /transaction/{id}) es la fuente de verdad antes de marcar pagado.
  3. Idempotencia: webhook-id, transactionId y estado de la contribución.
  4. El ledger público nunca expone teléfono ni CLABE.
"""
from __future__ import annotations

import calendar
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

from . import webhooks
from .clabe import is_valid_clabe
from .models import (
    BANK_ACTIVE, BANK_ERROR, BANK_PENDING, BANK_PROCESSING, CONTRIB_MISMATCH, CONTRIB_PAID, CONTRIB_PENDING,
    FREQUENCIES, MODES, ROUND_CLOSED, ROUND_COLLECTING, ROUND_DISPUTED, ROUND_FUNDED, ROUND_PENDING,
    TANDA_ACTIVE, TANDA_COMPLETED, TANDA_OPEN, Contribution, Event, Member, Round, Tanda, to_cents, to_pesos,
)
from .pey_client import PeyClient, PeyError

MX_TZ = timezone(timedelta(hours=-6))  # México no usa horario de verano desde 2022
MIN_MEMBERS = 3
CHARGE_EXPIRATION_SECONDS = 3600  # QR de cuota: 1 h (regenerable). Vigencia máxima de Pey: sin verificar.
REMINDER_COOLDOWN_SECONDS = 24 * 3600


class TandaError(Exception):
    """Error de regla de negocio (HTTP 4xx)."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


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
    ):
        self.repo = repo
        self.pey = pey
        self.clock = clock
        self.new_id = id_factory
        self.verify_with_api = verify_with_api

    # ------------------------------------------------------------------ util
    def _now(self) -> int:
        return int(self.clock())

    def _event(self, tanda_id: str, type_: str, **data) -> None:
        self.repo.append_event(Event(tanda_id=tanda_id, ts=self._now(), type=type_, data=data))

    def _tanda(self, tanda_id: str) -> Tanda:
        t = self.repo.get_tanda(tanda_id)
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
        self, *, name: str, contribution_mxn, frequency: str, max_members: int, mode: str = "direct",
        recipient_pays_self: bool = False, grace_days: int = 2,
    ) -> Tanda:
        if frequency not in FREQUENCIES:
            raise TandaError("bad_frequency")
        if mode not in MODES:
            raise TandaError("bad_mode")
        if not (MIN_MEMBERS <= max_members <= 30):
            raise TandaError("bad_max_members", f"entre {MIN_MEMBERS} y 30 integrantes")
        cents = to_cents(contribution_mxn)
        if cents <= 0:
            raise TandaError("bad_amount")
        if not name.strip() or len(name) > 60:
            raise TandaError("bad_name")
        t = Tanda(
            id=self.new_id(), name=name.strip(), contribution_cents=cents, frequency=frequency, max_members=max_members,
            mode=mode, status=TANDA_OPEN, code3=100 + secrets.randbelow(900), created_at=self._now(),
            recipient_pays_self=recipient_pays_self, grace_days=grace_days,
        )
        self.repo.put_tanda(t)
        self._event(t.id, "tanda_created", name=t.name, mode=mode, max_members=max_members)
        return t

    def add_member(self, tanda_id: str, *, name: str, phone: str, clabe: Optional[str], consent: bool, slot: Optional[int] = None) -> Member:
        t = self._tanda(tanda_id)
        if t.status != TANDA_OPEN:
            raise TandaError("tanda_not_open", "Los lugares se bloquean al iniciar (evita lugares revendidos)")
        if not consent:
            raise TandaError("consent_required", "Se requiere consentimiento (aviso de privacidad y reglas)")
        if not (phone.isdigit() and len(phone) == 10):
            raise TandaError("bad_phone", "Celular de 10 dígitos")
        if not name.strip():
            raise TandaError("bad_name")
        members = self.repo.list_members(tanda_id)
        if len(members) >= t.max_members:
            raise TandaError("tanda_full")
        taken = {m.slot for m in members}
        if slot is None:
            slot = next(s for s in range(1, t.max_members + 1) if s not in taken)
        if slot in taken or not (1 <= slot <= t.max_members):
            raise TandaError("slot_taken")
        bank_id, bank_status, last4 = None, BANK_PENDING, ""
        if t.mode == "direct":
            if not clabe or not is_valid_clabe(clabe):
                raise TandaError("bad_clabe", "CLABE inválida (18 dígitos con dígito verificador)")
            last4 = clabe[-4:]
            try:
                res = self._need_pey().register_bank_account(
                    alias=f"{t.name[:30]}-{slot}", name=name.strip(), clabe=clabe, entity="PERSON")
            except PeyError as exc:
                raise TandaError("pey_bank_account_failed", f"{exc.type}: {exc.message}") from exc
            bank_id, bank_status = res["id"], res.get("codiStatus", BANK_PENDING)
        m = Member(
            id=self.new_id(), tanda_id=tanda_id, name=name.strip(), slot=slot, phone=phone, clabe_last4=last4,
            bank_account_id=bank_id, bank_status=bank_status, consent_at=self._now(), joined_at=self._now(),
        )
        self.repo.put_member(m)
        if not t.organizer_member_id:
            t.organizer_member_id = m.id
            self.repo.put_tanda(t)
        self._event(tanda_id, "member_joined", slot=slot, name=_mask_name(m.name), bank_status=bank_status)
        return m

    def sync_bank_accounts(self, tanda_id: Optional[str] = None) -> int:
        """Consulta a Pey las cuentas en PENDING/PROCESSING (el webhook bank.account.updated NO avisa de ERROR)."""
        updated = 0
        tandas = [self._tanda(tanda_id)] if tanda_id else self.repo.list_tandas((TANDA_OPEN, TANDA_ACTIVE))
        for t in tandas:
            for m in self.repo.list_members(t.id):
                if m.bank_account_id and m.bank_status in (BANK_PENDING, BANK_PROCESSING):
                    res = self._need_pey().get_bank_account(m.bank_account_id)
                    new = res.get("codiStatus", m.bank_status)
                    if new != m.bank_status:
                        m.bank_status = new
                        self.repo.put_member(m)
                        self._event(t.id, "bank_account_status", slot=m.slot, status=new)
                        updated += 1
        return updated

    def start_tanda(self, tanda_id: str, *, start_date: date, allow_pending_accounts: bool = False) -> Tanda:
        t = self._tanda(tanda_id)
        if t.status != TANDA_OPEN:
            raise TandaError("tanda_not_open")
        members = self.repo.list_members(tanda_id)
        if len(members) != t.max_members:
            raise TandaError("tanda_not_full", f"Faltan {t.max_members - len(members)} integrantes")
        if t.mode == "direct" and not allow_pending_accounts:
            not_ready = [m.slot for m in members if m.bank_status != BANK_ACTIVE]
            if not_ready:
                raise TandaError("accounts_not_active", f"CLABEs aún no activas en CoDi (lugares {not_ready}); registro Pey hasta 5 días hábiles")
        for i, m in enumerate(members):  # el orden de cobro es el slot (público y fijo desde el inicio)
            self.repo.put_round(Round(tanda_id, i + 1, m.id, due_date_for(start_date, t.frequency, i).isoformat()))
        t.status, t.start_date, t.current_round = TANDA_ACTIVE, start_date.isoformat(), 0
        self.repo.put_tanda(t)
        self._event(tanda_id, "tanda_started", start_date=t.start_date)
        self._open_round(t, 1)
        return self.repo.get_tanda(tanda_id)

    def _open_round(self, t: Tanda, number: int) -> None:
        r = self.repo.get_round(t.id, number)
        r.status, r.opened_at = ROUND_COLLECTING, self._now()
        self.repo.put_round(r)
        for m in self.repo.list_members(t.id):
            if m.id == r.recipient_member_id and not t.recipient_pays_self:
                continue
            if self.repo.get_contribution(t.id, number, m.id) is None:
                self.repo.put_contribution(Contribution(t.id, number, m.id, t.contribution_cents))
        t.current_round = number
        self.repo.put_tanda(t)
        self._event(t.id, "round_opened", round=number, due=r.due_date)

    # ----------------------------------------------------------------- cobros
    def create_charge(self, tanda_id: str, round_no: int, member_id: str, *, generate_image: bool = True) -> dict:
        """Crea el QR CoDi de la cuota de `member_id` hacia quien recibe la ronda."""
        t = self._tanda(tanda_id)
        r = self.repo.get_round(tanda_id, round_no)
        c = self.repo.get_contribution(tanda_id, round_no, member_id)
        if not r or not c:
            raise TandaError("contribution_not_found")
        if r.status != ROUND_COLLECTING:
            raise TandaError("round_not_collecting")
        if c.status == CONTRIB_PAID:
            raise TandaError("already_paid")
        payer = self.repo.get_member(tanda_id, member_id)
        recipient = self.repo.get_member(tanda_id, r.recipient_member_id)
        bank_id = None
        if t.mode == "direct":
            if recipient.bank_status != BANK_ACTIVE:
                raise TandaError("recipient_account_not_active", "La CLABE de quien recibe aún no está activa en CoDi")
            bank_id = recipient.bank_account_id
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
        except PeyError as exc:
            raise TandaError("pey_charge_failed", f"{exc.type}: {exc.message}") from exc
        c.qr_id, c.qr_created_at = res["id"], self._now()
        self.repo.put_contribution(c)
        self._event(tanda_id, "charge_created", round=round_no, slot=payer.slot)
        return {"qrId": res["id"], "qrString": res["qrString"], "qrImage": res.get("qrImage"),
                "amountMxn": to_pesos(c.expected_cents), "expiresInSeconds": CHARGE_EXPIRATION_SECONDS,
                "recipientSlot": recipient.slot, "numRef": self.num_ref(t, round_no, payer.slot)}

    # --------------------------------------------------------------- webhooks
    def handle_webhook(self, headers: dict, raw_body: bytes | str, secret: str, *, now: Optional[float] = None) -> dict:
        """Verifica firma, rutea el evento y devuelve un resumen. Lanza WebhookVerificationError si la firma falla."""
        parsed = webhooks.verify(secret, headers, raw_body, now=now)
        event, wid = parsed["event"], parsed["id"]
        etype = event.get("type", "")
        if etype in ("codi.qr.payment_received", "codi.pn.payment_received"):
            result = self._apply_payment(event)
        elif etype in ("bank.account.updated", "bank_account.updated"):
            result = {"status": "bank_account_event", "synced": self._sync_from_event(event)}
        else:
            result = {"status": "ignored", "type": etype}
        self.repo.claim_webhook(wid)  # contabilidad; la idempotencia real vive en tx/contribución
        result["webhookId"] = wid
        return result

    def _sync_from_event(self, event: dict) -> int:
        """Payload de bank.account.updated sin verificar: buscamos un id y consultamos la API; si no, sondeo general."""
        bank_id = event.get("bankAccountId") or event.get("id")
        n = 0
        if bank_id and self.pey:
            for t in [*self.repo.list_active_tandas()]:
                for m in self.repo.list_members(t.id):
                    if m.bank_account_id == bank_id:
                        res = self.pey.get_bank_account(bank_id)
                        m.bank_status = res.get("codiStatus", m.bank_status)
                        self.repo.put_member(m)
                        n += 1
        return n

    def _apply_payment(self, event: dict) -> dict:
        meta = event.get("metadata") or {}
        ext = meta.get("externalMetadata") or {}
        tid, rnd, mid = ext.get("tandaId"), ext.get("round"), ext.get("memberId")
        tx_id = event.get("transactionId")
        if not (tid and rnd and mid and tx_id):
            return {"status": "unmatched", "reason": "sin metadata de tanda"}
        try:
            rnd = int(rnd)
        except ValueError:
            return {"status": "unmatched", "reason": "ronda inválida"}
        c = self.repo.get_contribution(tid, rnd, mid)
        if not c:
            return {"status": "unmatched", "reason": "contribución no existe"}
        if c.status == CONTRIB_PAID:
            return {"status": "duplicate", "transactionId": tx_id}
        paid_cents = to_cents(event.get("amount", 0))
        if paid_cents != c.expected_cents:
            c.status, c.paid_cents, c.transaction_id = CONTRIB_MISMATCH, paid_cents, tx_id
            self.repo.put_contribution(c)
            self._event(tid, "payment_mismatch", round=rnd, expected=c.expected_cents, got=paid_cents)
            return {"status": "mismatch", "expected": c.expected_cents, "got": paid_cents}
        if self.verify_with_api and self.pey is not None:
            try:
                tx = self.pey.get_transaction(tx_id)
            except PeyError as exc:
                raise TandaError("pey_verify_failed", f"{exc.type}") from exc  # -> 500 para que Pey reintente
            if tx.get("status") != "PAID" or to_cents(tx.get("amount", 0)) != c.expected_cents:
                return {"status": "not_confirmed", "transactionId": tx_id}
        key = f"{tid}/{rnd}/{mid}"
        if not self.repo.claim_transaction(tx_id, key) and self.repo.get_tx_key(tx_id) != key:
            return {"status": "duplicate_other", "transactionId": tx_id}
        paid_at = int(event.get("datePaid") or self._now())
        c.status, c.transaction_id, c.paid_at, c.paid_cents = CONTRIB_PAID, tx_id, paid_at, paid_cents
        c.tracking_key = str(meta.get("trackingKey", "")) or None
        c.paid_on_time = paid_at <= self._deadline_ts(self.repo.get_round(tid, rnd), self._tanda(tid))
        self.repo.put_contribution(c)
        self._event(tid, "contribution_paid", round=rnd, member=mid, on_time=c.paid_on_time, tracking=c.tracking_key)
        self._maybe_fund_round(tid, rnd)
        return {"status": "paid", "transactionId": tx_id, "round": rnd}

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
            self.repo.put_round(r)
            self._event(tid, "round_funded", round=rnd)

    # ------------------------------------------------------- cierre de ronda
    def confirm_receipt(self, tanda_id: str, round_no: int, member_id: str) -> Round:
        """Quien recibe confirma que el dinero llegó. Cierra la ronda y abre la siguiente."""
        t = self._tanda(tanda_id)
        r = self.repo.get_round(tanda_id, round_no)
        if not r:
            raise TandaError("round_not_found")
        if member_id != r.recipient_member_id:
            raise TandaError("not_recipient")
        if r.status != ROUND_FUNDED:
            raise TandaError("round_not_funded")
        r.status, r.closed_at = ROUND_CLOSED, self._now()
        self.repo.put_round(r)
        self._event(tanda_id, "round_closed", round=round_no)
        if round_no >= t.max_members:
            t.status = TANDA_COMPLETED
            self.repo.put_tanda(t)
            self._event(tanda_id, "tanda_completed")
        else:
            self._open_round(t, round_no + 1)
        return r

    def dispute_round(self, tanda_id: str, round_no: int, member_id: str, note: str) -> Round:
        r = self.repo.get_round(tanda_id, round_no)
        if not r:
            raise TandaError("round_not_found")
        if member_id != r.recipient_member_id:
            raise TandaError("not_recipient")
        r.status, r.dispute_note = ROUND_DISPUTED, note[:300]
        self.repo.put_round(r)
        self._event(tanda_id, "round_disputed", round=round_no)
        return r

    # --------------------------------------------- recordatorios y conciliación
    def run_reminders(self, *, today: Optional[date] = None) -> list:
        """Push CoDi (una vez cada 24 h) a quien no ha pagado y la ronda vence en <= 1 día o ya venció."""
        today = today or datetime.fromtimestamp(self._now(), MX_TZ).date()
        sent = []
        for t in self.repo.list_active_tandas():
            r = self.repo.get_round(t.id, t.current_round)
            if not r or r.status != ROUND_COLLECTING:
                continue
            if date.fromisoformat(r.due_date) - today > timedelta(days=1):
                continue
            recipient = self.repo.get_member(t.id, r.recipient_member_id)
            for c in self.repo.list_contributions(t.id, r.number):
                if c.status == CONTRIB_PAID:
                    continue
                if c.last_reminder_at and self._now() - c.last_reminder_at < REMINDER_COOLDOWN_SECONDS:
                    continue
                payer = self.repo.get_member(t.id, c.member_id)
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
                except PeyError:
                    continue  # la push no llega a todos los bancos; el QR sigue disponible
                c.last_reminder_at = self._now()
                self.repo.put_contribution(c)
                self._event(t.id, "reminder_sent", round=r.number, slot=payer.slot)
                sent.append({"tanda": t.id, "slot": payer.slot, "codiId": res.get("codiId")})
        return sent

    def reconcile_round(self, tanda_id: str, round_no: int) -> int:
        """Recupera pagos cuyo webhook se perdió: consulta transacciones de cada QR creado."""
        found = 0
        for c in self.repo.list_contributions(tanda_id, round_no):
            if c.status == CONTRIB_PAID or not c.qr_id:
                continue
            page = self._need_pey().list_qr_transactions(c.qr_id)
            for tx in page.get("transactions", page.get("items", [])) or []:
                if str(tx.get("status", "PAID")).upper() == "PAID":
                    ev = {"type": "codi.qr.payment_received", "amount": tx.get("amount"), "transactionId": tx.get("id") or tx.get("transactionId"),
                          "datePaid": tx.get("datePaid"), "metadata": {"externalMetadata": {"tandaId": tanda_id, "round": str(round_no), "memberId": c.member_id}}}
                    if self._apply_payment(ev).get("status") == "paid":
                        found += 1
                        break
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
        rounds = []
        for r in self.repo.list_rounds(tanda_id):
            contribs = self.repo.list_contributions(tanda_id, r.number)
            paid = [c for c in contribs if c.status == CONTRIB_PAID]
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
                         "trustScore": self.trust_score(tanda_id, m.id)} for m in members],
            "rounds": rounds,
        }

    def public_events(self, tanda_id: str) -> list:
        return [{"ts": e.ts, "type": e.type, "data": e.data} for e in self.repo.list_events(tanda_id)]
