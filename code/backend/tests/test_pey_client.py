"""Contrato del PeyClient contra https://docs.pey.mx/openapi.json (sin red: transport falso)."""
import json
import socket
import urllib.error
import urllib.parse

import pytest

from tanda_core.pey_client import PeyClient, PeyError, PeyUnknownOutcome

KEY = "pey_live_SUPERSECRETA_123"
CLABE_OK = "012180015826225713"  # CLABE de prueba publicada por Pey


class FakeTransport:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": dict(headers),
                           "body": json.loads(body) if body else None, "timeout": timeout})
        r = self.responses.pop(0)
        if isinstance(r, BaseException):
            raise r
        return r


def mk(responses=(), **kw):
    t = FakeTransport(responses)
    sleeps = []
    return PeyClient(KEY, transport=t, sleep=sleeps.append, **kw), t, sleeps


def path_q(call):
    u = urllib.parse.urlsplit(call["url"])
    return u.path, urllib.parse.parse_qs(u.query)


# ------------------------------------------------------------- rutas y cuerpos
def test_create_qr_route_headers_and_exact_body():
    c, t, _ = mk([(201, {"id": "35f8361d2b", "qrString": "{...}", "qrImage": "iVBORw0KGgo="})])
    r = c.create_qr(0.01, concept="Tanda X", expiration=3600, num_ref="42", bank_account_id="01JBAV",
                    metadata={"tandaId": "T1", "round": 2, "ok": True}, generate_image=True)
    assert r["qrImage"] == "iVBORw0KGgo="
    call = t.calls[0]
    assert (call["method"], call["url"]) == ("POST", "https://api.pey.mx/codi/qr")
    assert call["headers"]["Authorization"] == f"Bearer {KEY}"
    assert call["headers"]["Content-Type"] == "application/json"
    assert call["body"] == {"amount": 0.01, "expiration": 3600, "numRef": "42", "concept": "Tanda X",
                            "bankAccountId": "01JBAV", "generateImage": True,
                            "metadata": {"tandaId": "T1", "round": "2", "ok": "True"}}


def test_create_qr_defaults_match_openapi():
    c, t, _ = mk([(201, {"id": "x", "qrString": "q", "qrImage": None})])
    c.create_qr(0)  # amount 0 = monto libre
    assert t.calls[0]["body"] == {"amount": 0, "expiration": 0, "numRef": "0"}


def test_create_push_route_and_body():
    c, t, _ = mk([(200, {"transactionId": "01M3", "codiId": "1" * 20})])
    r = c.create_push(100, "5512345678", concept="Cuota", expiration=3600, num_ref="7", bank_account_id="B",
                      metadata={"k": "v"})
    assert r == {"transactionId": "01M3", "codiId": "1" * 20}
    call = t.calls[0]
    assert (call["method"], call["url"]) == ("POST", "https://api.pey.mx/codi/pn")
    assert call["body"] == {"amount": 100, "phoneNumber": "5512345678", "expiration": 3600, "numRef": "7",
                            "concept": "Cuota", "bankAccountId": "B", "metadata": {"k": "v"}}
    c, t, _ = mk([(200, {})])
    c.create_push(1, "5512345678")
    assert t.calls[0]["body"] == {"amount": 1, "phoneNumber": "5512345678", "expiration": 360, "numRef": "0"}


def test_register_and_get_bank_account():
    c, t, _ = mk([(200, {"id": "01JB", "codiStatus": "PENDING"}), (200, {"id": "01JB", "codiStatus": "ACTIVE"})])
    assert c.register_bank_account("Saul", "Saul Legal", CLABE_OK, tax_id="XAXX010101000")["codiStatus"] == "PENDING"
    assert t.calls[0]["method"] == "POST" and t.calls[0]["url"] == "https://api.pey.mx/bank-account"
    assert t.calls[0]["body"] == {"alias": "Saul", "name": "Saul Legal", "clabe": CLABE_OK, "entity": "PERSON",
                                  "taxId": "XAXX010101000"}
    assert c.get_bank_account("01JB")["codiStatus"] == "ACTIVE"
    assert (t.calls[1]["method"], t.calls[1]["url"], t.calls[1]["body"]) == ("GET", "https://api.pey.mx/bank-account/01JB", None)
    assert "Content-Type" not in t.calls[1]["headers"]


