"""Amarre pago ↔ QR con payableId (forma verificada contra Pey real el 7 dic 2026).

GET /transaction de un pago de QR trae payableType "API_CODI_QR" y payableId = id del QR; NO trae externalMetadata.
"""
from .conftest import SECRET, make_event
from .test_service import build


def _as_real_pey(fake, tx_id, qr_id):
    """Deja el tx del FakePey con la forma real de producción (sin externalMetadata en GET)."""
    fake.transactions[tx_id].update({"payableType": "API_CODI_QR", "payableId": qr_id, "paymentMethod": "CODI",
                                     "metadata": {"trackingKey": "TRK", "bankCode": 40012}})


def test_pago_del_qr_de_la_cuota_se_acredita(svc, fake):
    t, ms, _ = build(svc, fake)
    qr = svc.create_charge(t.id, 1, ms[1].id, generate_image=False)["qrId"]
    h, b = make_event(fake, tx_id="TXP1", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    _as_real_pey(fake, "TXP1", qr)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"


def test_tx_real_de_otro_qr_no_se_acredita(svc, fake):
    # webhook firmado (p.ej. whsec filtrado) que apunta a esta cuota con un tx pagado de OTRO QR
    t, ms, _ = build(svc, fake)
    svc.create_charge(t.id, 1, ms[1].id, generate_image=False)
    h, b = make_event(fake, tx_id="TXP2", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    _as_real_pey(fake, "TXP2", "qr-de-otra-persona")
    assert svc.handle_webhook(h, b, SECRET)["status"] == "not_confirmed"
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status != "paid"


def test_pagar_un_qr_anterior_de_la_misma_cuota_si_cuenta(svc, fake):
    # quien paga pidió el QR dos veces y pagó el primero: es legítimo
    t, ms, _ = build(svc, fake)
    viejo = svc.create_charge(t.id, 1, ms[1].id, generate_image=False)["qrId"]
    nuevo = svc.create_charge(t.id, 1, ms[1].id, generate_image=False)["qrId"]
    assert viejo != nuevo
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).past_qr_ids == [viejo]
    h, b = make_event(fake, tx_id="TXP3", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    _as_real_pey(fake, "TXP3", viejo)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"


def test_conciliacion_encuentra_pago_de_qr_anterior(svc, fake):
    t, ms, _ = build(svc, fake)
    viejo = svc.create_charge(t.id, 1, ms[1].id, generate_image=False)["qrId"]
    svc.create_charge(t.id, 1, ms[1].id, generate_image=False)
    tx = {"id": "TXP4", "status": "PAID", "amount": 100.0, "datePaid": 1, "payableType": "API_CODI_QR", "payableId": viejo}
    fake.transactions["TXP4"] = tx
    fake.qr_transactions[viejo] = [tx]  # el webhook se perdió
    assert svc.reconcile_round(t.id, 1) == 1
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).status == "paid"


def test_historial_de_qrs_tiene_tope(svc, fake):
    t, ms, _ = build(svc, fake)
    ids = [svc.create_charge(t.id, 1, ms[1].id, generate_image=False)["qrId"] for _ in range(13)]
    c = svc.repo.get_contribution(t.id, 1, ms[1].id)
    assert c.qr_id == ids[-1] and c.past_qr_ids == ids[-11:-1]
