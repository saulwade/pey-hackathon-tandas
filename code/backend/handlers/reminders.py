"""Lambda programado (EventBridge cada hora): recordatorios push, sondeo de CLABEs y conciliación de rondas."""
from __future__ import annotations

from tanda_core.models import ROUND_COLLECTING

from . import wiring


def lambda_handler(event=None, context=None):
    svc = wiring.get_service()
    out = {"bank_synced": 0, "reminders": 0, "reconciled": 0}
    out["bank_synced"] = svc.sync_bank_accounts()
    out["reminders"] = len(svc.run_reminders())
    for t in svc.repo.list_active_tandas():
        r = svc.repo.get_round(t.id, t.current_round)
        if r and r.status == ROUND_COLLECTING:
            out["reconciled"] += svc.reconcile_round(t.id, r.number)
    return out
