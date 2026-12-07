from datetime import date

import pytest

from tanda_core.service import TandaError
from tanda_core.webhooks import WebhookVerificationError
from .conftest import SECRET, clabe_n, make_event

PHONES = ["5511111111", "5522222222", "5533333333"]


def build(svc, fake, mode="direct", start=date(2026, 12, 20), activate=True):
    t = svc.create_tanda(name="Tanda Prueba", contribution_mxn=100, frequency="weekly", max_members=3, mode=mode)
    ms = []
    for i in range(3):
        ms.append(svc.add_member(t.id, name=f"Persona {i} Apellido", phone=PHONES[i],
                                 clabe=clabe_n(i) if mode == "direct" else None, consent=True))
    if activate:
        fake.bank_status = "ACTIVE"
        svc.sync_bank_accounts(t.id)
    return t, ms, svc.start_tanda(t.id, start_date=start, allow_pending_accounts=(mode != "direct"))


def pay(svc, fake, t, rnd, m, n):
    h, b = make_event(fake, tx_id=f"TX{n}", amount=100.0, tanda_id=t.id, rnd=rnd, member_id=m.id, tracking=f"TRK{n}")
    return svc.handle_webhook(h, b, SECRET)


def test_full_flow_direct(svc, fake):
    t, ms, started = build(svc, fake)
    assert started.status == "active" or started.current_round == 1
    # el receptor de la ronda 1 es el slot 1: su cuenta recibe el QR
    ch = svc.create_charge(t.id, 1, ms[1].id)
    qr_call = [c for c in fake.calls if c[0] == "qr"][-1]
    assert qr_call[2]["bank_account_id"] == ms[0].bank_account_id
    assert qr_call[2]["metadata"]["round"] == 1 and len(ch["numRef"]) == 7
    # pagos
    assert pay(svc, fake, t, 1, ms[1], 1)["status"] == "paid"
    assert svc.public_ledger(t.id)["rounds"][0]["status"] == "collecting"
    assert pay(svc, fake, t, 1, ms[2], 2)["status"] == "paid"
    assert svc.public_ledger(t.id)["rounds"][0]["status"] == "funded"
    # solo el receptor confirma
    with pytest.raises(TandaError) as e:
        svc.confirm_receipt(t.id, 1, ms[1].id)
    assert e.value.code == "not_recipient"
    svc.confirm_receipt(t.id, 1, ms[0].id)
    assert svc.repo.get_tanda(t.id).current_round == 2
    # rondas 2 y 3 hasta completar
    for rnd, (rec, payers) in {2: (1, (0, 2)), 3: (2, (0, 1))}.items():
        for k, p in enumerate(payers):
            pay(svc, fake, t, rnd, ms[p], 10 * rnd + k)
        svc.confirm_receipt(t.id, rnd, ms[rec].id)
    assert svc.repo.get_tanda(t.id).status == "completed"
    assert svc.trust_score(t.id, ms[1].id) == 1.0


