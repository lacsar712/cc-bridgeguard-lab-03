"""原链释放令 — 须赎回册与挑战满期。

bridgeguard-03 主链路：挑战未满期禁止原链释放（甲侧整笔拒写回滚，唯一口径）。
- 未满期请求整笔拒写：release_orders 禁止落笔、lock_intents 禁止翻转，
  拒写留痕含满期戳 ends_at 与释册号 release_code 对照；
- 满期释放互斥 period-release-mutex:<intent_id>：并发双路仅一路可成，落败方零正式改；
- 满期戳与释册跨表同票对照（见 readiness / reconcile 联查）。
"""
from __future__ import annotations

import sqlite3
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import (
    audit,
    connect,
    connect_autocommit,
    row_to_dict,
    rows_to_list,
    record_change,
)
from locks import release as release_lock
from locks import try_acquire
from policies import challenge_period_cleared, require_redeem_posted

router = APIRouter(prefix="/api/xchain/origin-releases", tags=["origin-releases"])

MUTEX_PREFIX = "period-release-mutex"


class ReleaseBody(BaseModel):
    release_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    redeem_book_id: int
    challenge_lock_id: int
    tx_ref: str = ""
    note: str = ""


def mutex_key(intent_id: int) -> str:
    """满期释放互斥争用占位键（可稽核，见 lock_events.resource_key）。"""
    return f"{MUTEX_PREFIX}:{intent_id}"


def _evaluate_row(conn, intent_id: int) -> dict:
    """单意图释放就绪评估：满期戳未到则禁止亮绿灯（只读，不产生任何草案）。"""
    intent = conn.execute("SELECT * FROM lock_intents WHERE id=?", (intent_id,)).fetchone()
    if intent is None:
        return None
    chal = conn.execute(
        "SELECT * FROM challenge_locks WHERE intent_id=? ORDER BY id DESC LIMIT 1",
        (intent_id,),
    ).fetchone()
    book = conn.execute(
        "SELECT * FROM redeem_books WHERE intent_id=? AND status='posted' ORDER BY id DESC LIMIT 1",
        (intent_id,),
    ).fetchone()
    now = time.time()
    blockers: list[str] = []
    redeem_posted = book is not None
    challenge_matured = bool(chal is not None and challenge_period_cleared(conn, chal["id"]))
    if not redeem_posted:
        blockers.append("赎回册未入账")
    if chal is None:
        blockers.append("挑战期锁缺失")
    elif not challenge_matured:
        blockers.append("挑战未满期")
    ready = not blockers
    return {
        "intent_id": intent_id,
        "intent_code": intent["intent_code"],
        "status": intent["status"],
        "challenge_lock_id": chal["id"] if chal else None,
        "ends_at": chal["ends_at"] if chal else None,
        "redeem_book_id": book["id"] if book else None,
        "redeem_posted": redeem_posted,
        "challenge_matured": challenge_matured,
        "ready": ready,
        "release_green": ready,
        "blockers": blockers,
    }


