"""Tokens de miembro (expiración/rotación), límite de intentos (429), logs sin PII y GSI."""
import itertools
import json

import pytest

from handlers import api, wiring
from tanda_core import security
from tanda_core.logs import log, redact
from tanda_core.service import TandaService
from .conftest import SECRET, clabe_n

APP = "app-secret-test"
T0 = 1_797_000_000  # 2026-12-10 aprox.


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def env(repo, fake):
    clock = Clock(T0)
    ids = (f"id{i:04d}" for i in itertools.count(1))
    svc = TandaService(repo, fake, clock=clock, id_factory=lambda: next(ids), allow_collector=True)
    wiring.set_service(svc, {"PEY_API_KEY": "k", "PEY_WEBHOOK_SECRET": SECRET, "APP_SECRET": APP})
    yield svc, clock
    wiring.set_service(None, None)


def call(method, path, body=None, headers=None, ip="200.1.1.1"):
    r = api.lambda_handler({"httpMethod": method, "path": path, "headers": headers or {},
                            "body": json.dumps(body) if body is not None else None,
                            "requestContext": {"identity": {"sourceIp": ip}, "requestId": "req-1"}})
    return r["statusCode"], json.loads(r["body"]), r["headers"]


def setup_tanda(n=3):
    tid = call("POST", "/tandas", {"name": "Tanda Seg", "contributionMxn": 100, "frequency": "weekly", "maxMembers": n, "mode": "collector"})[1]["id"]
    toks = [call("POST", f"/tandas/{tid}/members", {"name": f"Persona {i}", "phone": f"55000000{i:02d}", "consent": True})[1] for i in range(n)]
    return tid, toks


def hdr(tok):
    return {"x-member-id": tok["memberId"], "x-member-token": tok["memberToken"]}


def test_token_format_expiry_and_rotation(env):
    svc, clock = env
    tid, toks = setup_tanda()
    t0 = toks[0]
    assert t0["memberToken"].startswith("v1.") and t0["memberTokenExpiresAt"] == T0 + security.TOKEN_TTL_SECONDS
    rot = f"/tandas/{tid}/members/{t0['memberId']}/token"
    # rotar requiere el token vigente y solo para uno mismo
    assert call("POST", rot, None, {"x-member-id": t0["memberId"], "x-member-token": "v1.1.0.abc"})[0] == 401
    assert call("POST", f"/tandas/{tid}/members/{toks[1]['memberId']}/token", None, hdr(t0))[0] == 401
    status, new, _ = call("POST", rot, None, hdr(t0))
    assert status == 200 and new["memberToken"] != t0["memberToken"] and new["refreshAfter"] < new["memberTokenExpiresAt"]
    # el token anterior quedó revocado; el nuevo funciona
    start = f"/tandas/{tid}/start"
    assert call("POST", start, {"startDate": "2026-12-14"}, hdr(t0))[1]["error"] == "unauthorized"
    new_h = {"x-member-id": t0["memberId"], "x-member-token": new["memberToken"]}
    assert call("POST", start, {"startDate": "2026-12-14"}, new_h)[0] == 200
    # expiración
    clock.t = new["memberTokenExpiresAt"] + 1
    status, body, _ = call("POST", f"/tandas/{tid}/rounds/1/charge", None, hdr(toks[1]))
    assert status == 401 and body["error"] == "token_expired"


def test_token_unit_tamper_and_cross_tanda():
    tok, exp = security.make_member_token(APP, "t1", "m1", now=100, gen=0)
    assert security.check_member_token(APP, "t1", "m1", tok, now=101, current_gen=0).ok
    assert security.check_member_token(APP, "t2", "m1", tok, now=101, current_gen=0).reason == "bad_signature"
    assert security.check_member_token(APP, "t1", "m2", tok, now=101, current_gen=0).reason == "bad_signature"
    assert security.check_member_token("otro-secreto-largo", "t1", "m1", tok, now=101, current_gen=0).reason == "bad_signature"
    forged = tok.replace(f".{exp}.", f".{exp + 999999}.")
    assert security.check_member_token(APP, "t1", "m1", forged, now=101, current_gen=0).reason == "bad_signature"
    assert security.check_member_token(APP, "t1", "m1", tok, now=101, current_gen=1).reason == "revoked"
    assert security.check_member_token(APP, "t1", "m1", tok, now=101, current_gen=None).reason == "revoked"
    for bad in ("", "x" * 300, "a.b.c.d", "v2.1.0.ab", None, "0" * 64):
        assert security.check_member_token(APP, "t1", "m1", bad, now=101, current_gen=0).reason == "malformed"