def test_get_routes_and_path_ids_are_escaped():
    c, t, _ = mk([(200, {})] * 4)
    c.get_transaction("01TX")
    c.get_payment_link("01PL")
    c.get_transaction("../bank-account/X")
    c.list_api_key_transactions()
    urls = [x["url"] for x in t.calls]
    assert urls[0] == "https://api.pey.mx/transaction/01TX"
    assert urls[1] == "https://api.pey.mx/payment-link/01PL"
    assert urls[2] == "https://api.pey.mx/transaction/..%2Fbank-account%2FX"
    assert urls[3] == "https://api.pey.mx/transaction/api-key"
    with pytest.raises(ValueError):
        c.get_transaction("")


def test_payment_link_create_and_update():
    c, t, _ = mk([(200, {"id": "01PL", "url": "https://pay.pey.mx/x"}), (200, {"id": "01PL", "amount": 20})])
    c.create_payment_link(10, "https://ok.mx/s", "https://ok.mx/b", client_reference_id="ref-1", metadata={"a": 1})
    assert t.calls[0]["url"] == "https://api.pey.mx/payment-link/create"
    assert t.calls[0]["body"] == {"amount": 10, "successUrl": "https://ok.mx/s", "backUrl": "https://ok.mx/b",
                                  "hasTip": False, "isMultiplePayments": False, "clientReferenceId": "ref-1",
                                  "metadata": {"a": "1"}}
    c.update_payment_link("01PL", 20)
    assert (t.calls[1]["method"], t.calls[1]["url"]) == ("POST", "https://api.pey.mx/payment-link/update")
    assert t.calls[1]["body"] == {"paymentLinkId": "01PL", "amount": 20}
    for bad in (dict(amount=0), dict(success_url="http://x"), dict(client_reference_id="r" * 256)):
        args = dict(amount=1, success_url="https://a", back_url="https://b") | bad
        with pytest.raises(ValueError):
            c.create_payment_link(**args)
    with pytest.raises(ValueError):
        c.update_payment_link("01PL", 0)


# ------------------------------------------------------------ validaciones locales
@pytest.mark.parametrize("bad", [
    dict(amount=-1), dict(amount=1.001), dict(amount=float("nan")), dict(amount=True), dict(amount="1"),
    dict(expiration=359), dict(expiration=1), dict(expiration=3600.0),
    dict(num_ref=""), dict(num_ref="12345678"), dict(num_ref="12a"),
    dict(concept="x" * 41),
    dict(metadata={f"k{i}": i for i in range(51)}), dict(metadata={"k" * 41: 1}), dict(metadata={"k": "v" * 501}),
    dict(metadata={"k": [1]}), dict(metadata={"k": {"a": 1}}),
])
def test_create_qr_rejects_invalid(bad):
    c, t, _ = mk()
    args = dict(amount=1) | bad
    with pytest.raises(ValueError):
        c.create_qr(args.pop("amount"), **args)
    assert not t.calls


def test_create_qr_accepts_limits():
    c, t, _ = mk([(201, {})] * 3)
    c.create_qr(1, expiration=360, num_ref="1234567", concept="x" * 40)
    c.create_qr(1, metadata={f"k{i}": i for i in range(50)})
    c.create_qr(1, metadata={"k" * 40: "v" * 500})
    assert len(t.calls) == 3


@pytest.mark.parametrize("bad", [
    dict(amount=0), dict(amount=1_000_000.01), dict(phone_number="551234567"), dict(phone_number="55123456789"),
    dict(phone_number="+525512345"), dict(expiration=359), dict(num_ref="12345678"),
])
def test_create_push_rejects_invalid(bad):
    c, t, _ = mk()
    args = dict(amount=1, phone_number="5512345678") | bad
    with pytest.raises(ValueError):
        c.create_push(**args)
    assert not t.calls


