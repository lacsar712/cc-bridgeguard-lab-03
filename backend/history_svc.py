"""变更时间线。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from auth import current_user
from db import connect, rows_to_list

router = APIRouter(prefix="/api/history", tags=["history"])

@router.get("/timeline")
def timeline(user=Depends(current_user), limit: int = Query(100, le=500)):
    with connect() as conn:
        changes = rows_to_list(
            conn.execute(
                "SELECT * FROM change_history ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        )
        audits = rows_to_list(
            conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        )
        return {"changes": changes, "audits": audits}


@router.get("/entity/{entity_type}/{entity_id}")
def entity_history(entity_type: str, entity_id: int, user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT * FROM change_history WHERE entity_type=? AND entity_id=? ORDER BY id",
                (entity_type, entity_id),
            ).fetchall()
        )


@router.get("/period-release-ledger")
def period_release_ledger(user=Depends(current_user)):
    """满期释放当班册：满期戳与原链释册逐意图勾对（意图号对照，秘书单列）。"""
    with connect() as conn:
        ledger = rows_to_list(
            conn.execute(
                "SELECT li.id intent_id, li.intent_code, cl.lock_code, cl.ends_at, cl.status challenge_status, "
                "ro.release_code, ro.status release_status, ro.released_at, ro.tx_ref "
                "FROM lock_intents li "
                "JOIN challenge_locks cl ON cl.intent_id=li.id "
                "LEFT JOIN release_orders ro ON ro.intent_id=li.id "
                "ORDER BY li.id, ro.id"
            ).fetchall()
        )
        denied = rows_to_list(
            conn.execute(
                "SELECT target AS release_code, actor, detail, created_at FROM audit_logs "
                "WHERE action='release.gate_deny' ORDER BY id DESC"
            ).fetchall()
        )
        mutex = rows_to_list(
            conn.execute(
                "SELECT resource_key, holder, action, reason, created_at FROM lock_events "
                "WHERE resource_key LIKE 'period-release-mutex:%' ORDER BY id"
            ).fetchall()
        )
        return {"ledger": ledger, "denied": denied, "mutex_events": mutex}