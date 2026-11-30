"""原链锁定意图登记。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from policies import challenge_period_cleared, guard_write_path

router = APIRouter(prefix="/api/xchain/lock-intents", tags=["lock-intents"])


class IntentBody(BaseModel):
    intent_code: str = Field(min_length=2, max_length=40)
    bridge_id: int
    src_chain_id: int
    asset_symbol: str
    amount_wei: str
    depositor: str
    dst_recipient: str = ""
    note: str = ""


@router.get("")
def list_intents(user=Depends(current_user)):
    with connect() as conn:
        rows = rows_to_list(
            conn.execute(
                "SELECT li.*, b.title bridge_title FROM lock_intents li "
                "JOIN bridges b ON b.id=li.bridge_id ORDER BY li.id DESC"
            ).fetchall()
        )
        # 锁定意图页带满期释放状态：与释放页/满期戳页同票
        for row in rows:
            chal = conn.execute(
                "SELECT * FROM challenge_locks WHERE intent_id=? ORDER BY id DESC LIMIT 1",
                (row["id"],),
            ).fetchone()
            if chal is None:
                row["challenge_ends_at"] = None
                row["challenge_matured"] = None
            else:
                row["challenge_ends_at"] = chal["ends_at"]
                row["challenge_matured"] = challenge_period_cleared(conn, chal["id"])
        return rows


@router.post("")
def create_intent(body: IntentBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM lock_intents WHERE intent_code=?", (body.intent_code,)).fetchone():
            raise HTTPException(409, "意图号重复")
        cur = conn.execute(
            "INSERT INTO lock_intents(intent_code,bridge_id,src_chain_id,asset_symbol,amount_wei,depositor,"
            "status,locked_at,dst_recipient,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                body.intent_code,
                body.bridge_id,
                body.src_chain_id,
                body.asset_symbol,
                body.amount_wei,
                body.depositor,
                "draft",
                None,
                body.dst_recipient,
                body.note,
            ),
        )
        conn.commit()
        return get_intent(cur.lastrowid, user)


@router.get("/{intent_id}")
def get_intent(intent_id: int, user=Depends(current_user)):
    with connect() as conn:
        row = conn.execute("SELECT * FROM lock_intents WHERE id=?", (intent_id,)).fetchone()
        if not row:
            raise HTTPException(404, "意图不存在")
        return row_to_dict(row)


@router.post("/{intent_id}/lock")
def lock_on_origin(intent_id: int, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        guard_write_path(conn, f"intent:{intent_id}", user["username"])
        row = conn.execute("SELECT * FROM lock_intents WHERE id=?", (intent_id,)).fetchone()
        if not row:
            raise HTTPException(404, "意图不存在")
        if row["status"] != "draft":
            raise HTTPException(409, "仅草案可锁定原链")
        conn.execute(
            "UPDATE lock_intents SET status='locked', locked_at=? WHERE id=?",
            (time.time(), intent_id),
        )
        record_change(conn, "lock_intents", intent_id, "status", "draft", "locked", user["username"])
        audit(conn, user["username"], "intent.lock", row["intent_code"], row["amount_wei"])
        conn.commit()
        return get_intent(intent_id, user)