def test_rate_limit_failed_auth_returns_429(env):
    svc, clock = env
    tid, toks = setup_tanda()
    bad = {"x-member-id": toks[1]["memberId"], "x-member-token": "v1.9999999999.0." + "0" * 64}
    lim = security.LIMITS["auth_fail_member"].max_hits
    for _ in range(lim):
        assert call("POST", f"/tandas/{tid}/rounds/1/charge", None, bad)[0] == 401
    status, body, headers = call("POST", f"/tandas/{tid}/rounds/1/charge", None, bad)
    assert status == 429 and body["error"] == "rate_limited" and int(headers["retry-after"]) > 0
    # ni siquiera el token correcto pasa mientras dure la ventana (anti fuerza bruta)
    assert call("POST", f"/tandas/{tid}/rounds/1/charge", None, hdr(toks[1]))[0] == 429
    clock.t += security.LIMITS["auth_fail_member"].window_seconds
    assert call("POST", f"/tandas/{tid}/rounds/1/charge", None, hdr(toks[1]))[0] != 429


def test_rate_limit_charge_and_join(env, fake):
    svc, clock = env
    tid, toks = setup_tanda()
    assert call("POST", f"/tandas/{tid}/start", {"startDate": "2026-12-14"}, hdr(toks[0]))[0] == 200
    codes = [call("POST", f"/tandas/{tid}/rounds/1/charge", None, hdr(toks[1]))[0]
             for _ in range(security.LIMITS["charge_member"].max_hits + 1)]
    assert codes[:-1] == [200] * security.LIMITS["charge_member"].max_hits and codes[-1] == 429
    # unirse: límite por IP
    lim = security.LIMITS["join_ip"].max_hits
    statuses = [call("POST", f"/tandas/x{i}/members", {"name": "Pers", "phone": "5599999999", "consent": True}, ip="8.8.8.8")[0]
                for i in range(lim + 1)]
    assert statuses[-1] == 429 and 429 not in statuses[:lim]


def test_rate_limit_counter_uses_update_item_with_ttl(repo):
    n1 = repo.incr_counter("k", 600, ttl=1800)
    n2 = repo.incr_counter("k", 600, ttl=1800)
    assert (n1, n2) == (1, 2) and repo.get_counter("k", 600) == 2 and repo.get_counter("k", 1200) == 0


def test_logs_redact_pii_and_secrets(capsys):
    rec = log("prueba", phone="5512345678", clabe=clabe_n(3), memberToken="v1.123.0." + "a" * 64,
              msg=f"Bearer sk_live_abc whsec_QUJD tel 55 1234 5678 clabe {clabe_n(4)}", nested={"apiKey": "secreto-largo"},
              amountMxn=100.5, slot=3)
    out = capsys.readouterr().out
    for secret in ("5512345678", clabe_n(3), clabe_n(4), "sk_live_abc", "QUJD", "a" * 64, "secreto-largo", "55 1234 5678"):
        assert secret not in out and secret not in json.dumps(rec)
    assert rec["slot"] == 3 and rec["amountMxn"] == 100.5 and json.loads(out.strip().splitlines()[-1])["event"] == "prueba"
    assert redact({"x": [{"telefono": "5511111111"}]}) == {"x": [{"telefono": "***11"}]}


