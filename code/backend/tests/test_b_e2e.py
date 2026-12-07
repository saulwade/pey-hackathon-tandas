"""Punta a punta con 12 integrantes por la API HTTP + webhooks firmados (memoria y DynamoDB/moto)."""
import itertools
import json
from datetime import date, datetime, timedelta

import pytest

from handlers import api, webhook, wiring
from tanda_core.service import MX_TZ, TandaService
from .conftest import SECRET, clabe_n, make_event

APP = "app-secret-e2e"
N = 12
START = date(2026, 12, 14)
CLOCK0 = int(datetime(2026, 12, 10, 12, tzinfo=MX_TZ).timestamp())
LATE = {(3, 12), (5, 12), (7, 4)}  # (ronda, slot) que pagan tarde


@pytest.fixture
def env(repo, fake):
    ids = (f"m{i:04d}" for i in itertools.count(1))
    now = {"t": CLOCK0}
    svc = TandaService(repo, fake, clock=lambda: now["t"], id_factory=lambda: next(ids))
    svc.now = now  # el test avanza el reloj una semana por ronda
    wiring.set_service(svc, {"PEY_API_KEY": "k", "PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    yield svc
    wiring.set_service(None, None)


def call(method, path, body=None, headers=None):
    r = api.lambda_handler({"httpMethod": method, "path": path, "headers": headers or {},
                            "body": json.dumps(body) if body is not None else None,
                            "requestContext": {"identity": {"sourceIp": "201.0.0.1"}}})
    return r["statusCode"], json.loads(r["body"])


def ts(d: date, days: int = 0) -> int:
    return int(datetime(d.year, d.month, d.day, 12, tzinfo=MX_TZ).timestamp()) + days * 86400


def test_twelve_members_twelve_rounds(env, fake):
    svc = env
    st, body = call("POST", "/tandas", {"name": "Tanda de la Cuadra", "contributionMxn": 500, "frequency": "weekly",
                                         "maxMembers": N, "mode": "direct"})
    assert st == 201
    tid = body["id"]
    phones = [f"55{n:08d}" for n in range(10_000_001, 10_000_001 + N)]
    names = [f"Integrante{i} Apellido{i}" for i in range(1, N + 1)]
    members = []
    for i in range(N):
        st, m = call("POST", f"/tandas/{tid}/members", {"name": names[i], "phone": phones[i], "clabe": clabe_n(100 + i), "consent": True})
        assert st == 201 and m["slot"] == i + 1, m
        members.append(m)
    assert call("POST", f"/tandas/{tid}/members", {"name": "Extra Persona", "phone": "5599999999", "clabe": clabe_n(999), "consent": True})[1]["error"] == "tanda_full"
    auth = {m["slot"]: {"x-member-id": m["memberId"], "x-member-token": m["memberToken"]} for m in members}
    # CLABEs aún PENDING -> no se puede iniciar
    assert call("POST", f"/tandas/{tid}/start", {"startDate": START.isoformat()}, auth[1])[1]["error"] == "accounts_not_active"
    fake.bank_status = "ACTIVE"
    assert svc.sync_bank_accounts(tid) == N
    st, body = call("POST", f"/tandas/{tid}/start", {"startDate": START.isoformat()}, auth[1])
    assert st == 200 and body == {"status": "active", "currentRound": 1}

    by_slot = {m["slot"]: m["memberId"] for m in members}
    tx = itertools.count(1)
    for rnd in range(1, N + 1):
        recipient = rnd  # el orden de cobro es el slot
        due = START + timedelta(days=7 * (rnd - 1))
        svc.now["t"] = ts(due, -1)  # pasa el tiempo (84 días en total: los tokens de 90 días siguen vigentes)
        # un pagador genera su QR (va a la CLABE del receptor)
        payer0 = 1 if recipient != 1 else 2
        st, qr = call("POST", f"/tandas/{tid}/rounds/{rnd}/charge", None, auth[payer0])
        assert st == 200 and qr["recipientSlot"] == recipient and qr["amountMxn"] == 500.0
        bank_of_recipient = svc.repo.get_member(tid, by_slot[recipient]).bank_account_id
        assert [c for c in fake.calls if c[0] == "qr"][-1][2]["bank_account_id"] == bank_of_recipient
        # el receptor no puede confirmar antes de juntar todo
        assert call("POST", f"/tandas/{tid}/rounds/{rnd}/confirm", None, auth[recipient])[1]["error"] == "round_not_funded"
        payers = [s for s in range(1, N + 1) if s != recipient]
        assert len(payers) == N - 1
        for s in payers:
            paid_at = ts(due, 10 if (rnd, s) in LATE else -1)
            h, b = make_event(fake, tx_id=f"TX{next(tx):04d}", amount=500.0, tanda_id=tid, rnd=rnd, member_id=by_slot[s],
                              tracking=f"TRK{rnd:02d}{s:02d}", date_paid=paid_at)
            r = webhook.lambda_handler({"headers": h, "body": b})
            assert r["statusCode"] == 200 and json.loads(r["body"])["status"] == "paid"
            # Pey reentrega el webhook: idempotente
            assert json.loads(webhook.lambda_handler({"headers": h, "body": b})["body"])["status"] == "duplicate"
        # solo el receptor confirma
        other = payers[0]
        assert call("POST", f"/tandas/{tid}/rounds/{rnd}/confirm", None, auth[other])[1]["error"] == "not_recipient"
        st, body = call("POST", f"/tandas/{tid}/rounds/{rnd}/confirm", None, auth[recipient])
        assert st == 200 and body == {"round": rnd, "status": "closed"}
        assert call("POST", f"/tandas/{tid}/rounds/{rnd}/confirm", None, auth[recipient])[1]["error"] == "already_confirmed"

    st, ledger = call("GET", f"/tandas/{tid}")
    assert st == 200
    assert ledger["tanda"]["status"] == "completed" and ledger["tanda"]["currentRound"] == N
    assert len(ledger["rounds"]) == N
    for r in ledger["rounds"]:
        assert r["status"] == "closed" and r["potMxn"] == 500.0 * (N - 1) and r["collectedMxn"] == r["potMxn"]
        assert r["recipient"]["slot"] == r["round"] and len(r["contributions"]) == N - 1
        assert all(c["status"] == "paid" and c["trackingKey"] for c in r["contributions"])
        assert r["round"] not in [c["slot"] for c in r["contributions"]]
    total = sum(r["collectedMxn"] for r in ledger["rounds"])
    assert total == 500.0 * (N - 1) * N  # 66,000: cada quien recibió 5,500 y pagó 5,500
    scores = {m["slot"]: m["trustScore"] for m in ledger["members"]}
    assert scores[12] == round(9 / 11, 2) and scores[4] == round(10 / 11, 2)
    assert all(scores[s] == 1.0 for s in range(1, N + 1) if s not in (4, 12))
    assert scores == {s: svc.trust_score(tid, by_slot[s]) for s in range(1, N + 1)}
    # sin PII en el libro público ni en la bitácora
    st, events = call("GET", f"/tandas/{tid}/events")
    blob = json.dumps(ledger) + json.dumps(events)
    for i in range(N):
        assert phones[i] not in blob and clabe_n(100 + i) not in blob and names[i] not in blob
        assert members[i]["memberToken"] not in blob and members[i]["memberId"] not in blob
    assert "Integrante1 A." in blob
    assert sum(e["type"] == "contribution_paid" for e in events) == N * (N - 1)
    assert sum(e["type"] == "round_closed" for e in events) == N and events[-1]["type"] == "tanda_completed"
    # una tanda terminada ya no aparece como activa (GSI)
    assert tid not in [t.id for t in svc.repo.list_active_tandas()]
    assert tid in [t.id for t in svc.repo.list_tandas(("completed",))]
