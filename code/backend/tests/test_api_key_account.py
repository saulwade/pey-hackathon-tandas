"""CLABE ya ACTIVA y conectada a la API key en portal.pey.mx: no se re-registra (Pey la dejaría PENDING días)
y su cobro sale sin bankAccountId, que Pey liquida en esa misma cuenta."""
import itertools
from datetime import date

from tanda_core.service import TandaService
from .conftest import clabe_n
from .test_service import PHONES

KEY_CLABE = clabe_n(77)


def _svc(repo, fake, clabes=(KEY_CLABE,)):
    ids = (f"id{i:04d}" for i in itertools.count(1))
    return TandaService(repo, fake, id_factory=lambda: next(ids), api_key_account_clabes=clabes)


def _tanda(svc, first_clabe):
    t = svc.create_tanda(name="Tanda Demo", contribution_mxn=1, frequency="weekly", max_members=3)
    ms = [svc.add_member(t.id, name=f"Persona {i} Apellido", phone=PHONES[i],
                         clabe=first_clabe if i == 0 else clabe_n(i), consent=True) for i in range(3)]
    return t, ms


def test_quien_recibe_con_cuenta_de_la_api_key_queda_activo_sin_registro(repo, fake):
    svc = _svc(repo, fake)
    t, ms = _tanda(svc, KEY_CLABE)
    regs = [c for c in fake.calls if c[0] == "register"]
    assert [c[2] for c in regs] == [clabe_n(1), clabe_n(2)]  # la de la API key no se registra
    assert ms[0].bank_status == "ACTIVE" and ms[0].bank_account_id is None
    assert ms[1].bank_status == "PENDING"
    # arranca con las demás pendientes y la ronda 1 (recibe el lugar 1) sí se puede cobrar
    svc.start_tanda(t.id, start_date=date(2026, 12, 20), allow_pending_accounts=True)
    svc.create_charge(t.id, 1, ms[1].id, generate_image=False)
    qr = [c for c in fake.calls if c[0] == "qr"][-1]
    assert qr[2]["bank_account_id"] is None
    # el libro público no muestra la CLABE
    assert KEY_CLABE not in str(svc.public_ledger(t.id))


def test_sin_configurar_se_registra_como_cualquier_clabe(repo, fake):
    svc = _svc(repo, fake, clabes=())
    t, ms = _tanda(svc, KEY_CLABE)
    assert ("register", "Tanda Demo-1", KEY_CLABE) in fake.calls
    assert ms[0].bank_status == "PENDING" and ms[0].bank_account_id


def test_valores_invalidos_se_ignoran(repo, fake):
    svc = _svc(repo, fake, clabes=("123", None, "x" * 18, KEY_CLABE))
    assert svc.api_key_account_clabes == frozenset({KEY_CLABE})
