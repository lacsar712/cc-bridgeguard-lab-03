"""乙侧红灯（bridgeguard-03）：释放页禁止把未满期当成可释放齐套的假绿。

口径（与甲侧同一闸门，不引入影子草案/审批匣）：
- 后端须提供只读的释放就绪评估，满期戳未到则 ready 不得为真；
- 未满期行禁止呈现可释放绿灯（release_green 必须为 false），且原因须明示挑战未满期；
- 满期戳页（挑战期锁）须回传同一就绪旗标，两页同票，禁止审批匣/影子草案充当页面绿灯；
- 满期戳与原链释册跨表联查：释册号与满期戳须能对照。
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

DB_FILE = ROOT / "data" / "test_feat_period_release_gate_mirage.db"
dbmod.DB_PATH = DB_FILE
if DB_FILE.exists():
    DB_FILE.unlink()

from app import app  # noqa: E402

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


def test_immature_row_must_not_show_release_green(client):
    """失败测乙：释放页把未满期当成可释放齐套假绿 → 必须失败。"""
    h = auth(client)
    r = client.get("/api/xchain/origin-releases/readiness", headers=h)
    assert r.status_code == 200, r.text
    rows = r.json()
    assert isinstance(rows, list) and rows, "就绪评估须回传逐意图行"

    poly = next((x for x in rows if x["intent_id"] == POLY_INTENT_ID), None)
    assert poly is not None, "REL-POLY-03 意图须出现在就绪评估中"
    # 满期戳确实在未来
    assert poly["ends_at"] is not None and poly["ends_at"] > time.time()
    # 禁止假绿：未满期不得亮可释放绿灯
    assert poly["release_green"] is False
    assert poly["ready"] is False
    reasons = " ".join(poly.get("blockers", []))
    assert "挑战" in reasons and "满期" in reasons, f"须明示挑战未满期原因：{reasons}"
    # 齐套项须逐项可核：赎回册已入账但满期未到，不能整体判绿
    assert poly["redeem_posted"] is True
    assert poly["challenge_matured"] is False


def test_matured_row_then_green(client):
    """满期后同票转绿：旗标翻转由满期戳驱动，不依赖任何影子草案。"""
    h = auth(client)
    with dbmod.connect() as conn:
        conn.execute(
            "UPDATE challenge_locks SET ends_at=? WHERE id=?",
            (time.time() - 30, POLY_CHALLENGE_ID),
        )
        conn.commit()
    r = client.get("/api/xchain/origin-releases/readiness", headers=h)
    poly = next(x for x in r.json() if x["intent_id"] == POLY_INTENT_ID)
    assert poly["challenge_matured"] is True
    assert poly["release_green"] is True
    assert poly["ready"] is True
    assert poly["blockers"] == []


def test_challenge_page_carries_same_ready_flag(client):
    """满期戳页（挑战期锁）须回传同一就绪旗标，两页同票。"""
    h = auth(client)
    r = client.get("/api/xchain/challenge-locks", headers=h)
    assert r.status_code == 200, r.text
    chal = next(x for x in r.json() if x["id"] == POLY_CHALLENGE_ID)
    assert chal["ends_at"] <= time.time()
    assert chal["release_ready"] is True
    # 回滚满期戳到未来，两页须同时灭灯
    with dbmod.connect() as conn:
        conn.execute(
            "UPDATE challenge_locks SET ends_at=? WHERE id=?",
            (time.time() + 3600, POLY_CHALLENGE_ID),
        )
        conn.commit()
    chal = next(
        x
        for x in client.get("/api/xchain/challenge-locks", headers=h).json()
        if x["id"] == POLY_CHALLENGE_ID
    )
    assert chal["release_ready"] is False
    poly = next(
        x
        for x in client.get("/api/xchain/origin-releases/readiness", headers=h).json()
        if x["intent_id"] == POLY_INTENT_ID
    )
    assert poly["release_green"] is False


def test_no_shadow_draft_endpoint_for_release(client):
    """甲侧口径唯一：禁止乙侧影子释放草案/审批匣落笔接口存在。"""
    h = auth(client)
    r = client.post(
        "/api/xchain/origin-releases/shadow",
        headers=h,
        json={
            "release_code": "REL-SHADOW-MUST-NOT-EXIST",
            "intent_id": POLY_INTENT_ID,
            "redeem_book_id": POLY_REDEEM_BOOK_ID,
            "challenge_lock_id": POLY_CHALLENGE_ID,
        },
    )
    assert r.status_code in (404, 405)
