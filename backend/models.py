"""领域常量 — 跨链桥铸赎守卫台。"""
from __future__ import annotations

PRODUCT_NAME = "跨链桥铸赎守卫台"
SKELETON = (
    "原链资产锁定后须先封存有效见证，才能铸造目标链凭证并回写赎回册；"
    "未封存见证则正式铸造凭证与赎回册零增；挑战期锁定后才能释放原链资产。"
)
DOMAIN = "其它垂类行业"
SUB_DIRECTION = "web3 跨链桥资产铸赎"

H3_CANDIDATES = (
    "见证封存→铸造凭证：未封存整笔拒写正式凭证 vs 影子凭证草案待封存后原子升正",
    "挑战期→赎回册：缺挑战锁整笔拒写赎回 vs 影子赎回草案",
    "挑战满期→原链释放：未满期整笔拒释放 vs 影子释放草案",
)

USERS = {
    "admin": {"password": "bridge123", "role": "admin", "display": "桥治理"},
    "operator": {"password": "mint123", "role": "operator", "display": "铸造操作员"},
    "viewer": {"password": "view123", "role": "viewer", "display": "只读"},
}

CHAIN_STATES = ("active", "paused", "deprecated")
BRIDGE_STATES = ("open", "throttled", "closed")
INTENT_STATES = ("draft", "locked", "minting", "redeeming", "released", "void")
ATTEST_STATES = ("draft", "sealed", "rejected")
MINT_KINDS = ("official", "shadow", "voided")
REDEEM_STATES = ("draft", "posted", "void")
CHALLENGE_STATES = ("pending", "active", "cleared", "disputed")
RELEASE_STATES = ("pending", "released", "cancelled")
RELAYER_STATES = ("online", "degraded", "offline")