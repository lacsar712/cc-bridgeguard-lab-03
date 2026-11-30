"""公链元数据台账。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/chains", tags=["chains"])


class ChainBody(BaseModel):
    chain_code: str = Field(min_length=2, max_length=24)
    display_name: str
    native_symbol: str
    finality_blocks: int = 12
    status: str = "active"
    rpc_hint: str = ""
    note: str = ""


@router.get("")
def list_chains(user=Depends(current_user)):
    with connect() as conn:
        chains = rows_to_list(conn.execute("SELECT * FROM chains ORDER BY id").fetchall())
        # 公链页满期释放闸门聚合：该原链上挑战未满期意图数
        for c in chains:
            blocked = conn.execute(
                "SELECT COUNT(*) c FROM lock_intents li "
                "JOIN challenge_locks cl ON cl.intent_id=li.id "
                "WHERE li.src_chain_id=? AND cl.status='active' AND cl.ends_at > ?",
                (c["id"], time.time()),
            ).fetchone()["c"]
            c["period_release_blocked"] = blocked
        return chains


@router.post("")
def create_chain(body: ChainBody, user=Depends(require_roles("admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM chains WHERE chain_code=?", (body.chain_code,)).fetchone():
            raise HTTPException(409, "链码重复")
        cur = conn.execute(
            "INSERT INTO chains(chain_code,display_name,native_symbol,finality_blocks,status,rpc_hint,note)"
            " VALUES(?,?,?,?,?,?,?)",
            (
                body.chain_code,
                body.display_name,
                body.native_symbol,
                body.finality_blocks,
                body.status,
                body.rpc_hint,
                body.note,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM chains WHERE id=?", (cur.lastrowid,)).fetchone()
        return row_to_dict(row)
