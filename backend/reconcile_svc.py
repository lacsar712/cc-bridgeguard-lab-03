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
