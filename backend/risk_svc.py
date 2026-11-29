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