def test_http_logs_never_include_phone_clabe_or_token(env, fake, capsys):
    svc, clock = env
    tid = call("POST", "/tandas", {"name": "Tanda Logs", "contributionMxn": 100, "frequency": "weekly", "maxMembers": 3})[1]["id"]
    status, tok, _ = call("POST", f"/tandas/{tid}/members", {"name": "Ana Pérez", "phone": "5577777777", "clabe": clabe_n(7), "consent": True})
    assert status == 201
    call("POST", f"/tandas/{tid}/members", {"name": "Ana Pérez", "phone": "5577777777", "clabe": "123", "consent": True})
    call("POST", f"/tandas/{tid}/start", {"startDate": "2026-12-14"}, hdr(tok))
    out = capsys.readouterr().out
    assert "5577777777" not in out and clabe_n(7) not in out and tok["memberToken"] not in out and "Ana Pérez" not in out
    assert '"event": "http_request"' in out


def test_list_tandas_uses_gsi_and_tracks_status(env, fake):
    svc, clock = env
    tid, toks = setup_tanda()
    assert [t.id for t in svc.repo.list_tandas(("open",))] == [tid]
    assert svc.repo.list_active_tandas() == []
    call("POST", f"/tandas/{tid}/start", {"startDate": "2026-12-14"}, hdr(toks[0]))
    assert [t.id for t in svc.repo.list_active_tandas()] == [tid]
    assert svc.repo.list_tandas(("open",)) == []
    if hasattr(svc.repo, "t"):  # DynamoRepo: el ítem META lleva las llaves del GSI actualizadas
        item = svc.repo.t.get_item(Key={"pk": f"TANDA#{tid}", "sk": "META"})["Item"]
        assert item["gsi1pk"] == "TANDA_STATUS#active" and item["gsi1sk"].endswith(f"#{tid}")


# ------------------------------------------------------------ G-7: vigencia y recuperación de acceso
def test_token_ttl_cubre_toda_la_tanda():
    from tanda_core.service import member_token_ttl
    assert member_token_ttl("weekly", 3) == security.TOKEN_TTL_SECONDS          # piso de 90 días
    assert member_token_ttl("monthly", 6) == (6 * 31 + 30) * 86400              # 216 días > 90
    assert member_token_ttl("monthly", 40) == security.TOKEN_MAX_TTL_SECONDS    # tope


def test_tanda_mensual_larga_emite_token_largo(env):
    tid = call("POST", "/tandas", {"name": "Tanda Larga", "contributionMxn": 100, "frequency": "monthly",
                                   "maxMembers": 10, "mode": "collector"})[1]["id"]
    tok = call("POST", f"/tandas/{tid}/members", {"name": "Ana Uno", "phone": "5500000001", "consent": True})[1]
    assert tok["memberTokenExpiresAt"] == T0 + (10 * 31 + 30) * 86400


def test_organizador_recupera_acceso_de_integrante(env):
    svc, clock = env
    tid, toks = setup_tanda()
    org, ana, beto = toks
    url = f"/tandas/{tid}/slots/{ana['slot']}/recover"
    # sin auth, con token ajeno o por alguien que no organiza: no
    assert call("POST", url, None, {})[0] == 401
    status, body, _ = call("POST", url, None, hdr(beto))
    assert status == 403 and body["error"] == "not_organizer"
    # integrante inexistente
    assert call("POST", f"/tandas/{tid}/slots/99/recover", None, hdr(org))[0] == 404
    # el organizador reemite: el token viejo de Ana deja de servir y el nuevo sí
    status, new, _ = call("POST", url, None, hdr(org))
    assert status == 200 and new["memberId"] == ana["memberId"] and new["memberToken"] != ana["memberToken"]
    rot_old = f"/tandas/{tid}/members/{ana['memberId']}/token"
    assert call("POST", rot_old, None, hdr(ana))[0] == 401
    assert call("POST", rot_old, None, {"x-member-id": ana["memberId"], "x-member-token": new["memberToken"]})[0] == 200


def test_recover_tiene_limite_por_tanda(env):
    tid, toks = setup_tanda()
    org, ana = toks[0], toks[1]
    url = f"/tandas/{tid}/slots/{ana['slot']}/recover"
    codes = [call("POST", url, None, hdr(org))[0] for _ in range(security.LIMITS["recover_member"].max_hits + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {200}
