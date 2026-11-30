"""桥两侧余额对账跑批。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/reconcile", tags=["reconcile"])


class ReconcileBody(BaseModel):
    run_code: str = Field(min_length=2, max_length=32)
    bridge_id: int
    note: str = ""


@router.get("/runs")
def list_runs(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM reconcile_runs ORDER BY id DESC").fetchall())


@router.get("/period-release")
def period_release_reconcile(user=Depends(current_user)):
    """满期戳与原链释册跨表联查：账实同票，列出未满期却 released 的违规释册。"""
    now = time.time()
    with connect() as conn:
        rows = rows_to_list(
            conn.execute(
                "SELECT ro.release_code, ro.intent_id, ro.status release_status, ro.released_at, "
                "cl.lock_code, cl.ends_at, cl.status challenge_status "
                "FROM release_orders ro "
                "JOIN challenge_locks cl ON cl.intent_id=ro.intent_id "
                "ORDER BY ro.id"
            ).fetchall()
        )
        mismatches = []
        for r in rows:
            matured = r["challenge_status"] == "cleared" or (
                r["challenge_status"] == "active" and r["ends_at"] is not None and r["ends_at"] <= now
            )
            if r["release_status"] == "released" and not matured:
                mismatches.append({**r, "kind": "immature_release"})
        return {
            "checked": len(rows),
            "mismatch_count": len(mismatches),
            "mismatches": mismatches,
            "same_ticket": len(mismatches) == 0,
        }


@router.post("/runs")
def start_run(body: ReconcileBody, user=Depends(require_roles("admin"))):
    with connect() as conn:
        bridge = conn.execute("SELECT id FROM bridges WHERE id=?", (body.bridge_id,)).fetchone()
        if not bridge:
            raise HTTPException(404, "桥不存在")
        intents = conn.execute(
            "SELECT COUNT(*) c FROM lock_intents WHERE bridge_id=?", (body.bridge_id,)
        ).fetchone()["c"]
        mints = conn.execute(
            "SELECT COUNT(*) c FROM mint_vouchers m JOIN lock_intents i ON i.id=m.intent_id "
            "WHERE i.bridge_id=? AND m.voucher_kind='official'",
            (body.bridge_id,),
        ).fetchone()["c"]
        mismatch = abs(intents - mints)
        cur = conn.execute(
            "INSERT INTO reconcile_runs(run_code,bridge_id,status,mismatch_count,started_at,finished_at,note)"
            " VALUES(?,?,?,?,?,?,?)",
            (body.run_code, body.bridge_id, "done", mismatch, time.time(), time.time(), body.note),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM reconcile_runs WHERE id=?", (cur.lastrowid,)).fetchone())
