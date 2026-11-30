"""争用红灯（bridgeguard-03）：并发双路抢「满期释放互斥」，无锁双成必须失败。

口径：
- 并发争用占位键为「满期释放互斥」（per-intent: period-release-mutex:<intent_id>）；
- 两路并发对同一意图执行原链释放，最多一路成功，落败方零正式改；
- 争用键可稽核：lock_events 中须留 acquire/release 痕迹且 resource_key 可查；
- 即使挑战已满期，互斥落败方也不得产生第二条正式释册或重复翻转意图状态。
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTHONPATH", str(ROOT / "backend"))

import db as dbmod  # noqa: E402

DB_FILE = ROOT / "data" / "test_feat_period_release_gate_race.db"
dbmod.DB_PATH = DB_FILE
if DB_FILE.exists():
    DB_FILE.unlink()

from app import app  # noqa: E402

POLY_INTENT_ID = 4
POLY_CHALLENGE_ID = 3
POLY_REDEEM_BOOK_ID = 2
MUTEX_PREFIX = "period-release-mutex"


@pytest.fixture(scope="module")
def client():
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def auth(client, user="operator", password="mint123"):
    r = client.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _build_matured_intent(client, h, tag: str) -> dict:
    """自建独立意图链路并拨满挑战期，避免与 REL-POLY-03 既有释册撞唯一约束。"""
    intent = client.post(
        "/api/xchain/lock-intents",
        headers=h,
        json={
            "intent_code": f"INT-RACE-{tag}",
            "bridge_id": 1,
            "src_chain_id": 1,
            "asset_symbol": "USDT",
            "amount_wei": "2000000",
            "depositor": f"0xrace-{tag}",
        },
    ).json()
    intent_id = intent["id"]
    client.post(f"/api/xchain/lock-intents/{intent_id}/lock", headers=h)
    wit = client.post(
        "/api/xchain/witnesses",
        headers=h,
        json={
            "witness_code": f"WIT-RACE-{tag}",
            "intent_id": intent_id,
            "relayer_id": 1,
            "proof_digest": "0xrace",
        },
    ).json()
    client.post(f"/api/xchain/witnesses/{wit['id']}/seal", headers=h)
    mint = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h,
        json={
            "voucher_code": f"MVT-RACE-{tag}",
            "intent_id": intent_id,
            "attestation_id": wit["id"],
            "dst_chain_id": 2,
        },
    ).json()
    chal = client.post(
        "/api/xchain/challenge-locks",
        headers=h,
        json={"lock_code": f"CHL-RACE-{tag}", "intent_id": intent_id, "hours": 72},
    ).json()
    book = client.post(
        "/api/xchain/redeem-books/post",
        headers=h,
        json={
            "book_code": f"RDM-RACE-{tag}",
            "intent_id": intent_id,
            "challenge_lock_id": chal["id"],
            "mint_voucher_id": mint["id"],
        },
    ).json()
    with dbmod.connect() as conn:
        conn.execute(
            "UPDATE challenge_locks SET ends_at=? WHERE id=?",
            (time.time() - 10, chal["id"]),
        )
        conn.commit()
    return {
        "intent_id": intent_id,
        "challenge_lock_id": chal["id"],
        "redeem_book_id": book["id"],
    }


def _fire(client, headers, release_code, target, barrier, results, idx):
    barrier.wait()
    r = client.post(
        "/api/xchain/origin-releases/execute",
        headers=headers,
        json={
            "release_code": release_code,
            "intent_id": target["intent_id"],
            "redeem_book_id": target["redeem_book_id"],
            "challenge_lock_id": target["challenge_lock_id"],
            "tx_ref": f"0xrace-{idx}",
        },
    )
    results[idx] = (r.status_code, r.text)


def test_race_feat_period_release_gate(client):
    """race_feat_period_release_gate：双路并发抢满期释放互斥，禁止无锁双成。"""
    h = auth(client)
    target = _build_matured_intent(client, h, str(int(time.time() * 1000)))
    intent_id = target["intent_id"]

    stamp = int(time.time() * 1000)
    codes = [f"REL-RACE-A-{stamp}", f"REL-RACE-B-{stamp}"]
    barrier = threading.Barrier(2)
    results: dict = {}
    t1 = threading.Thread(target=_fire, args=(client, h, codes[0], target, barrier, results, 0))
    t2 = threading.Thread(target=_fire, args=(client, h, codes[1], target, barrier, results, 1))
    t1.start()
    t2.start()
    t1.join(timeout=30)
    t2.join(timeout=30)

    statuses = sorted(results[i][0] for i in (0, 1))
    # 恰好一路 200，另一路被互斥/冲突拒绝（409），禁止双成
    assert statuses == [200, 409], f"并发双路结果异常：{results}"

    with dbmod.connect() as conn:
        # 正式释册仅一条落笔
        rows = conn.execute(
            "SELECT release_code FROM release_orders WHERE release_code IN (?,?)",
            (codes[0], codes[1]),
        ).fetchall()
        assert len(rows) == 1, f"落败方零正式改，实际落笔 {len(rows)} 条"
        # 意图状态只被翻转一次，终态 released
        intent = conn.execute(
            "SELECT status FROM lock_intents WHERE id=?", (intent_id,)
        ).fetchone()
        assert intent["status"] == "released"
        # 争用键可稽核
        key = f"{MUTEX_PREFIX}:{intent_id}"
        events = conn.execute(
            "SELECT action, holder FROM lock_events WHERE resource_key=? ORDER BY id",
            (key,),
        ).fetchall()
        assert any(e["action"] == "acquire" for e in events), "互斥 acquire 须留痕可稽核"
        assert any(e["action"] == "release" for e in events), "互斥 release 须留痕可稽核"
        # 落败方持锁失败后不得留下任何正式释册
        loser_code = codes[1] if rows[0]["release_code"] == codes[0] else codes[0]
        assert conn.execute(
            "SELECT id FROM release_orders WHERE release_code=?", (loser_code,)
        ).fetchone() is None


def test_mutex_released_after_completed_write(client):
    """成功一路提交后互斥须释放，后续合规请求可重新获锁（不产生死锁占键）。"""
    h = auth(client)
    # 取最近一次争用测使用的互斥键，校验其已无占住者
    with dbmod.connect() as conn:
        row = conn.execute(
            "SELECT resource_key FROM lock_events WHERE resource_key LIKE 'period-release-mutex:%' "
            "ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert row is not None
        key = row["resource_key"]
        holder_row = conn.execute(
            "SELECT holder FROM lock_events WHERE resource_key=? AND action='acquire' "
            "AND id > COALESCE((SELECT MAX(id) FROM lock_events WHERE resource_key=? AND action='release'), 0) "
            "ORDER BY id DESC LIMIT 1",
            (key, key),
        ).fetchone()
        assert holder_row is None, "写路径完成后互斥键不得仍被占用"
