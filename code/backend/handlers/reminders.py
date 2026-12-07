"""Lambda programado (EventBridge cada hora): recordatorios push, sondeo de CLABEs y conciliación de rondas.
Cada paso es independiente: si uno falla (p.ej. Pey caído) se loguea sin PII y los demás siguen."""
from __future__ import annotations

from tanda_core.logs import log
from tanda_core.models import ROUND_COLLECTING

from . import wiring


def lambda_handler(event=None, context=None):
    svc = wiring.get_service()
    out = {"bank_synced": 0, "reminders": 0, "reconciled": 0, "errors": 0}
    try:
        out["bank_synced"] = svc.sync_bank_accounts()
    except Exception as exc:  # noqa: BLE001
        out["errors"] += 1
        log("job_step_failed", "error", step="sync_bank_accounts", errorType=type(exc).__name__)
    try:
        out["reminders"] = len(svc.run_reminders())
    except Exception as exc:  # noqa: BLE001
        out["errors"] += 1
        log("job_step_failed", "error", step="run_reminders", errorType=type(exc).__name__)
    for t in svc.repo.list_active_tandas():
        try:
            r = svc.repo.get_round(t.id, t.current_round)
            if r and r.status == ROUND_COLLECTING:
                out["reconciled"] += svc.reconcile_round(t.id, r.number)
        except Exception as exc:  # noqa: BLE001
            out["errors"] += 1
            log("job_step_failed", "error", step="reconcile_round", tanda=t.id, errorType=type(exc).__name__)
    log("scheduled_job", **out)
    return out