@pytest.mark.parametrize("bad", [
    dict(alias=""), dict(name="n" * 256), dict(clabe="012180015826225714"), dict(clabe="01218001582622571"),
    dict(entity="EMPRESA"), dict(tax_id="ABC"),
])
def test_register_bank_account_rejects_invalid(bad):
    c, t, _ = mk()
    args = dict(alias="a", name="n", clabe=CLABE_OK) | bad
    with pytest.raises(ValueError):
        c.register_bank_account(**args)
    assert not t.calls


def test_safety_cap_max_amount_mxn():
    c, t, _ = mk([(201, {})], max_amount_mxn=1.0)
    for call in (lambda: c.create_qr(1.01), lambda: c.create_push(5, "5512345678"),
                 lambda: c.create_payment_link(2, "https://a", "https://b"), lambda: c.update_payment_link("X", 2)):
        with pytest.raises(ValueError):
            call()
    assert not t.calls
    c.create_qr(1.0)
    assert len(t.calls) == 1


# ------------------------------------------------------------------ errores
def test_http_error_maps_to_pey_error_with_openapi_shape():
    body = {"error": {"type": "INVALID_AMOUNT", "message": "monto", "requestId": "req-9"}}
    c, t, _ = mk([(400, body)])
    with pytest.raises(PeyError) as e:
        c.create_qr(1)
    err = e.value
    assert (err.status, err.type, err.message, err.request_id, err.body) == (400, "INVALID_AMOUNT", "monto", "req-9", body)
    assert not isinstance(err, PeyUnknownOutcome) and len(t.calls) == 1


def test_404_get_not_retried():
    c, t, _ = mk([(404, {"error": {"type": "BANK_ACCOUNT_NOT_FOUND"}})])
    with pytest.raises(PeyError) as e:
        c.get_bank_account("X")
    assert e.value.status == 404 and e.value.type == "BANK_ACCOUNT_NOT_FOUND" and len(t.calls) == 1
    assert not e.value.retriable


def test_error_body_not_json_or_odd_shape():
    c, _, _ = mk([(502, {"raw": "<html>bad gateway</html>"})] * 3)
    with pytest.raises(PeyError) as e:
        c.get_transaction("T")
    assert e.value.status == 502 and e.value.type == "" and e.value.retriable
    c, _, _ = mk([(400, {"error": "texto"})])
    with pytest.raises(PeyError) as e:
        c.get_transaction("T")
    assert e.value.status == 400


@pytest.mark.parametrize("exc", [TimeoutError("timed out"), socket.timeout("timed out"),
                                 urllib.error.URLError("conn refused"), ConnectionResetError()])
def test_post_network_failure_is_unknown_outcome_and_not_retried(exc):
    c, t, sleeps = mk([exc, (201, {"id": "never"})])
    with pytest.raises(PeyUnknownOutcome) as e:
        c.create_qr(1)
    assert len(t.calls) == 1 and not sleeps
    assert isinstance(e.value, PeyError) and e.value.type == "UNKNOWN_OUTCOME" and not e.value.retriable


@pytest.mark.parametrize("status", [500, 502, 504])
def test_post_5xx_is_unknown_outcome(status):
    c, t, _ = mk([(status, {"error": {"type": "INTERNAL_SERVER_ERROR", "requestId": "r"}}), (201, {})])
    with pytest.raises(PeyUnknownOutcome) as e:
        c.create_push(1, "5512345678")
    assert e.value.status == status and e.value.request_id == "r" and len(t.calls) == 1


def test_post_503_maintenance_retried_once_then_error():
    c, t, _ = mk([(503, {"error": {"type": "SERVICE_UNAVAILABLE"}}), (201, {"id": "x"})])
    assert c.create_qr(1) == {"id": "x"} and len(t.calls) == 2
    c, t, _ = mk([(503, {"error": {"type": "SERVICE_UNAVAILABLE"}})] * 2)
    with pytest.raises(PeyError) as e:
        c.create_qr(1)
    assert e.value.type == "SERVICE_UNAVAILABLE" and not isinstance(e.value, PeyUnknownOutcome) and len(t.calls) == 2


