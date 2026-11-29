"""路径：赎回门闸、争用锁。"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTHONPATH", str(ROOT / "backend"))

import db as dbmod

dbmod.DB_PATH = ROOT / "data" / "test_paths.db"
if dbmod.DB_PATH.exists():
    dbmod.DB_PATH.unlink()

from app import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def auth(client, user="operator", password="mint123"):
    r = client.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_redeem_requires_challenge(client):
    h = auth(client)
    r = client.post(
        "/api/xchain/redeem-books/post",
        headers=h,
        json={
            "book_code": f"RDM-BAD-{int(time.time())}",
            "intent_id": 2,
            "challenge_lock_id": 1,
            "mint_voucher_id": 1,
        },
    )
    assert r.status_code == 409


def test_redeem_post_with_challenge(client):
    h = auth(client)
    intent_id, chal_id, mint_id = 3, 2, 2
    r = client.post(
        "/api/xchain/redeem-books/post",
        headers=h,
        json={
            "book_code": f"RDM-OK-{int(time.time())}",
            "intent_id": intent_id,
            "challenge_lock_id": chal_id,
            "mint_voucher_id": mint_id,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "posted"


def test_lock_contention(client):
    h = auth(client)
    key = f"relayer:slot-{int(time.time())}"
    assert client.post(
        "/api/locks/acquire",
        headers=h,
        json={"resource_key": key, "reason": "pytest"},
    ).status_code == 200
    h2 = auth(client, "admin", "bridge123")
    r = client.post("/api/locks/acquire", headers=h2, json={"resource_key": key})
    assert r.status_code == 409
