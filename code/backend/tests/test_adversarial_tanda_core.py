"""Revisión adversaria del backend de tandas (dic 2026): carreras al unirse, escrituras viejas que pisan datos,
dígitos Unicode, PII en nombres públicos y códigos HTTP en rutas de error.

Corren en memoria y en DynamoDB (moto) vía el fixture `repo`. Cada prueba falló antes de su corrección.
"""
import itertools
import json
import time
from datetime import date, datetime, timedelta

import pytest

from handlers import api, webhook, wiring
from tanda_core import security, validation as v
from tanda_core.clabe import is_valid_clabe
from tanda_core.pey_client import PeyError
from tanda_core.service import MX_TZ, TandaError

from .conftest import SECRET, clabe_n, make_event
from .test_service import build

APP = "app-secret-adversarial-tanda-0123456789"
FULLWIDTH = str.maketrans("0123456789", "０１２３４５６７８９")
ARABIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


@pytest.fixture
def wired(svc, fake):
    wiring.set_service(svc, {"PEY_API_KEY": "k", "PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    yield svc
    wiring.set_service(None, None)


def http(method, path, body=None, headers=None):
    ev = {"httpMethod": method, "path": path, "headers": headers or {},
          "body": json.dumps(body) if body is not None else None,
          "requestContext": {"identity": {"sourceIp": "201.1.1.1"}, "requestId": "adv"}}
    r = api.lambda_handler(ev)
    return r["statusCode"], json.loads(r["body"])


def new_tanda(svc, n=3):
    return svc.create_tanda(name="Tanda Carrera", contribution_mxn=100, frequency="weekly", max_members=n)


def join(svc, t, i, **kw):
    args = dict(name=f"Persona {i} Prueba", phone=f"55000000{i:02d}", clabe=clabe_n(i), consent=True)
    args.update(kw)
    return svc.add_member(t.id, **args)


# ------------------------------------------------------------- dígitos Unicode
def test_token_con_digitos_unicode_da_401_y_no_500(wired, fake):
    t = new_tanda(wired)
    m = join(wired, t, 1)
    assert security.check_member_token(APP, t.id, m.id, "v1.².0.abcd", now=1, current_gen=0).reason == "malformed"
    for tok in ("v1.².0.abcd", "v1.١٧٠٠٠٠٠٠٠٠.0.ab", "v1.9999999999.³.ab"):
        status, body = http("POST", f"/tandas/{t.id}/start", {"startDate": "2026-12-20"},
                            {"x-member-id": m.id, "x-member-token": tok})
        assert status == 401 and body["error"] == "unauthorized"


def test_celular_con_digitos_de_ancho_completo_no_evita_duplicado(svc, fake):
    t = new_tanda(svc)
    join(svc, t, 1, phone="5512345678")
    with pytest.raises(TandaError) as e:
        join(svc, t, 2, phone="5512345678".translate(FULLWIDTH))
    assert e.value.code == "phone_already_joined"
    assert v.phone("٥٥١٢٣٤٥٦٧٨") == "5512345678"


def test_clabe_con_digitos_arabigos_se_normaliza_a_ascii(svc, fake):
    t = new_tanda(svc)
    join(svc, t, 1, clabe=clabe_n(7).translate(ARABIC))
    sent = [c for c in fake.calls if c[0] == "register"][-1][2]
    assert sent == clabe_n(7) and sent.isascii()
    assert is_valid_clabe("²" * 18) is False  # antes: ValueError dentro de int()


# ------------------------------------------------------------- PII en nombres
@pytest.mark.parametrize("name", ["5512345678 Juan", "Juan 55 1234 5678", "Ana ５５１２３４５６７８"])
def test_nombre_publico_no_puede_cargar_un_celular(svc, fake, name):
    t = new_tanda(svc)
    with pytest.raises(TandaError) as e:
        join(svc, t, 1, name=name)
    assert e.value.code == "bad_name"


def test_nombre_de_tanda_no_puede_cargar_una_clabe(svc):
    with pytest.raises(TandaError) as e:
        svc.create_tanda(name="Tanda 012180015826225713", contribution_mxn=100, frequency="weekly", max_members=3)
    assert e.value.code == "bad_name"
    assert svc.create_tanda(name="Tanda 2026 oficina 3", contribution_mxn=100, frequency="weekly", max_members=3)
    assert v.person_name("Luis Segundo 2") == "Luis Segundo 2"


# ------------------------------------------------------------- carreras al unirse
def _during_register(fake, fn):
    """Ejecuta `fn` (otra petición) mientras la primera espera la respuesta de Pey a POST /bank-account."""
    orig, fired = fake.register_bank_account, []

    def reg(*a, **k):
        if not fired:
            fired.append(1)
            fn()
        return orig(*a, **k)
    fake.register_bank_account = reg


def test_dos_unirse_simultaneos_no_pasan_del_cupo(svc, fake):
    t = new_tanda(svc)
    join(svc, t, 1)
    join(svc, t, 2)
    errs = []

    def rival():  # el 4 intenta el último lugar mientras el 3 (que ya lo reservó) espera a Pey
        try:
            join(svc, t, 4)
        except TandaError as exc:
            errs.append(exc.code)
    _during_register(fake, rival)
    join(svc, t, 3)
    assert errs == ["tanda_full"]  # antes: los dos entraban (4 integrantes, dos en el lugar 3)
    ms = svc.repo.list_members(t.id)
    assert len(ms) == 3 and sorted(m.slot for m in ms) == [1, 2, 3]
    fake.bank_status = "ACTIVE"
    svc.sync_bank_accounts(t.id)
    assert svc.start_tanda(t.id, start_date=date(2026, 12, 20)).status == "active"  # antes: tanda_not_full para siempre


def test_mismo_lugar_y_mismo_celular_en_paralelo(svc, fake):
    t = new_tanda(svc, 4)
    errs = []

    def rival():
        try:
            join(svc, t, 9, slot=2)
        except TandaError as exc:
            errs.append(exc.code)
    _during_register(fake, rival)
    join(svc, t, 1, slot=2)
    assert errs == ["slot_taken"]
    _during_register(fake, lambda: errs.append(pytest.raises(TandaError, join, svc, t, 3, phone="5598765432").value.code))
    join(svc, t, 2, phone="5598765432")
    assert errs[-1] == "phone_already_joined"
    assert [m.slot for m in svc.repo.list_members(t.id)] == [1, 2]


def test_reserva_se_libera_si_pey_rechaza_la_cuenta(svc, fake):
    t = new_tanda(svc)
    orig = fake.register_bank_account

    def rej(*a, **k):
        raise PeyError(400, "INVALID_CLABE")
    fake.register_bank_account = rej
    with pytest.raises(TandaError):
        join(svc, t, 1, slot=1)
    fake.register_bank_account = orig
    assert join(svc, t, 1, slot=1).slot == 1  # mismo lugar y celular: la reserva fallida no lo bloquea


def test_reserva_huerfana_se_retoma_tras_un_rato(svc, fake):
    t = new_tanda(svc)
    now = [1_800_000_000]
    svc.clock = lambda: now[0]
    assert svc.repo.claim(t.id, "SLOT#001", "lambda-muerto", now[0])  # el Lambda murió esperando a Pey
    with pytest.raises(TandaError) as e:
        join(svc, t, 1, slot=1)
    assert e.value.code == "slot_taken"
    now[0] += svc.JOIN_CLAIM_STALE_SECONDS + 1
    assert join(svc, t, 1, slot=1).slot == 1


def test_unirse_lento_no_regresa_a_open_una_tanda_iniciada(svc, fake):
    t = new_tanda(svc)
    others = {}

    def otros_se_unen():
        others["b"] = join(svc, t, 2)
        others["c"] = join(svc, t, 3)
    _during_register(fake, otros_se_unen)
    put_member = svc.repo.put_member

    def put_and_start(m):  # otro Lambda inicia la tanda justo cuando el lento guarda su integrante
        put_member(m)
        if m.slot == 1:
            fake.bank_status = "ACTIVE"
            svc.sync_bank_accounts(t.id)
            svc.start_tanda(t.id, start_date=date(2026, 12, 20))
    svc.repo.put_member = put_and_start
    join(svc, t, 1, slot=1)
    cur = svc.repo.get_tanda(t.id)
    assert cur.status == "active" and cur.current_round == 1
    assert cur.organizer_member_id == others["b"].id


# ------------------------------------------------------------- escrituras viejas
def test_sync_de_clabe_concurrente_no_revive_un_token_rotado(wired, fake):
    t = new_tanda(wired)
    m = join(wired, t, 1)
    old = wired.issue_member_token(t.id, m.id, APP)["memberToken"]
    new = {}
    orig = fake.get_bank_account

    def get_bank(bid):
        new.update(wired.rotate_member_token(t.id, m.id, APP))  # rota mientras el job espera a Pey
        return orig(bid)
    fake.get_bank_account = get_bank
    fake.bank_status = "ACTIVE"
    wired.sync_bank_accounts(t.id)
    cur = wired.repo.get_member(t.id, m.id)
    assert cur.bank_status == "ACTIVE" and cur.token_gen == 1
    with pytest.raises(TandaError):
        wired.authenticate_member(t.id, m.id, old, APP)
    assert wired.authenticate_member(t.id, m.id, new["memberToken"], APP).id == m.id


def test_recordatorio_lento_no_borra_el_qr_recien_creado(svc, fake):
    from .test_payable import _as_real_pey
    today = datetime.fromtimestamp(time.time(), MX_TZ).date()
    t, ms, _ = build(svc, fake, start=today)
    orig, qr = fake.create_push, {}

    def slow_push(*a, **k):
        if k["metadata"]["memberId"] == ms[1].id and not qr:
            qr["id"] = svc.create_charge(t.id, 1, ms[1].id, generate_image=False)["qrId"]
        return orig(*a, **k)
    fake.create_push = slow_push
    assert svc.run_reminders(today=today)
    assert svc.repo.get_contribution(t.id, 1, ms[1].id).qr_id == qr["id"]
    h, b = make_event(fake, tx_id="TXADV1", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    _as_real_pey(fake, "TXADV1", qr["id"])
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"  # antes: not_confirmed (pago real perdido)


def test_dos_cobros_simultaneos_conservan_ambos_qr(svc, fake):
    t, ms, _ = build(svc, fake)
    orig, inner = fake.create_qr, {}

    def qr(amount, **kw):
        res = orig(amount, **kw)
        if not inner:
            inner["id"] = "pending"
            inner["id"] = svc.create_charge(t.id, 1, ms[1].id, generate_image=False)["qrId"]
        return res
    fake.create_qr = qr
    outer = svc.create_charge(t.id, 1, ms[1].id, generate_image=False)["qrId"]
    c = svc.repo.get_contribution(t.id, 1, ms[1].id)
    assert {outer, inner["id"]} <= {c.qr_id, *c.past_qr_ids}


# ------------------------------------------------------------- recordatorios
def test_recordatorio_no_duplica_una_push_que_la_persona_acaba_de_pedir(svc, fake):
    today = datetime.fromtimestamp(time.time(), MX_TZ).date()
    t, ms, _ = build(svc, fake, start=today)
    svc.send_push(t.id, 1, ms[1].id)
    sent = svc.run_reminders(today=today)
    assert [s["slot"] for s in sent] == [ms[2].slot]
    assert sum(1 for c in fake.calls if c[0] == "push" and c[2] == ms[1].phone) == 1


def test_una_tanda_rota_no_frena_los_recordatorios_de_las_demas(svc, fake):
    today = datetime.fromtimestamp(time.time(), MX_TZ).date()
    t1, _, _ = build(svc, fake, start=today)
    t2 = svc.create_tanda(name="Tanda Dos", contribution_mxn=50, frequency="weekly", max_members=3)
    for i in range(3):
        svc.add_member(t2.id, name=f"Otra {i} Gente", phone=f"55777777{i:02d}", clabe=clabe_n(50 + i), consent=True)
    svc.sync_bank_accounts(t2.id)
    svc.start_tanda(t2.id, start_date=today)
    get_round = svc.repo.get_round
    svc.repo.get_round = lambda tid, n: (_ for _ in ()).throw(RuntimeError("item corrupto")) if tid == t1.id else get_round(tid, n)
    sent = svc.run_reminders(today=today)
    assert {s["tanda"] for s in sent} == {t2.id}


# ------------------------------------------------------------- errores / webhooks
def test_cobrar_con_pey_caido_al_conciliar_da_503_no_400(wired, fake):
    t, ms, _ = build(wired, fake)
    tok = wired.issue_member_token(t.id, ms[1].id, APP)["memberToken"]
    hdr = {"x-member-id": ms[1].id, "x-member-token": tok}
    assert http("POST", f"/tandas/{t.id}/rounds/1/charge", None, hdr)[0] == 200
    fake.transactions["TXV"] = {"id": "TXV", "status": "PAID", "amount": 100.0}
    qid = wired.repo.get_contribution(t.id, 1, ms[1].id).qr_id
    fake.qr_transactions[qid] = [{"id": "TXV", "status": "PAID", "amount": 100.0}]
    fake.fail_get_tx = True
    status, body = http("POST", f"/tandas/{t.id}/rounds/1/charge", None, hdr)
    assert status == 503 and body["error"] == "pey_verify_failed" and body["retryAfterSeconds"] > 0


def test_fecha_de_pago_la_dicta_la_api_no_el_webhook(svc, fake):
    t, ms, _ = build(svc, fake, start=date(2026, 12, 1))
    late = int(datetime(2026, 12, 20, tzinfo=MX_TZ).timestamp())
    h, b = make_event(fake, tx_id="TXD", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id,
                      date_paid=int(datetime(2026, 12, 1, tzinfo=MX_TZ).timestamp()))
    fake.transactions["TXD"]["datePaid"] = late  # el webhook dice "a tiempo"; Pey dice que fue tarde
    assert svc.handle_webhook(h, b, SECRET)["status"] == "paid"
    c = svc.repo.get_contribution(t.id, 1, ms[1].id)
    assert c.paid_at == late and c.paid_on_time is False


def test_webhook_con_texto_no_utf8_da_400(wired):
    r = webhook.lambda_handler({"headers": {}, "body": "\udcff"})
    assert r["statusCode"] == 400


def test_webhook_con_tx_id_de_puntos_no_da_500(svc, fake):
    from tanda_core.pey_client import _path_id
    t, ms, _ = build(svc, fake)
    orig = fake.get_transaction
    fake.get_transaction = lambda tx_id: (_path_id(tx_id), orig(tx_id))[1]  # como el cliente real
    h, b = make_event(fake, tx_id="..", amount=100.0, tanda_id=t.id, rnd=1, member_id=ms[1].id)
    assert svc.handle_webhook(h, b, SECRET)["status"] == "not_confirmed"
