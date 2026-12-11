"""Validación de entradas (servicio y HTTP): 400 limpios, nunca 500."""
import base64
import json
from datetime import date, timedelta

import pytest

from handlers import api, wiring
from tanda_core import validation as v
from tanda_core.service import TandaError
from .conftest import SECRET, clabe_n

APP = "app-secret-test"


@pytest.fixture
def wired(svc, fake):
    wiring.set_service(svc, {"PEY_API_KEY": "k", "PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    yield svc
    wiring.set_service(None, None)


def call(method, path, body=None, headers=None, raw=None, b64=False):
    ev = {"httpMethod": method, "path": path, "headers": headers or {},
          "body": raw if raw is not None else (json.dumps(body) if body is not None else None)}
    if b64:
        ev["isBase64Encoded"] = True
    r = api.lambda_handler(ev)
    return r["statusCode"], json.loads(r["body"])


GOOD = {"name": "Tanda del Trabajo", "contributionMxn": 500, "frequency": "weekly", "maxMembers": 3, "mode": "direct"}


@pytest.mark.parametrize("field,value,code", [
    ("name", "", "bad_name"), ("name", "x", "bad_name"), ("name", "a" * 61, "bad_name"), ("name", 123, "bad_name"),
    ("name", "<script>", "bad_name"), ("name", "hola\x00", "bad_name"),
    ("contributionMxn", 0, "bad_amount"), ("contributionMxn", -5, "bad_amount"), ("contributionMxn", 10.005, "bad_amount"),
    ("contributionMxn", "abc", "bad_amount"), ("contributionMxn", True, "bad_amount"), ("contributionMxn", None, "bad_amount"),
    ("contributionMxn", 50000.01, "bad_amount"), ("contributionMxn", "NaN", "bad_amount"), ("contributionMxn", "Infinity", "bad_amount"),
    ("contributionMxn", [1], "bad_amount"),
    ("frequency", "daily", "bad_frequency"), ("frequency", None, "bad_frequency"),
    ("maxMembers", 1, "bad_max_members"), ("maxMembers", 31, "bad_max_members"), ("maxMembers", "x", "bad_max_members"),
    ("maxMembers", 3.5, "bad_max_members"), ("maxMembers", True, "bad_max_members"), ("maxMembers", None, "bad_max_members"),
    ("mode", "otro", "bad_mode"),
])
def test_create_tanda_rejects_bad_input_with_400(wired, field, value, code):
    status, body = call("POST", "/tandas", {**GOOD, field: value})
    assert status == 400 and body["error"] == code and body["message"]


def test_create_tanda_accepts_edge_values(wired):
    for amount in (0.01, "150.50", 50000, 99.9):
        status, body = call("POST", "/tandas", {**GOOD, "contributionMxn": amount})
        assert status == 201, body
    for n in (3, 30, "12", 12.0):
        assert call("POST", "/tandas", {**GOOD, "maxMembers": n})[0] == 201
    t = wired.repo.get_tanda(call("POST", "/tandas", {**GOOD, "name": "  Tanda   Doña Peña  ", "contributionMxn": "150.50"})[1]["id"])
    assert t.name == "Tanda Doña Peña" and t.contribution_cents == 15050


def test_malformed_json_and_non_object_and_big_body(wired):
    assert call("POST", "/tandas", raw="{no es json") == (400, {"error": "bad_json", "message": "JSON mal formado"})
    assert call("POST", "/tandas", raw="[1,2]")[1]["error"] == "bad_json"
    assert call("POST", "/tandas", raw="\"texto\"")[1]["error"] == "bad_json"
    assert call("POST", "/tandas", raw="%%%", b64=True)[1]["error"] == "bad_json"
    status, body = call("POST", "/tandas", raw=json.dumps({**GOOD, "pad": "x" * (v.MAX_BODY_BYTES + 1)}))
    assert status == 413 and body["error"] == "body_too_large"
    ok = base64.b64encode(json.dumps(GOOD).encode()).decode()
    assert call("POST", "/tandas", raw=ok, b64=True)[0] == 201


def _tanda(wired, **kw):
    return call("POST", "/tandas", {**GOOD, **kw})[1]["id"]


@pytest.mark.parametrize("patch,code", [
    ({"phone": "123"}, "bad_phone"), ({"phone": 5512345678}, "bad_phone"), ({"phone": "55123456789"}, "bad_phone"),
    ({"clabe": "012180015826225714"}, "bad_clabe"), ({"clabe": None}, "bad_clabe"), ({"clabe": 12}, "bad_clabe"),
    ({"name": ""}, "bad_name"), ({"name": "Ana <b>"}, "bad_name"), ({"name": "123"}, "bad_name"),
    ({"slot": 0}, "bad_slot"), ({"slot": 4}, "bad_slot"), ({"slot": "uno"}, "bad_slot"), ({"slot": True}, "bad_slot"),
    ({"consent": "true"}, "consent_required"), ({"consent": False}, "consent_required"),
])
def test_join_rejects_bad_input(wired, patch, code):
    tid = _tanda(wired)
    good = {"name": "Ana López", "phone": "5511111111", "clabe": clabe_n(1), "consent": True}
    status, body = call("POST", f"/tandas/{tid}/members", {**good, **patch})
    assert status == 400 and body["error"] == code


def test_join_normalizes_phone_and_clabe_and_rejects_duplicates(wired, fake):
    tid = _tanda(wired)
    status, body = call("POST", f"/tandas/{tid}/members",
                        {"name": "Ana López", "phone": "+52 55 1111-1111", "clabe": " " + clabe_n(1)[:6] + " " + clabe_n(1)[6:], "consent": True, "slot": "2"})
    assert status == 201 and body["slot"] == 2
    m = wired.repo.get_member(tid, body["memberId"])
    assert m.phone == "5511111111" and m.clabe_last4 == clabe_n(1)[-4:]
    status, body = call("POST", f"/tandas/{tid}/members", {"name": "Otra Ana", "phone": "5511111111", "clabe": clabe_n(2), "consent": True})
    assert status == 409 and body["error"] == "phone_already_joined"
    status, body = call("POST", f"/tandas/{tid}/members", {"name": "Beto", "phone": "5522222222", "clabe": clabe_n(2), "consent": True, "slot": 2})
    assert status == 409 and body["error"] == "slot_taken"


def test_start_date_validation(wired, fake):
    tid = _tanda(wired, mode="collector")
    toks = [call("POST", f"/tandas/{tid}/members", {"name": f"Persona {i}", "phone": f"55{i}0000000"[:10].ljust(10, "1"), "consent": True})[1]
            for i in range(3)]
    org = {"x-member-id": toks[0]["memberId"], "x-member-token": toks[0]["memberToken"]}
    for bad in ("2026/12/20", "20-12-2026", "2026-02-30", None, 20261220, "2030-01-01", "2000-01-01"):
        status, body = call("POST", f"/tandas/{tid}/start", {"startDate": bad}, org)
        assert status == 400 and body["error"] == "bad_start_date", bad
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert call("POST", f"/tandas/{tid}/start", {"startDate": tomorrow}, org)[0] == 200


def test_dispute_note_validation_and_unknown_routes(wired, fake):
    assert call("GET", "/tandas/../../etc")[0] == 404
    assert call("GET", "/tandas/" + "a" * 100)[0] == 404
    assert call("POST", "/tandas/abc/rounds/1/charge")[1]["error"] in ("unauthorized",)
    with pytest.raises(TandaError) as e:
        wired.dispute_round("noexiste", 1, "m", "x" * 301)
    assert e.value.code == "tanda_not_found"


def test_validators_unit():
    assert v.phone("(55) 1234-5678") == "5512345678"
    assert v.phone("525512345678") == "5512345678"
    assert v.amount_cents("0.10") == 10 and v.amount_cents(1) == 100
    with pytest.raises(v.ValidationError):
        v.amount_cents(float("inf"))
    assert v.person_name("María José O'Neil-Peña") == "María José O'Neil-Peña"
    assert v.slot(None, 5) is None and v.slot("", 5) is None
    with pytest.raises(v.ValidationError):
        v.note("x" * 301)
