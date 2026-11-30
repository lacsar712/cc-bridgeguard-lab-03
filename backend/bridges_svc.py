"""跨链桥路由配置。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/bridges", tags=["bridges"])


class BridgeBody(BaseModel):
    bridge_code: str = Field(min_length=2, max_length=32)
    title: str
    src_chain_id: int
    dst_chain_id: int
    daily_cap_wei: str = "0"
    status: str = "open"
    challenge_hours: int = 72
    note: str = ""


@router.get("")
def list_bridges(user=Depends(current_user)):
    with connect() as conn:
        bridges = rows_to_list(
            conn.execute(
                "SELECT b.*, sc.display_name src_name, dc.display_name dst_name "
                "FROM bridges b JOIN chains sc ON sc.id=b.src_chain_id "
                "JOIN chains dc ON dc.id=b.dst_chain_id ORDER BY b.id"
            ).fetchall()
        )
        # 桥控页满期释放闸门聚合：各桥下挑战未满期意图数（跨表联查账实同票）
        for b in bridges:
            blocked = conn.execute(
                "SELECT COUNT(*) c FROM lock_intents li "
                "JOIN challenge_locks cl ON cl.intent_id=li.id "
                "WHERE li.bridge_id=? AND cl.status='active' AND cl.ends_at > ?",
                (b["id"], time.time()),
            ).fetchone()["c"]
            b["period_release_blocked"] = blocked
        return bridges


@router.post("")
def create_bridge(body: BridgeBody, user=Depends(require_roles("admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM bridges WHERE bridge_code=?", (body.bridge_code,)).fetchone():
            raise HTTPException(409, "桥码重复")
        cur = conn.execute(
            "INSERT INTO bridges(bridge_code,title,src_chain_id,dst_chain_id,daily_cap_wei,status,challenge_hours,note)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (
                body.bridge_code,
                body.title,
                body.src_chain_id,
                body.dst_chain_id,
                body.daily_cap_wei,
                body.status,
                body.challenge_hours,
                body.note,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM bridges WHERE id=?", (cur.lastrowid,)).fetchone()
        return row_to_dict(row)
