"""见证封存 — 铸赎链路关口。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from policies import require_intent_open

router = APIRouter(prefix="/api/xchain/witnesses", tags=["witnesses"])


class WitnessBody(BaseModel):
    witness_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    relayer_id: int | None = None
    proof_digest: str = ""
    note: str = ""


@router.get("")
def list_witnesses(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT a.*, i.intent_code FROM attestations a "
                "JOIN lock_intents i ON i.id=a.intent_id ORDER BY a.id DESC"
            ).fetchall()
        )


@router.post("")
def open_witness(body: WitnessBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        require_intent_open(conn, body.intent_id)
        if conn.execute("SELECT id FROM attestations WHERE witness_code=?", (body.witness_code,)).fetchone():
            raise HTTPException(409, "见证号重复")
        cur = conn.execute(
            "INSERT INTO attestations(witness_code,intent_id,relayer_id,status,proof_digest,sealed_at,sealed_by,"
            "challenge_anchor,note) VALUES(?,?,?,?,?,?,?,?,?)",
            (body.witness_code, body.intent_id, body.relayer_id, "draft", body.proof_digest, None, None, "", body.note),
        )
        conn.commit()
        return get_witness(cur.lastrowid, user)


@router.get("/{witness_id}")
def get_witness(witness_id: int, user=Depends(current_user)):
    with connect() as conn:
        row = conn.execute("SELECT * FROM attestations WHERE id=?", (witness_id,)).fetchone()
        if not row:
            raise HTTPException(404, "见证不存在")
        return row_to_dict(row)


@router.post("/{witness_id}/seal")
def seal_witness(witness_id: int, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        row = conn.execute("SELECT * FROM attestations WHERE id=?", (witness_id,)).fetchone()
        if not row:
            raise HTTPException(404, "见证不存在")
        if row["status"] == "sealed":
            return row_to_dict(row)
        if row["status"] != "draft":
            raise HTTPException(409, "仅草案可封存")
        anchor = f"CH-{witness_id}-{int(time.time())}"
        conn.execute(
            "UPDATE attestations SET status='sealed', sealed_at=?, sealed_by=?, challenge_anchor=? WHERE id=?",
            (time.time(), user["username"], anchor, witness_id),
        )
        record_change(conn, "attestations", witness_id, "status", "draft", "sealed", user["username"])
        audit(conn, user["username"], "witness.seal", row["witness_code"], anchor)
        conn.commit()
        return get_witness(witness_id, user)
