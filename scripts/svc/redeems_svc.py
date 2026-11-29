"""赎回册回写 — 须挑战期锁。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from policies import require_challenge_active

router = APIRouter(prefix="/api/xchain/redeem-books", tags=["redeem-books"])


class RedeemBody(BaseModel):
    book_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    challenge_lock_id: int
    mint_voucher_id: int
    redeem_amount: str = "0"
    note: str = ""


@router.get("")
def list_books(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM redeem_books ORDER BY id DESC").fetchall())


@router.post("/post")
def post_redeem_book(body: RedeemBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        before = conn.execute("SELECT COUNT(*) c FROM redeem_books WHERE status='posted'").fetchone()["c"]
        chal = require_challenge_active(conn, body.intent_id)
        if chal["id"] != body.challenge_lock_id:
            raise HTTPException(409, "挑战锁与意图不匹配")
        mint = conn.execute(
            "SELECT * FROM mint_vouchers WHERE id=? AND voucher_kind='official' AND status='active'",
            (body.mint_voucher_id,),
        ).fetchone()
        if not mint or mint["intent_id"] != body.intent_id:
            raise HTTPException(409, "须持有效正式凭证")
        if conn.execute("SELECT id FROM redeem_books WHERE book_code=?", (body.book_code,)).fetchone():
            raise HTTPException(409, "册号重复")
        cur = conn.execute(
            "INSERT INTO redeem_books(book_code,intent_id,challenge_lock_id,mint_voucher_id,status,redeem_amount,"
            "posted_at,posted_by,note) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                body.book_code,
                body.intent_id,
                body.challenge_lock_id,
                body.mint_voucher_id,
                "posted",
                body.redeem_amount or mint["minted_amount"],
                time.time(),
                user["username"],
                body.note,
            ),
        )
        bid = cur.lastrowid
        after = conn.execute("SELECT COUNT(*) c FROM redeem_books WHERE status='posted'").fetchone()["c"]
        if after != before + 1:
            conn.rollback()
            raise HTTPException(500, "赎回册计数异常")
        conn.execute("UPDATE lock_intents SET status='redeeming' WHERE id=?", (body.intent_id,))
        audit(conn, user["username"], "redeem.post", body.book_code, body.redeem_amount)
        record_change(conn, "redeem_books", bid, "status", "draft", "posted", user["username"])
        conn.commit()
        row = conn.execute("SELECT * FROM redeem_books WHERE id=?", (bid,)).fetchone()
        return row_to_dict(row)


@router.post("/shadow")
def shadow_redeem(body: RedeemBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM redeem_books WHERE book_code=?", (body.book_code,)).fetchone():
            raise HTTPException(409, "册号重复")
        cur = conn.execute(
            "INSERT INTO redeem_books(book_code,intent_id,challenge_lock_id,mint_voucher_id,status,redeem_amount,"
            "posted_at,posted_by,note) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                body.book_code,
                body.intent_id,
                body.challenge_lock_id,
                body.mint_voucher_id,
                "draft",
                body.redeem_amount,
                None,
                user["username"],
                body.note,
            ),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM redeem_books WHERE id=?", (cur.lastrowid,)).fetchone())
