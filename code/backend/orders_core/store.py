"""Persistencia de órdenes sobre la misma tabla única de Tanda Clara (sin Scan).

Ítems (pk / sk):
  ORDER#<oid>                  META                   orden completa (fuente de verdad)
  STORE#<storeId>              ORDER#<ts:012d>#<oid>  índice por tienda (resumen; se actualiza en cada transición)
  STOREREF#<storeId>#<ref>     META                   candado de idempotencia (store, reference) -> orderId

El repo de `tanda_core` (agente B) solo expone put_doc/get_doc; este adaptador usa además PutItem condicional
y Query por rango (sin Scan ni DeleteItem: el IAM de las Lambdas solo permite Get/BatchGet/Query/
ConditionCheck/Put/UpdateItem). Habla directo con InMemoryRepo.docs o con la tabla boto3 de DynamoRepo.
"""
from __future__ import annotations

import base64
from typing import Optional


def _b64e(s: str) -> str:
    return base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")


def _b64d(s: str) -> str:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)).decode()


def index_sk(created_at: int, oid: str) -> str:
    return f"ORDER#{int(created_at):012d}#{oid}"


class OrdersStore:
    def __init__(self, repo):
        self.repo = repo
        self._table = getattr(repo, "t", None)  # DynamoRepo
        self._mem = getattr(repo, "docs", None) if self._table is None else None  # InMemoryRepo

    # --------------------------------------------------------------- básicos
    def get(self, pk: str, sk: str) -> Optional[dict]:
        return self.repo.get_doc(pk, sk)

    def put(self, pk: str, sk: str, kind: str, item: dict) -> None:
        self.repo.put_doc(pk, sk, kind, item)

    def put_unique(self, pk: str, sk: str, kind: str, item: dict) -> bool:
        if hasattr(self.repo, "put_doc_unique"):
            return self.repo.put_doc_unique(pk, sk, kind, item)
        if self._table is not None:
            return self.repo._put(pk, sk, kind, item, unique=True)
        if (pk, sk) in self._mem:
            return False
        self._mem[(pk, sk)] = dict(item)
        return True

    def replace_if(self, pk: str, sk: str, kind: str, item: dict, field: str, expected) -> bool:
        """Sobrescribe solo si el ítem actual tiene `field == expected` (evita pisar a otro proceso)."""
        if self._table is not None:
            try:
                self._table.put_item(Item={"pk": pk, "sk": sk, "kind": kind, **item},
                                     ConditionExpression="#f = :v",
                                     ExpressionAttributeNames={"#f": field}, ExpressionAttributeValues={":v": expected})
                return True
            except self._table.meta.client.exceptions.ConditionalCheckFailedException:
                return False
        cur = self._mem.get((pk, sk))
        if not cur or cur.get(field) != expected:
            return False
        self._mem[(pk, sk)] = dict(item)
        return True

    def release(self, pk: str, sk: str, kind: str, owner) -> None:
        """Libera un candado SIN DeleteItem (el IAM de las Lambdas no lo permite): lo marca `released`,
        solo si sigue siendo nuestro."""
        self.replace_if(pk, sk, kind, {"order_id": owner, "state": "released"}, "order_id", owner)

    # -------------------------------------------------------- índice tienda
    def query_store(self, store_id: str, *, ts_from: int, ts_to: int, limit: int, cursor: Optional[str],
                    status: Optional[str]) -> tuple:
        """Órdenes de una tienda, más recientes primero, en [ts_from, ts_to]. Devuelve (items, next_cursor).
        El filtro por estado se aplica tras la Query (puede leer más ítems de los que devuelve)."""
        pk = f"STORE#{store_id}"
        lo, hi = index_sk(ts_from, ""), index_sk(ts_to, "￿")
        if cursor:
            after = _b64d(cursor)
            if not after.startswith("ORDER#"):
                raise ValueError("cursor")
            hi = min(hi, after)
        out, last = [], None
        if self._table is not None:
            from boto3.dynamodb.conditions import Key
            from tanda_core.repo import _clean
            kwargs = {"KeyConditionExpression": Key("pk").eq(pk) & Key("sk").between(lo, hi),
                      "ScanIndexForward": False, "Limit": max(limit, 25)}
            while len(out) < limit:
                res = self._table.query(**kwargs)
                for it in res.get("Items", []):
                    if it["sk"] == hi and cursor:
                        continue  # el cursor es exclusivo
                    last = it["sk"]
                    it = _clean(it)
                    if not status or it.get("status") == status:
                        out.append(it)
                        if len(out) >= limit:
                            break
                if len(out) >= limit or "LastEvaluatedKey" not in res:
                    if "LastEvaluatedKey" not in res and len(out) < limit:
                        last = None
                    break
                kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]
        else:
            keys = sorted((sk for (p, sk) in self._mem if p == pk and lo <= sk <= hi and not (cursor and sk == hi)),
                          reverse=True)
            for i, sk in enumerate(keys):
                it = dict(self._mem[(pk, sk)])
                if not status or it.get("status") == status:
                    out.append(it)
                    if len(out) >= limit:
                        last = sk if i < len(keys) - 1 else None
                        break
        for it in out:
            for k in ("pk", "sk", "kind", "ttl"):
                it.pop(k, None)
        nxt = _b64e(last) if (last and len(out) >= limit) else None
        return out, nxt
