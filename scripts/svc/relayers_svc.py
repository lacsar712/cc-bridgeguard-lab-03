"""中继节点心跳与路由。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/relayers", tags=["relayers"])


class HeartbeatBody(BaseModel):
    relayer_id: int
    status: str = "online"


@router.get("")
def list_relayers(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT r.*, b.bridge_code FROM relayers r JOIN bridges b ON b.id=r.bridge_id ORDER BY r.id"
            ).fetchall()
        )


@router.post("/heartbeat")
def heartbeat(body: HeartbeatBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        row = conn.execute("SELECT * FROM relayers WHERE id=?", (body.relayer_id,)).fetchone()
        if not row:
            raise HTTPException(404, "中继不存在")
        conn.execute(
            "UPDATE relayers SET status=?, last_heartbeat=? WHERE id=?",
            (body.status, time.time(), body.relayer_id),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM relayers WHERE id=?", (body.relayer_id,)).fetchone())
