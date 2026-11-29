"""守卫台总览。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from auth import current_user
from db import PRODUCT_META, connect
from models import H3_CANDIDATES, SKELETON

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(user=Depends(current_user)):
    with connect() as conn:
        def c(sql: str, args=()) -> int:
            return conn.execute(sql, args).fetchone()[0]

        intents_by = {
            r["status"]: r["c"]
            for r in conn.execute("SELECT status, COUNT(*) c FROM lock_intents GROUP BY status").fetchall()
        }
        return {
            "product": PRODUCT_META["name"],
            "domain": PRODUCT_META["domain"],
            "sub": PRODUCT_META["sub"],
            "skeleton": SKELETON,
            "h3_candidates": list(H3_CANDIDATES),
            "chains": c("SELECT COUNT(*) FROM chains"),
            "bridges": c("SELECT COUNT(*) FROM bridges"),
            "lock_intents": c("SELECT COUNT(*) FROM lock_intents"),
            "intents_by_status": intents_by,
            "sealed_witnesses": c("SELECT COUNT(*) FROM attestations WHERE status='sealed'"),
            "draft_witnesses": c("SELECT COUNT(*) FROM attestations WHERE status='draft'"),
            "official_vouchers": c(
                "SELECT COUNT(*) FROM mint_vouchers WHERE voucher_kind='official' AND status='active'"
            ),
            "active_challenges": c("SELECT COUNT(*) FROM challenge_locks WHERE status='active'"),
            "posted_redeems": c("SELECT COUNT(*) FROM redeem_books WHERE status='posted'"),
            "origin_released": c("SELECT COUNT(*) FROM release_orders WHERE status='released'"),
            "relayers_online": c("SELECT COUNT(*) FROM relayers WHERE status='online'"),
        }
