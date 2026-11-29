"""目标链铸造凭证 — 正式证须先封存见证。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from policies import count_official_mints, require_attestation_sealed

router = APIRouter(prefix="/api/xchain/mint-vouchers", tags=["mint-vouchers"])


class MintBody(BaseModel):
    voucher_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    attestation_id: int
    dst_chain_id: int
    minted_amount: str = "0"
    note: str = ""


@router.get("")
def list_vouchers(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT m.*, i.intent_code FROM mint_vouchers m "
                "JOIN lock_intents i ON i.id=m.intent_id ORDER BY m.id DESC"
            ).fetchall()
        )


@router.get("/{voucher_id}")
def get_voucher(voucher_id: int, user=Depends(current_user)):
    with connect() as conn:
        row = conn.execute("SELECT * FROM mint_vouchers WHERE id=?", (voucher_id,)).fetchone()
        if not row:
            raise HTTPException(404, "凭证不存在")
        return row_to_dict(row)


@router.post("/official")
def mint_official(body: MintBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        before = count_official_mints(conn)
        att = require_attestation_sealed(conn, body.attestation_id)
        if att["intent_id"] != body.intent_id:
            raise HTTPException(409, "见证与锁定意图不匹配")
        if conn.execute("SELECT id FROM mint_vouchers WHERE voucher_code=?", (body.voucher_code,)).fetchone():
            raise HTTPException(409, "凭证号重复")
        intent = conn.execute("SELECT * FROM lock_intents WHERE id=?", (body.intent_id,)).fetchone()
        if not intent or intent["status"] not in ("locked", "minting"):
            raise HTTPException(409, "锁定意图状态不允许铸造")
        cur = conn.execute(
            "INSERT INTO mint_vouchers(voucher_code,intent_id,attestation_id,voucher_kind,status,dst_chain_id,"
            "minted_amount,minted_at,minted_by,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                body.voucher_code,
                body.intent_id,
                body.attestation_id,
                "official",
                "active",
                body.dst_chain_id,
                body.minted_amount or intent["amount_wei"],
                time.time(),
                user["username"],
                body.note,
            ),
        )
        vid = cur.lastrowid
        after = count_official_mints(conn)
        if after != before + 1:
            conn.rollback()
            raise HTTPException(500, "正式凭证计数异常")
        conn.execute("UPDATE lock_intents SET status='minting' WHERE id=?", (body.intent_id,))
        audit(conn, user["username"], "mint.official", body.voucher_code, body.minted_amount)
        record_change(conn, "mint_vouchers", vid, "voucher_kind", "", "official", user["username"])
        conn.commit()
        return get_voucher(vid, user)


@router.post("/shadow")
def mint_shadow(body: MintBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM mint_vouchers WHERE voucher_code=?", (body.voucher_code,)).fetchone():
            raise HTTPException(409, "凭证号重复")
        cur = conn.execute(
            "INSERT INTO mint_vouchers(voucher_code,intent_id,attestation_id,voucher_kind,status,dst_chain_id,"
            "minted_amount,minted_at,minted_by,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                body.voucher_code,
                body.intent_id,
                body.attestation_id,
                "shadow",
                "active",
                body.dst_chain_id,
                body.minted_amount,
                time.time(),
                user["username"],
                body.note,
            ),
        )
        conn.commit()
        return get_voucher(cur.lastrowid, user)