def test_webhook_idempotent_and_replay(svc, fake):
    t, ms, _ = build(svc, fake)
    h, b = make_event(fake, tx_id="TXA", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"
    assert svc.handle_webhook(h, b, SECRET)["status"] == "duplicate"
    assert len(svc.public_events(t.id)) and sum(e["type"] == "contribution_paid" for e in svc.public_events(t.id)) == 1


def test_bad_signature_and_unverified_by_api(svc, fake):
    t, ms, _ = build(svc, fake)
    h, b = make_event(fake, tx_id="TXB", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    with pytest.raises(WebhookVerificationError):
        svc.handle_webhook(h, b.replace("100.0", "1.0"), SECRET)
    # evento firmado pero la API dice PENDING -> no se acredita
    h, b = make_event(fake, tx_id="TXC", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id, paid=False)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "not_confirmed"
    # la API caída -> error para que Pey reintente
    fake.fail_get_tx = True
    h, b = make_event(fake, tx_id="TXD", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    fake.fail_get_tx = True
    with pytest.raises(TandaError):
        svc.handle_webhook(h, b, SECRET)
    fake.fail_get_tx = False
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"  # el reintento sí procesa


def test_mismatch_and_unmatched(svc, fake):
    t, ms, _ = build(svc, fake)
    h, b = make_event(fake, tx_id="TXM", amount=50.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "mismatch"
    h, b = make_event(fake, tx_id="TXU", amount=100.0, tanda_id="noexiste", rnd=1, member_id="x")
    assert svc.handle_webhook(h, b, SECRET)["status"] == "unmatched"
    h, b = make_event(fake, tx_id="TXI", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id, etype="otro.evento")
    assert svc.handle_webhook(h, b, SECRET)["status"] == "ignored"


def test_same_tx_cannot_pay_two_contributions(svc, fake):
    t, ms, _ = build(svc, fake)
    pay(svc, fake, t, 1, ms[1], 1)
    h, b = make_event(fake, tx_id="TX1", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[2].id)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "duplicate_other"


def test_rules_guard_members_and_start(svc, fake):
    t = svc.create_tanda(name="Tanda X", contribution_mxn=10, frequency="monthly", max_members=3)
    with pytest.raises(TandaError) as e:
        svc.add_member(t.id, name="Ana", phone="5511111111", clabe=clabe_n(1), consent=False)
    assert e.value.code == "consent_required"
    with pytest.raises(TandaError) as e:
        svc.add_member(t.id, name="Ana", phone="5511111111", clabe="012180015826225714", consent=True)
    assert e.value.code == "bad_clabe"
    with pytest.raises(TandaError) as e:
        svc.add_member(t.id, name="Ana", phone="123", clabe=clabe_n(1), consent=True)
    assert e.value.code == "bad_phone"
    for i in range(3):
        svc.add_member(t.id, name=f"P{i}", phone=PHONES[i], clabe=clabe_n(i), consent=True)
    with pytest.raises(TandaError) as e:
        svc.add_member(t.id, name="Zoe", phone="5544444444", clabe=clabe_n(9), consent=True)
    assert e.value.code == "tanda_full"
    with pytest.raises(TandaError) as e:  # CLABEs aún PENDING
        svc.start_tanda(t.id, start_date=date(2026, 12, 20))
    assert e.value.code == "accounts_not_active"


def test_collector_mode_has_no_bank_account_id(svc, fake):
    t, ms, _ = build(svc, fake, mode="collector", activate=False)
    svc.create_charge(t.id, 1, ms[1].id)
    qr_call = [c for c in fake.calls if c[0] == "qr"][-1]
    assert qr_call[2]["bank_account_id"] is None
    assert not any(c[0] == "register" for c in fake.calls)


def test_reminders_once_per_day_and_reconcile(svc, fake):
    t, ms, _ = build(svc, fake, start=date(2026, 12, 20))
    sent = svc.run_reminders(today=date(2026, 12, 19))
    assert {s["slot"] for s in sent} == {2, 3}
    assert svc.run_reminders(today=date(2026, 12, 19)) == []  # cooldown 24 h
    # webhook perdido: recuperar por consulta de transacciones del QR
    c = svc.create_charge(t.id, 1, ms[1].id)
    fake.transactions["TXR"] = {"id": "TXR", "status": "PAID", "amount": 100.0, "datePaid": 1}
    fake.qr_transactions[c["qrId"]] = [{"id": "TXR", "status": "PAID", "amount": 100.0, "datePaid": 1}]
    assert svc.reconcile_round(t.id, 1) == 1


def test_public_ledger_hides_pii(svc, fake):
    t, ms, _ = build(svc, fake)
    import json
    blob = json.dumps(svc.public_ledger(t.id)) + json.dumps(svc.public_events(t.id))
    for m in ms:
        assert m.phone not in blob
    for i in range(3):
        assert clabe_n(i) not in blob
    assert "Persona 0 Apellido" not in blob and "Persona A." in blob
