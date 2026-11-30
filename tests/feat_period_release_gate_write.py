"""甲路径（bridgeguard-03 主链路）：挑战未满期禁止原链释放 —— 整笔拒写回滚。

口径（满期释放正确性口径 · 甲侧，唯一落地方向，不混用乙侧影子草案）：
- 挑战未满期却请求原链释放时，整笔拒写并回滚；
- 释放正式册 release_orders 禁止落笔，lock_intents 状态禁止翻转；
- 拒写须留满期戳（ends_at）与释册号（release_code）对照，可在审计/争用留痕中稽核；
- 满期后同一释册号可正常执行，正式释册落笔且与满期戳同票对照。
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTHONPATH", str(ROOT / "backend"))

import db as dbmod  # noqa: E402

DB_FILE = ROOT / "data" / "test_feat_period_release_gate_write.db"
dbmod.DB_PATH = DB_FILE
if DB_FILE.exists():
    DB_FILE.unlink()

from app import app  # noqa: E402

# REL-POLY-03 复现夹具在种子库中的固定主键
POLY_INTENT_ID = 4
POLY_CHALLENGE_ID = 3
POLY_REDEEM_BOOK_ID = 2


@pytest.fixture(scope="module")
def client():
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def auth(client, user="operator", password="mint123"):
    r = client.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _open_fresh_challenge(client, h, intent_id, hours):
    code = f"CHL-W-{intent_id}-{int(time.time() * 1000)}"
    r = client.post(
        "/api/xchain/challenge-locks",
        headers=h,
        json={"lock_code": code, "intent_id": intent_id, "hours": hours},
    )
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_rel_poly_03_fixture_reproduces_immature_release(client):
    """夹具复现：REL-POLY-03 挑战未满期仍存在 released 释册（闸案锚点）。"""
    h = auth(client)
    with dbmod.connect() as conn:
        rel = conn.execute(
            "SELECT * FROM release_orders WHERE release_code='REL-POLY-03'"
        ).fetchone()
        assert rel is not None, "须先以 REL-POLY-03 入夹具复现"
        chal = conn.execute(
            "SELECT * FROM challenge_locks WHERE id=?", (POLY_CHALLENGE_ID,)
        ).fetchone()
        assert rel["status"] == "released"
        assert chal["status"] == "active"
        assert chal["ends_at"] > time.time(), "REL-POLY-03 满期戳须仍在未来"
    # 列表接口可见该违规释册（页面数据来源）
    rows = client.get("/api/xchain/origin-releases", headers=h).json()
    assert any(r["release_code"] == "REL-POLY-03" for r in rows)


def test_immature_release_is_rejected_entirely(client):
    """失败测甲：挑战未满期仍请求 released 原链 → 整笔拒写，正式册零落笔。"""
    h = auth(client)
    release_code = f"REL-W-BAD-{int(time.time() * 1000)}"
    with dbmod.connect() as conn:
        before_release = conn.execute("SELECT COUNT(*) c FROM release_orders").fetchone()["c"]
        before_events = conn.execute("SELECT COUNT(*) c FROM lock_events").fetchone()["c"]
        intent_before = conn.execute(
            "SELECT status FROM lock_intents WHERE id=?", (POLY_INTENT_ID,)
        ).fetchone()["status"]

    r = client.post(
        "/api/xchain/origin-releases/execute",
        headers=h,
        json={
            "release_code": release_code,
            "intent_id": POLY_INTENT_ID,
            "redeem_book_id": POLY_REDEEM_BOOK_ID,
            "challenge_lock_id": POLY_CHALLENGE_ID,
            "tx_ref": "0xshould-not-write",
            "note": "未满期释放须被拒",
        },
    )
    assert r.status_code == 409, r.text

    with dbmod.connect() as conn:
        # 正式释册禁止落笔
        assert conn.execute(
            "SELECT id FROM release_orders WHERE release_code=?", (release_code,)
        ).fetchone() is None
        after_release = conn.execute("SELECT COUNT(*) c FROM release_orders").fetchone()["c"]
        assert after_release == before_release
        # 意图状态禁止翻转
        intent_after = conn.execute(
            "SELECT status FROM lock_intents WHERE id=?", (POLY_INTENT_ID,)
        ).fetchone()["status"]
        assert intent_after == intent_before
        # 回滚须干净：争用/写闸事件零残留
        after_events = conn.execute("SELECT COUNT(*) c FROM lock_events").fetchone()["c"]
        assert after_events == before_events
        # 拒写留痕：满期戳与释册号对照可稽核（按 target 精确匹配本释册号）
        trail = conn.execute(
            "SELECT * FROM audit_logs WHERE action='release.gate_deny' AND target=? "
            "ORDER BY id DESC",
            (release_code,),
        ).fetchall()
        assert len(trail) == 1
        # 释册号落在 target，满期戳对照落在 detail
        assert trail[0]["target"] == release_code
        detail = trail[0]["detail"]
        assert "ends_at" in detail, "拒写留痕须含满期戳字段 ends_at"


def test_matured_release_succeeds_after_period_ends(client):
    """满期后同一链路可释放：正式释册落笔，且与满期戳跨表同票对照。"""
    h = auth(client)
    # 意图已被 REL-POLY-03 置为 released，不能再开挑战锁；
    # 新建独立意图链路，再把满期戳回拨到过去，模拟挑战期满
    code = f"INT-W-OK-{int(time.time() * 1000)}"
    intent = client.post(
        "/api/xchain/lock-intents",
        headers=h,
        json={
            "intent_code": code,
            "bridge_id": 1,
            "src_chain_id": 1,
            "asset_symbol": "USDT",
            "amount_wei": "1000000",
            "depositor": "0xwok",
        },
    ).json()
    intent_id = intent["id"]
    client.post(f"/api/xchain/lock-intents/{intent_id}/lock", headers=h)
    wit = client.post(
        "/api/xchain/witnesses",
        headers=h,
        json={
            "witness_code": f"WIT-W-{intent_id}",
            "intent_id": intent_id,
            "relayer_id": 1,
            "proof_digest": "0xw",
        },
    ).json()
    client.post(f"/api/xchain/witnesses/{wit['id']}/seal", headers=h)
    mint = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h,
        json={
            "voucher_code": f"MVT-W-{intent_id}",
            "intent_id": intent_id,
            "attestation_id": wit["id"],
            "dst_chain_id": 2,
        },
    ).json()
    chal_id = _open_fresh_challenge(client, h, intent_id, 72)
    book = client.post(
        "/api/xchain/redeem-books/post",
        headers=h,
        json={
            "book_code": f"RDM-W-{intent_id}",
            "intent_id": intent_id,
            "challenge_lock_id": chal_id,
            "mint_voucher_id": mint["id"],
        },
    ).json()
    past = time.time() - 60
    with dbmod.connect() as conn:
        conn.execute("UPDATE challenge_locks SET ends_at=? WHERE id=?", (past, chal_id))
        conn.commit()

    release_code = f"REL-W-OK-{int(time.time() * 1000)}"
    r = client.post(
        "/api/xchain/origin-releases/execute",
        headers=h,
        json={
            "release_code": release_code,
            "intent_id": intent_id,
            "redeem_book_id": book["id"],
            "challenge_lock_id": chal_id,
            "tx_ref": "0xmatured-release",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "released"

    with dbmod.connect() as conn:
        row = conn.execute(
            "SELECT ro.*, cl.ends_at FROM release_orders ro "
            "JOIN challenge_locks cl ON cl.intent_id=ro.intent_id "
            "WHERE ro.release_code=?",
            (release_code,),
        ).fetchone()
        assert row is not None
        assert row["ends_at"] <= time.time(), "释册须与已满期戳对照同票"
        assert conn.execute(
            "SELECT status FROM lock_intents WHERE id=?", (intent_id,)
        ).fetchone()["status"] == "released"
