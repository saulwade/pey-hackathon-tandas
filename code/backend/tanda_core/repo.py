"""Repositorios: InMemoryRepo (tests/dev) y DynamoRepo (producción, tabla única).

Diseño de tabla única `pk`/`sk`:
  TANDA#<id>   META | MEMBER#<id> | ROUND#<nn> | CONTRIB#<nn>#<memberId> | EVENT#<ts>#<rand>
  WEBHOOK#<webhook-id> META      (idempotencia de webhooks, con `ttl`)
  TX#<transactionId>   META      (un pago de Pey solo puede acreditarse una vez)
`list_active_tandas` usa Scan filtrado: aceptable a escala de hackatón; en producción usar un GSI.
"""
from __future__ import annotations

import secrets
from decimal import Decimal
from typing import Optional

from .models import Contribution, Event, Member, Round, Tanda, item_of


def _clean(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


class InMemoryRepo:
    def __init__(self):
        self.tandas: dict = {}
        self.members: dict = {}
        self.rounds: dict = {}
        self.contribs: dict = {}
        self.events: dict = {}
        self.webhooks: dict = {}
        self.txs: dict = {}
        self.docs: dict = {}

    def put_doc(self, pk: str, sk: str, kind: str, item: dict): self.docs[(pk, sk)] = dict(item)
    def get_doc(self, pk: str, sk: str) -> Optional[dict]:
        d = self.docs.get((pk, sk))
        return dict(d) if d else None

    # tandas
    def put_tanda(self, t: Tanda): self.tandas[t.id] = item_of(t)
    def get_tanda(self, tid: str) -> Optional[Tanda]:
        d = self.tandas.get(tid)
        return Tanda(**d) if d else None
    def list_active_tandas(self) -> list:
        return self.list_tandas(("active",))
    def list_tandas(self, statuses) -> list:
        return [Tanda(**d) for d in self.tandas.values() if d["status"] in statuses]

    # members
    def put_member(self, m: Member): self.members[(m.tanda_id, m.id)] = item_of(m)
    def get_member(self, tid: str, mid: str) -> Optional[Member]:
        d = self.members.get((tid, mid))
        return Member(**d) if d else None
    def list_members(self, tid: str) -> list:
        ms = [Member(**d) for (t, _), d in self.members.items() if t == tid]
        return sorted(ms, key=lambda m: m.slot)

    # rounds
    def put_round(self, r: Round): self.rounds[(r.tanda_id, r.number)] = item_of(r)
    def get_round(self, tid: str, n: int) -> Optional[Round]:
        d = self.rounds.get((tid, n))
        return Round(**d) if d else None
    def list_rounds(self, tid: str) -> list:
        rs = [Round(**d) for (t, _), d in self.rounds.items() if t == tid]
        return sorted(rs, key=lambda r: r.number)

    # contributions
    def put_contribution(self, c: Contribution): self.contribs[(c.tanda_id, c.round, c.member_id)] = item_of(c)
    def get_contribution(self, tid: str, n: int, mid: str) -> Optional[Contribution]:
        d = self.contribs.get((tid, n, mid))
        return Contribution(**d) if d else None
    def list_contributions(self, tid: str, n: int) -> list:
        return [Contribution(**d) for (t, r, _), d in self.contribs.items() if t == tid and r == n]

    # events
    def append_event(self, e: Event): self.events.setdefault(e.tanda_id, []).append(item_of(e))
    def list_events(self, tid: str) -> list:
        return [Event(**d) for d in self.events.get(tid, [])]

    # idempotencia
    def claim_webhook(self, webhook_id: str) -> bool:
        if webhook_id in self.webhooks:
            return False
        self.webhooks[webhook_id] = True
        return True
    def claim_transaction(self, tx_id: str, key: str) -> bool:
        if tx_id in self.txs:
            return False
        self.txs[tx_id] = key
        return True
    def get_tx_key(self, tx_id: str) -> Optional[str]:
        return self.txs.get(tx_id)


class DynamoRepo:
    def __init__(self, table):
        self.t = table

    # helpers
    def _put(self, pk: str, sk: str, kind: str, item: dict, *, ttl: Optional[int] = None, unique: bool = False) -> bool:
        body = {"pk": pk, "sk": sk, "kind": kind, **item}
        if ttl:
            body["ttl"] = ttl
        kwargs = {"Item": body}
        if unique:
            kwargs["ConditionExpression"] = "attribute_not_exists(pk)"
        try:
            self.t.put_item(**kwargs)
            return True
        except self.t.meta.client.exceptions.ConditionalCheckFailedException:
            return False

    def _get(self, pk: str, sk: str) -> Optional[dict]:
        res = self.t.get_item(Key={"pk": pk, "sk": sk}).get("Item")
        if not res:
            return None
        res = _clean(res)
        for k in ("pk", "sk", "kind", "ttl"):
            res.pop(k, None)
        return res

    def _query(self, pk: str, prefix: str) -> list:
        from boto3.dynamodb.conditions import Key
        items, kwargs = [], {"KeyConditionExpression": Key("pk").eq(pk) & Key("sk").begins_with(prefix)}
        while True:
            res = self.t.query(**kwargs)
            items += res.get("Items", [])
            if "LastEvaluatedKey" not in res:
                break
            kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]
        out = []
        for it in items:
            it = _clean(it)
            for k in ("pk", "sk", "kind", "ttl"):
                it.pop(k, None)
            out.append(it)
        return out

    # tandas
    def put_tanda(self, t: Tanda): self._put(f"TANDA#{t.id}", "META", "tanda", item_of(t))
    def get_tanda(self, tid: str) -> Optional[Tanda]:
        d = self._get(f"TANDA#{tid}", "META")
        return Tanda(**d) if d else None
    def list_active_tandas(self) -> list:
        return self.list_tandas(("active",))
    def list_tandas(self, statuses) -> list:
        from boto3.dynamodb.conditions import Attr
        res = self.t.scan(FilterExpression=Attr("kind").eq("tanda") & Attr("status").is_in(list(statuses)))
        out = []
        for it in res.get("Items", []):
            it = _clean(it)
            for k in ("pk", "sk", "kind", "ttl"):
                it.pop(k, None)
            out.append(Tanda(**it))
        return out

    # members
    def put_member(self, m: Member): self._put(f"TANDA#{m.tanda_id}", f"MEMBER#{m.id}", "member", item_of(m))
    def get_member(self, tid: str, mid: str) -> Optional[Member]:
        d = self._get(f"TANDA#{tid}", f"MEMBER#{mid}")
        return Member(**d) if d else None
    def list_members(self, tid: str) -> list:
        return sorted((Member(**d) for d in self._query(f"TANDA#{tid}", "MEMBER#")), key=lambda m: m.slot)

    # rounds
    def put_round(self, r: Round): self._put(f"TANDA#{r.tanda_id}", f"ROUND#{r.number:03d}", "round", item_of(r))
    def get_round(self, tid: str, n: int) -> Optional[Round]:
        d = self._get(f"TANDA#{tid}", f"ROUND#{n:03d}")
        return Round(**d) if d else None
    def list_rounds(self, tid: str) -> list:
        return sorted((Round(**d) for d in self._query(f"TANDA#{tid}", "ROUND#")), key=lambda r: r.number)

    # contributions
    def put_contribution(self, c: Contribution):
        self._put(f"TANDA#{c.tanda_id}", f"CONTRIB#{c.round:03d}#{c.member_id}", "contribution", item_of(c))
    def get_contribution(self, tid: str, n: int, mid: str) -> Optional[Contribution]:
        d = self._get(f"TANDA#{tid}", f"CONTRIB#{n:03d}#{mid}")
        return Contribution(**d) if d else None
    def list_contributions(self, tid: str, n: int) -> list:
        return [Contribution(**d) for d in self._query(f"TANDA#{tid}", f"CONTRIB#{n:03d}#")]

    # events
    def append_event(self, e: Event):
        self._put(f"TANDA#{e.tanda_id}", f"EVENT#{e.ts:012d}#{secrets.token_hex(3)}", "event", item_of(e))
    def list_events(self, tid: str) -> list:
        return [Event(**d) for d in self._query(f"TANDA#{tid}", "EVENT#")]

    # documentos genéricos (módulo de órdenes / bounties)
    def put_doc(self, pk: str, sk: str, kind: str, item: dict): self._put(pk, sk, kind, item)
    def get_doc(self, pk: str, sk: str) -> Optional[dict]: return self._get(pk, sk)

    # idempotencia
    def claim_webhook(self, webhook_id: str) -> bool:
        import time
        return self._put(f"WEBHOOK#{webhook_id}", "META", "webhook", {}, ttl=int(time.time()) + 7 * 86400, unique=True)
    def claim_transaction(self, tx_id: str, key: str) -> bool:
        return self._put(f"TX#{tx_id}", "META", "tx", {"key": key}, unique=True)
    def get_tx_key(self, tx_id: str) -> Optional[str]:
        d = self._get(f"TX#{tx_id}", "META")
        return d["key"] if d else None
