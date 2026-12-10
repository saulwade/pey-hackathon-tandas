"""Repositorios: InMemoryRepo (tests/dev) y DynamoRepo (producción, tabla única).

Diseño de tabla única `pk`/`sk`:
  TANDA#<id>   META | MEMBER#<id> | ROUND#<nn> | CONTRIB#<nn>#<memberId> | EVENT#<ts>#<rand>
               CLAIM#SLOT#<nn> | CLAIM#PHONE#<sha256> (reserva única de lugar/celular al unirse; owner="" = libre)
  WEBHOOK#<webhook-id> META      (idempotencia de webhooks, con `ttl`)
  TX#<transactionId>   META      (un pago de Pey solo puede acreditarse una vez)
  RL#<bucket:hash>     W#<inicio de ventana>  (contador de límite de intentos, con `ttl`)
GSI `GSI1` (ver docs/CONTRACTS.md): el ítem META de cada tanda lleva
  gsi1pk = "TANDA_STATUS#<status>", gsi1sk = "<created_at:012d>#<id>"  -> `list_tandas` hace Query, no Scan.
Escrituras condicionales (carreras de webhooks/confirmaciones):
  put_contribution(c, unless_status=...) y put_round(r, expected_status=...) devuelven False si la condición falla.
"""
from __future__ import annotations

import secrets
import time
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


_INTERNAL = ("pk", "sk", "kind", "ttl", "gsi1pk", "gsi1sk")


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
        self.counters: dict = {}
        self.claims: dict = {}

    def put_doc(self, pk: str, sk: str, kind: str, item: dict): self.docs[(pk, sk)] = dict(item)
    def get_doc(self, pk: str, sk: str) -> Optional[dict]:
        d = self.docs.get((pk, sk))
        return dict(d) if d else None

    # tandas
    def put_tanda(self, t: Tanda, *, expected_status: Optional[str] = None) -> bool:
        cur = self.tandas.get(t.id)
        if expected_status is not None and (cur is None or cur["status"] != expected_status):
            return False
        self.tandas[t.id] = item_of(t)
        return True
    def get_tanda(self, tid: str) -> Optional[Tanda]:
        d = self.tandas.get(tid)
        return Tanda(**d) if d else None
    def list_active_tandas(self) -> list:
        return self.list_tandas(("active",))
    def list_tandas(self, statuses) -> list:
        out = [Tanda(**d) for d in self.tandas.values() if d["status"] in statuses]
        return sorted(out, key=lambda t: (t.created_at, t.id))

    # members
    def put_member(self, m: Member): self.members[(m.tanda_id, m.id)] = item_of(m)
    def get_member(self, tid: str, mid: str) -> Optional[Member]:
        d = self.members.get((tid, mid))
        return Member(**d) if d else None
    def list_members(self, tid: str) -> list:
        ms = [Member(**d) for (t, _), d in self.members.items() if t == tid]
        return sorted(ms, key=lambda m: m.slot)
    def bump_token_gen(self, tid: str, mid: str) -> Optional[int]:
        d = self.members.get((tid, mid))
        if not d:
            return None
        d["token_gen"] = int(d.get("token_gen") or 0) + 1
        return d["token_gen"]
    def set_member_bank_status(self, tid: str, mid: str, status: str) -> None:
        if (tid, mid) in self.members:
            self.members[(tid, mid)]["bank_status"] = status
    def set_organizer_if_empty(self, tid: str, mid: str) -> bool:
        d = self.tandas.get(tid)
        if not d or d.get("organizer_member_id"):
            return False
        d["organizer_member_id"] = mid
        return True

    # reservas únicas (lugar / celular) al unirse
    def claim(self, tid: str, name: str, owner: str, now: int, *, replace_owner: Optional[str] = None) -> bool:
        cur = self.claims.get((tid, name))
        free = cur is None or not cur["owner"]
        if not (free or (replace_owner is not None and cur["owner"] == replace_owner)):
            return False
        self.claims[(tid, name)] = {"owner": owner, "at": int(now)}
        return True
    def get_claim(self, tid: str, name: str) -> Optional[dict]:
        c = self.claims.get((tid, name))
        return dict(c) if c else None
    def release_claim(self, tid: str, name: str, owner: str) -> None:
        cur = self.claims.get((tid, name))
        if cur and cur["owner"] == owner:
            cur["owner"] = ""

    # rounds
    def put_round(self, r: Round, *, expected_status: Optional[str] = None) -> bool:
        cur = self.rounds.get((r.tanda_id, r.number))
        if expected_status is not None and (cur is None or cur["status"] != expected_status):
            return False
        self.rounds[(r.tanda_id, r.number)] = item_of(r)
        return True
    def get_round(self, tid: str, n: int) -> Optional[Round]:
        d = self.rounds.get((tid, n))
        return Round(**d) if d else None
    def list_rounds(self, tid: str) -> list:
        rs = [Round(**d) for (t, _), d in self.rounds.items() if t == tid]
        return sorted(rs, key=lambda r: r.number)

    # contributions
    def put_contribution(self, c: Contribution, *, unless_status: Optional[str] = None) -> bool:
        cur = self.contribs.get((c.tanda_id, c.round, c.member_id))
        if unless_status is not None and cur is not None and cur["status"] == unless_status:
            return False
        self.contribs[(c.tanda_id, c.round, c.member_id)] = item_of(c)
        return True
    def update_contribution(self, tid: str, n: int, mid: str, fields: dict, *, unless_status: Optional[str] = None,
                            expect: Optional[dict] = None) -> bool:
        cur = self.contribs.get((tid, n, mid))
        if cur is None or (unless_status is not None and cur["status"] == unless_status):
            return False
        if any(cur.get(k) != val for k, val in (expect or {}).items()):
            return False
        cur.update(fields)
        return True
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

    # límite de intentos
    def incr_counter(self, key: str, window_start: int, *, ttl: int) -> int:
        k = (key, window_start)
        self.counters[k] = self.counters.get(k, 0) + 1
        return self.counters[k]
    def get_counter(self, key: str, window_start: int) -> int:
        return self.counters.get((key, window_start), 0)


