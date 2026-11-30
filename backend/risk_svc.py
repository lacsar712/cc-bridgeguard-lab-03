"""高风险意图旗标。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/risk", tags=["risk"])


class FlagBody(BaseModel):
    flag_code: str = Field(min_length=2, max_length=32)
    intent_id: int | None = None
    level: str = "medium"
    reason: str


@router.get("/flags")
def list_flags(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM risk_flags ORDER BY id DESC").fetchall())


@router.get("/period-release-gate")
def period_release_gate(user=Depends(current_user)):
    """风险旗标页：满期释放闸门视图（满期戳与释册号跨表联查，账实同票）。"""
    now = time.time()
    with connect() as conn:
        rows = rows_to_list(
            conn.execute(
                "SELECT li.id intent_id, li.intent_code, li.status intent_status, "
                "cl.id challenge_lock_id, cl.ends_at, cl.status challenge_status, "
                "ro.id release_order_id, ro.release_code, ro.status release_status "
                "FROM lock_intents li "
                "JOIN challenge_locks cl ON cl.intent_id=li.id "
                "LEFT JOIN release_orders ro ON ro.intent_id=li.id "
                "ORDER BY li.id, ro.id"
            ).fetchall()
        )
        out = []
        for r in rows:
            matured = r["challenge_status"] == "cleared" or (
                r["challenge_status"] == "active" and r["ends_at"] is not None and r["ends_at"] <= now
            )
            violation = (not matured) and r["release_status"] == "released"
            out.append(
                {
                    **r,
                    "challenge_matured": matured,
                    "violation": violation,
                    "level": "high" if violation else "info",
                    "reason": "挑战未满期仍存在 released 释册" if violation else "满期释放闸门正常",
                }
            )
        denies = rows_to_list(
            conn.execute(
                "SELECT code, actor, target, detail, created_at FROM audit_logs "
                "WHERE action='release.gate_deny' ORDER BY id DESC"
            ).fetchall()
        )
        return {"rows": out, "denied_attempts": denies}


@router.post("/flags")
def raise_flag(body: FlagBody, user=Depends(require_roles("admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM risk_flags WHERE flag_code=?", (body.flag_code,)).fetchone():
            raise HTTPException(409, "旗标重复")
        cur = conn.execute(
            "INSERT INTO risk_flags(flag_code,intent_id,level,reason,status,created_at,cleared_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (body.flag_code, body.intent_id, body.level, body.reason, "open", time.time(), None),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM risk_flags WHERE id=?", (cur.lastrowid,)).fetchone())