@router.get("")
def list_releases(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM release_orders ORDER BY id DESC").fetchall())


@router.get("/readiness")
def release_readiness(user=Depends(current_user)):
    """释放页只读就绪评估：未满期行不得呈现可释放假绿（无审批匣、无影子草案）。"""
    with connect() as conn:
        intent_ids = [
            r["id"] for r in conn.execute("SELECT id FROM lock_intents ORDER BY id").fetchall()
        ]
        return [row for i in intent_ids if (row := _evaluate_row(conn, i)) is not None]


@router.post("/execute")
def execute_release(body: ReleaseBody, user=Depends(require_roles("operator", "admin"))):
    key = mutex_key(body.intent_id)
    # autocommit 连接：事务完全手写，BEGIN IMMEDIATE 立即拿库级写锁，
    # 满期释放互斥的 check-then-insert 原子化，并发双路串行，落败方 409，禁止无锁双成。
    conn = connect_autocommit()
    try:
        conn.execute("BEGIN IMMEDIATE")
        # 满期释放互斥：并发落败方在此即被拒，尚未做任何正式写
        if not try_acquire(conn, key, user["username"], "满期释放互斥"):
            conn.rollback()
            raise HTTPException(409, f"满期释放互斥占用中：{key}")
        try:
            require_redeem_posted(conn, body.intent_id)
            chal = conn.execute(
                "SELECT * FROM challenge_locks WHERE id=?", (body.challenge_lock_id,)
            ).fetchone()
            if not chal or chal["intent_id"] != body.intent_id:
                raise HTTPException(409, "挑战锁不匹配")
            if not challenge_period_cleared(conn, body.challenge_lock_id):
                # 甲侧整笔拒写：互斥占位随回滚撤销（lock_events 零残留），
                # 重开事务仅提交拒写留痕（满期戳 ends_at ↔ 释册号 release_code 对照），正式册零落笔
                conn.rollback()
                conn.execute("BEGIN IMMEDIATE")
                audit(
                    conn,
                    user["username"],
                    "release.gate_deny",
                    body.release_code,
                    (
                        f"intent_id={body.intent_id};challenge_lock_id={body.challenge_lock_id};"
                        f"ends_at={chal['ends_at']};now={time.time()};reason=挑战未满期拒写释册"
                    ),
                )
                conn.commit()
                return _deny_response(chal["ends_at"])
            book = conn.execute(
                "SELECT * FROM redeem_books WHERE id=? AND status='posted'",
                (body.redeem_book_id,),
            ).fetchone()
            if not book or book["intent_id"] != body.intent_id:
                raise HTTPException(409, "赎回册无效")
            if conn.execute(
                "SELECT id FROM release_orders WHERE release_code=?", (body.release_code,)
            ).fetchone():
                raise HTTPException(409, "释放号重复")
            try:
                cur = conn.execute(
                    "INSERT INTO release_orders(release_code,intent_id,redeem_book_id,status,released_at,"
                    "released_by,tx_ref,note) VALUES(?,?,?,?,?,?,?,?)",
                    (
                        body.release_code,
                        body.intent_id,
                        body.redeem_book_id,
                        "released",
                        time.time(),
                        user["username"],
                        body.tx_ref,
                        body.note,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                # 每意图至多一条 released 正式释册：并发落败方在此被数据库硬约束拦下
                raise HTTPException(409, f"满期释放互斥：该意图已有正式释册（{key}）") from exc
            conn.execute(
                "UPDATE lock_intents SET status='released' WHERE id=?", (body.intent_id,)
            )
            audit(conn, user["username"], "release.execute", body.release_code, body.tx_ref)
            record_change(
                conn, "release_orders", cur.lastrowid, "status", "pending", "released", user["username"]
            )
            # 满期戳与释册同票对照留痕（跨表联查锚点）
            audit(
                conn,
                user["username"],
                "release.period_match",
                body.release_code,
                f"challenge_lock_id={body.challenge_lock_id};ends_at={chal['ends_at']};同票对照",
            )
            row = row_to_dict(
                conn.execute(
                    "SELECT ro.*, cl.ends_at AS challenge_ends_at FROM release_orders ro "
                    "JOIN challenge_locks cl ON cl.intent_id=ro.intent_id "
                    "WHERE ro.id=?",
                    (cur.lastrowid,),
                ).fetchone()
            )
            # 成功一路：同事务内释放互斥键并留 release 痕迹，键可稽核且不残留占键
            release_lock(conn, key, user["username"])
            conn.commit()
            return row
        except Exception:
            conn.rollback()
            raise
    finally:
        conn.close()


def _deny_response(ends_at: float):
    """统一拒写响应：携带满期戳与释册号对照线索，HTTP 409。"""
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=409,
        content={
            "detail": "挑战期未满不可释放原链资产",
            "gate": "period_release",
            "challenge_ends_at": ends_at,
        },
    )
