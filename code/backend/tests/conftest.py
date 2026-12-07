import itertools
import json
import time

import boto3
import pytest
from moto import mock_aws

from tanda_core import webhooks
from tanda_core.repo import DynamoRepo, InMemoryRepo
from tanda_core.service import TandaService

SECRET = "whsec_" + "c2VjcmV0LXBhcmEtdGVzdHM="  # base64("secret-para-tests")
TEST_CLABE = "012180015826225713"  # CLABE de prueba publicada para Pey
def clabe_n(n: int) -> str:
    """CLABE sintética con dígito verificador válido (solo para tests)."""
    from tanda_core.clabe import check_digit
    p = f"0121800158262{n:04d}"
    return p + str(check_digit(p))


class FakePey:
    def __init__(self):
        self.calls = []
        self.counter = itertools.count(1)
        self.bank_status = "ACTIVE"
        self.transactions = {}   # tx_id -> dict
        self.qr_transactions = {}  # qr_id -> [tx dict]
        self.fail_get_tx = False

    def register_bank_account(self, alias, name, clabe, **kw):
        self.calls.append(("register", alias, clabe))
        return {"id": f"BANK{next(self.counter):04d}", "codiStatus": "PENDING"}

    def get_bank_account(self, bank_id):
        self.calls.append(("get_bank", bank_id))
        return {"id": bank_id, "codiStatus": self.bank_status}

    def create_qr(self, amount, **kw):
        self.calls.append(("qr", amount, kw))
        n = next(self.counter)
        return {"id": f"qr{n}", "qrString": f"000201...{n}", "qrImage": "BASE64" if kw.get("generate_image") else None}

    def create_push(self, amount, phone, **kw):
        self.calls.append(("push", amount, phone, kw))
        return {"transactionId": f"PUSH{next(self.counter)}", "codiId": "1" * 20}

    def get_transaction(self, tx_id):
        self.calls.append(("get_tx", tx_id))
        if self.fail_get_tx:
            from tanda_core.pey_client import PeyError
            raise PeyError(503, "SERVICE_UNAVAILABLE")
        return self.transactions[tx_id]

    def list_qr_transactions(self, qr_id, next_token=None):
        return {"items": self.qr_transactions.get(qr_id, []), "nextToken": None}  # forma real de Pey


def make_event(fake: FakePey, *, tx_id, amount, tanda_id, rnd, member_id, tracking="0192191042", etype="codi.qr.payment_received", paid=True, date_paid=None):
    """Registra la transacción en FakePey y devuelve (headers, raw_body) firmados como Pey."""
    date_paid = date_paid or int(time.time())
    fake.transactions[tx_id] = {"id": tx_id, "status": "PAID" if paid else "PENDING", "amount": amount, "datePaid": date_paid}
    body = json.dumps({
        "amount": amount, "apiKeyId": "01M3QMMR6X9CBVDY1SF3G8QWNW", "codiQrId": "35a13c183a", "concept": "Tanda",
        "datePaid": date_paid, "numRef": "34567", "transactionId": tx_id, "type": etype,
        "metadata": {"clabe": "000000000000000000", "bankCode": 40012, "accountType": 40, "trackingKey": tracking,
                     "externalMetadata": {"tandaId": tanda_id, "round": str(rnd), "memberId": member_id}},
    })
    mid, ts = f"msg_{tx_id}", int(time.time())
    headers = {"webhook-id": mid, "webhook-timestamp": str(ts), "webhook-signature": webhooks.sign(SECRET, mid, ts, body)}
    return headers, body


@pytest.fixture(params=["memory", "dynamo"])
def repo(request):
    if request.param == "memory":
        yield InMemoryRepo()
        return
    with mock_aws():
        ddb = boto3.resource("dynamodb", region_name="us-east-1")
        ddb.create_table(TableName="t", BillingMode="PAY_PER_REQUEST",
                         KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
                         AttributeDefinitions=[{"AttributeName": a, "AttributeType": "S"} for a in ("pk", "sk", "gsi1pk", "gsi1sk")],
                         GlobalSecondaryIndexes=[{"IndexName": "GSI1", "Projection": {"ProjectionType": "ALL"},
                                                  "KeySchema": [{"AttributeName": "gsi1pk", "KeyType": "HASH"},
                                                                {"AttributeName": "gsi1sk", "KeyType": "RANGE"}]}])
        yield DynamoRepo(ddb.Table("t"))


@pytest.fixture
def fake():
    return FakePey()


@pytest.fixture
def svc(repo, fake):
    ids = (f"id{i:04d}" for i in itertools.count(1))
    # allow_collector=True SOLO en tests (hay pruebas viejas con tandas collector); producción lo tiene apagado.
    return TandaService(repo, fake, id_factory=lambda: next(ids), allow_collector=True)