def test_post_429_not_retried():
    c, t, _ = mk([(429, {"error": {"type": "CALL_LIMIT_REACHED"}})])
    with pytest.raises(PeyError) as e:
        c.create_qr(1)
    assert e.value.status == 429 and len(t.calls) == 1


def test_get_retries_network_and_5xx_then_raises_retriable():
    c, t, sleeps = mk([TimeoutError(), (429, {}), (200, {"status": "PAID"})])
    assert c.get_transaction("T") == {"status": "PAID"} and len(t.calls) == 3 and sleeps == [0.5, 1.0]
    c, t, _ = mk([urllib.error.URLError("x")] * 3)
    with pytest.raises(PeyError) as e:
        c.get_transaction("T")
    assert e.value.status == 0 and e.value.type == "NETWORK" and e.value.retriable
    assert not isinstance(e.value, PeyUnknownOutcome) and len(t.calls) == 3


# --------------------------------------------------------------- paginación
def test_pagination_uses_nextToken_query_and_is_urlencoded():
    tok = "eyJhIjoiYi9jK2Q9In0=&x=1"
    c, t, _ = mk([(200, {"items": [], "nextToken": None})] * 3)
    c.list_qr_transactions("35f8361d2b", next_token=tok)
    c.list_bank_account_transactions("01JB", next_token=tok)
    c.list_api_key_transactions(next_token=tok)
    paths = [path_q(x) for x in t.calls]
    assert paths[0] == ("/transaction/codi/qr/35f8361d2b", {"nextToken": [tok]})
    assert paths[1] == ("/transaction/bank-account/01JB", {"nextToken": [tok]})
    assert paths[2] == ("/transaction/api-key", {"nextToken": [tok]})
    c, t, _ = mk([(200, {"items": []})])
    c.list_qr_transactions("Q")
    assert t.calls[0]["url"] == "https://api.pey.mx/transaction/codi/qr/Q"


def test_iter_pages_follows_nextToken_until_null():
    c, t, _ = mk([(200, {"items": [{"id": "1"}, {"id": "2"}], "nextToken": "A"}),
                  (200, {"items": [{"id": "3"}], "nextToken": None})])
    got = [tx["id"] for tx in PeyClient.iter_pages(lambda tok: c.list_qr_transactions("Q", tok))]
    assert got == ["1", "2", "3"]
    assert path_q(t.calls[1])[1] == {"nextToken": ["A"]}


def test_iter_pages_stops_on_repeated_token_and_max_pages():
    c, t, _ = mk([(200, {"items": [{"id": "1"}], "nextToken": "A"})] * 10)
    got = list(PeyClient.iter_pages(lambda tok: c.list_api_key_transactions(tok)))
    assert len(got) == 2 and len(t.calls) == 2
    c, t, _ = mk([(200, {"items": [{"id": str(i)}], "nextToken": f"T{i}"}) for i in range(10)])
    assert len(list(PeyClient.iter_pages(lambda tok: c.list_api_key_transactions(tok), max_pages=3))) == 3


# ------------------------------------------------------------------ secretos
def test_api_key_never_leaks():
    c, _, _ = mk([TimeoutError(), (400, {"error": {"type": "X", "message": "m"}})] + [urllib.error.URLError("r")] * 3)
    texts = [repr(c), str(c), repr(vars(c)), str(vars(c))]
    with pytest.raises(PeyUnknownOutcome) as e1:
        c.create_qr(1)
    with pytest.raises(PeyError) as e2:
        c.create_qr(1)
    with pytest.raises(PeyError) as e3:
        c.get_transaction("T")
    for e in (e1, e2, e3):
        texts += [str(e.value), repr(e.value), repr(e.value.args), repr(e.value.body), str(e.value.__cause__)]
    for s in texts:
        assert KEY not in s and "SUPERSECRETA" not in s


def test_empty_api_key_rejected():
    with pytest.raises(ValueError):
        PeyClient("")