class DynamoRepo:
    def __init__(self, table):
        self.t = table

    # helpers
    def _put(self, pk: str, sk: str, kind: str, item: dict, *, ttl: Optional[int] = None, unique: bool = False,
             extra: Optional[dict] = None, condition: Optional[dict] = None) -> bool:
        body = {"pk": pk, "sk": sk, "kind": kind, **item, **(extra or {})}
        if ttl:
            body["ttl"] = ttl
        kwargs = {"Item": body}
        if unique:
            kwargs["ConditionExpression"] = "attribute_not_exists(pk)"
        if condition:
            kwargs.update(condition)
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
        for k in _INTERNAL:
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
            for k in _INTERNAL:
                it.pop(k, None)
            out.append(it)
        return out

    # tandas
    @staticmethod
    def gsi1_keys(t: Tanda) -> dict:
        return {"gsi1pk": f"TANDA_STATUS#{t.status}", "gsi1sk": f"{int(t.created_at):012d}#{t.id}"}

    def put_tanda(self, t: Tanda, *, expected_status: Optional[str] = None) -> bool:
        """Escribe META y mantiene gsi1pk/gsi1sk en sincronía con `status`."""
        cond = None
        if expected_status is not None:
            cond = {"ConditionExpression": "#s = :exp", "ExpressionAttributeNames": {"#s": "status"},
                    "ExpressionAttributeValues": {":exp": expected_status}}
        return self._put(f"TANDA#{t.id}", "META", "tanda", item_of(t), extra=self.gsi1_keys(t), condition=cond)
    def get_tanda(self, tid: str) -> Optional[Tanda]:
        d = self._get(f"TANDA#{tid}", "META")
        return Tanda(**d) if d else None
    def list_active_tandas(self) -> list:
        return self.list_tandas(("active",))
    def list_tandas(self, statuses) -> list:
        """Query al GSI1 por cada estado (sin Scan), paginado."""
        from boto3.dynamodb.conditions import Key
        out = []
        for status in statuses:
            kwargs = {"IndexName": "GSI1", "KeyConditionExpression": Key("gsi1pk").eq(f"TANDA_STATUS#{status}")}
            while True:
                res = self.t.query(**kwargs)
                for it in res.get("Items", []):
                    it = _clean(it)
                    for k in _INTERNAL:
                        it.pop(k, None)
                    out.append(Tanda(**it))
                if "LastEvaluatedKey" not in res:
                    break
                kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]
        return sorted(out, key=lambda t: (t.created_at, t.id))

    # members
    def put_member(self, m: Member): self._put(f"TANDA#{m.tanda_id}", f"MEMBER#{m.id}", "member", item_of(m))
    def get_member(self, tid: str, mid: str) -> Optional[Member]:
        d = self._get(f"TANDA#{tid}", f"MEMBER#{mid}")
        return Member(**d) if d else None
    def list_members(self, tid: str) -> list:
        return sorted((Member(**d) for d in self._query(f"TANDA#{tid}", "MEMBER#")), key=lambda m: m.slot)

    def _update(self, pk: str, sk: str, **kwargs):
        try:
            return self.t.update_item(Key={"pk": pk, "sk": sk}, **kwargs)
        except self.t.meta.client.exceptions.ConditionalCheckFailedException:
            return None

    def bump_token_gen(self, tid: str, mid: str) -> Optional[int]:
        """ADD atómico: dos rotaciones simultáneas dan generaciones distintas y no pisan otros campos del miembro."""
        res = self._update(f"TANDA#{tid}", f"MEMBER#{mid}", UpdateExpression="ADD #g :one",
                           ConditionExpression="attribute_exists(pk)", ExpressionAttributeNames={"#g": "token_gen"},
                           ExpressionAttributeValues={":one": 1}, ReturnValues="UPDATED_NEW")
        return int(res["Attributes"]["token_gen"]) if res else None

    def set_member_bank_status(self, tid: str, mid: str, status: str) -> None:
        self._update(f"TANDA#{tid}", f"MEMBER#{mid}", UpdateExpression="SET #b = :b",
                     ConditionExpression="attribute_exists(pk)", ExpressionAttributeNames={"#b": "bank_status"},
                     ExpressionAttributeValues={":b": status})

    def set_organizer_if_empty(self, tid: str, mid: str) -> bool:
        res = self._update(f"TANDA#{tid}", "META", UpdateExpression="SET #o = :m",
                           ConditionExpression="attribute_exists(pk) AND (attribute_not_exists(#o) OR #o = :e)",
                           ExpressionAttributeNames={"#o": "organizer_member_id"},
                           ExpressionAttributeValues={":m": mid, ":e": ""})
        return res is not None

    # reservas únicas (lugar / celular) al unirse
    def claim(self, tid: str, name: str, owner: str, now: int, *, replace_owner: Optional[str] = None) -> bool:
        cond = "attribute_not_exists(pk) OR #o = :e"
        values = {":e": ""}
        if replace_owner is not None:
            cond += " OR #o = :r"
            values[":r"] = replace_owner
        return self._put(f"TANDA#{tid}", f"CLAIM#{name}", "claim", {"owner": owner, "at": int(now)},
                         condition={"ConditionExpression": cond, "ExpressionAttributeNames": {"#o": "owner"},
                                    "ExpressionAttributeValues": values})
    def get_claim(self, tid: str, name: str) -> Optional[dict]:
        return self._get(f"TANDA#{tid}", f"CLAIM#{name}")
    def release_claim(self, tid: str, name: str, owner: str) -> None:
        self._put(f"TANDA#{tid}", f"CLAIM#{name}", "claim", {"owner": "", "at": 0},
                  condition={"ConditionExpression": "#o = :me", "ExpressionAttributeNames": {"#o": "owner"},
                             "ExpressionAttributeValues": {":me": owner}})

    # rounds
    def put_round(self, r: Round, *, expected_status: Optional[str] = None) -> bool:
        cond = None
        if expected_status is not None:
            cond = {"ConditionExpression": "#s = :exp", "ExpressionAttributeNames": {"#s": "status"},
                    "ExpressionAttributeValues": {":exp": expected_status}}
        return self._put(f"TANDA#{r.tanda_id}", f"ROUND#{r.number:03d}", "round", item_of(r), condition=cond)
    def get_round(self, tid: str, n: int) -> Optional[Round]:
        d = self._get(f"TANDA#{tid}", f"ROUND#{n:03d}")
        return Round(**d) if d else None
    def list_rounds(self, tid: str) -> list:
        return sorted((Round(**d) for d in self._query(f"TANDA#{tid}", "ROUND#")), key=lambda r: r.number)

    # contributions
    def put_contribution(self, c: Contribution, *, unless_status: Optional[str] = None) -> bool:
        cond = None
        if unless_status is not None:
            cond = {"ConditionExpression": "attribute_not_exists(pk) OR #s <> :st", "ExpressionAttributeNames": {"#s": "status"},
                    "ExpressionAttributeValues": {":st": unless_status}}
        return self._put(f"TANDA#{c.tanda_id}", f"CONTRIB#{c.round:03d}#{c.member_id}", "contribution", item_of(c), condition=cond)
    def update_contribution(self, tid: str, n: int, mid: str, fields: dict, *, unless_status: Optional[str] = None,
                            expect: Optional[dict] = None) -> bool:
        """UpdateItem por campos (no PutItem de una copia vieja): un proceso lento (recordatorio, webhook) ya no borra
        el QR que otro acaba de crear. `expect` = {campo: valor} exigidos (None = ausente/nulo); False si no se cumple."""
        names, values, sets = {}, {}, []
        for i, (k, val) in enumerate(fields.items()):
            names[f"#f{i}"], values[f":v{i}"] = k, val
            sets.append(f"#f{i} = :v{i}")
        if not sets:
            return True
        conds = ["attribute_exists(pk)"]
        if unless_status is not None:
            names["#s"], values[":st"] = "status", unless_status
            conds.append("#s <> :st")
        for i, (k, val) in enumerate((expect or {}).items()):
            names[f"#e{i}"] = k
            if val is None:
                values[":nulltype"] = "NULL"
                conds.append(f"(attribute_not_exists(#e{i}) OR attribute_type(#e{i}, :nulltype))")
            else:
                values[f":e{i}"] = val
                conds.append(f"#e{i} = :e{i}")
        res = self._update(f"TANDA#{tid}", f"CONTRIB#{n:03d}#{mid}", UpdateExpression="SET " + ", ".join(sets),
                           ConditionExpression=" AND ".join(conds), ExpressionAttributeNames=names,
                           ExpressionAttributeValues=values)
        return res is not None
    def get_contribution(self, tid: str, n: int, mid: str) -> Optional[Contribution]:
        d = self._get(f"TANDA#{tid}", f"CONTRIB#{n:03d}#{mid}")
        return Contribution(**d) if d else None
    def list_contributions(self, tid: str, n: int) -> list:
        return [Contribution(**d) for d in self._query(f"TANDA#{tid}", f"CONTRIB#{n:03d}#")]

    # events
    def append_event(self, e: Event):
        # sufijo time_ns: conserva el orden de inserción entre eventos del mismo segundo
        self._put(f"TANDA#{e.tanda_id}", f"EVENT#{e.ts:012d}#{time.time_ns():020d}{secrets.token_hex(2)}", "event", item_of(e))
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

    # límite de intentos (contador atómico con ttl; DynamoDB borra las ventanas viejas)
    def incr_counter(self, key: str, window_start: int, *, ttl: int) -> int:
        res = self.t.update_item(
            Key={"pk": f"RL#{key}", "sk": f"W#{window_start}"},
            UpdateExpression="ADD #c :one SET #k = :kind, #t = :ttl",
            ExpressionAttributeNames={"#c": "count", "#k": "kind", "#t": "ttl"},
            ExpressionAttributeValues={":one": 1, ":kind": "ratelimit", ":ttl": ttl},
            ReturnValues="UPDATED_NEW")
        return int(res["Attributes"]["count"])

    def get_counter(self, key: str, window_start: int) -> int:
        it = self.t.get_item(Key={"pk": f"RL#{key}", "sk": f"W#{window_start}"}).get("Item")
        return int(it.get("count", 0)) if it else 0
