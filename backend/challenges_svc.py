"""挑战期锁 — 赎回与释放前哨。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from policies import challenge_period_cleared

router = APIRouter(prefix="/api/xchain/challenge-locks", tags=["challenge-locks"])


class ChallengeBody(BaseModel):
    lock_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    hours: int = 72
    note: str = ""


@router.get("")
def list_challenges(user=Depends(current_user)):
    with connect() as conn:
        rows = rows_to_list(
            conn.execute("SELECT * FROM challenge_locks ORDER BY id DESC").fetchall()
        )
        # 满期戳页与原链释放页同票：逐锁回传 release_ready，未满期不得亮绿灯
        for row in rows:
            row["release_ready"] = challenge_period_cleared(conn, row["id"])
        return rows


@router.post("")
def open_challenge(body: ChallengeBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        intent = conn.execute("SELECT * FROM lock_intents WHERE id=?", (body.intent_id,)).fetchone()
        if not intent:
            raise HTTPException(404, "意图不存在")
        if intent["status"] not in ("minting", "redeeming", "locked"):
            raise HTTPException(409, "意图阶段不可开挑战期")
        if conn.execute("SELECT id FROM challenge_locks WHERE lock_code=?", (body.lock_code,)).fetchone():
            raise HTTPException(409, "挑战锁号重复")
        started = time.time()
        ends = started + body.hours * 3600
        cur = conn.execute(
            "INSERT INTO challenge_locks(lock_code,intent_id,status,started_at,ends_at,locked_by,note)"
            " VALUES(?,?,?,?,?,?,?)",
            (body.lock_code, body.intent_id, "active", started, ends, user["username"], body.note),
        )
        audit(conn, user["username"], "challenge.open", body.lock_code, f"{body.hours}h")
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM challenge_locks WHERE id=?", (cur.lastrowid,)).fetchone())


@router.post("/{lock_id}/clear")
def clear_challenge(lock_id: int, user=Depends(require_roles("admin"))):
    with connect() as conn:
        row = conn.execute("SELECT * FROM challenge_locks WHERE id=?", (lock_id,)).fetchone()
        if not row:
            raise HTTPException(404, "挑战锁不存在")
        if time.time() < row["ends_at"]:
            raise HTTPException(409, "挑战期未满不可清锁")
        conn.execute("UPDATE challenge_locks SET status='cleared' WHERE id=?", (lock_id,))
        record_change(conn, "challenge_locks", lock_id, "status", "active", "cleared", user["username"])
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM challenge_locks WHERE id=?", (lock_id,)).fetchone())
