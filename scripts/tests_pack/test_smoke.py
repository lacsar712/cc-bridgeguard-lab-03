"""冒烟：健康、登录、见证门闸、空桩。"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTHONPATH", str(ROOT / "backend"))

import db as dbmod

dbmod.DB_PATH = ROOT / "data" / "test_smoke.db"
if dbmod.DB_PATH.exists():
    dbmod.DB_PATH.unlink()

from app import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def login(client, user="admin", password="bridge123"):
    r = client.post("/api/auth/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["domain"] == "其它垂类行业"
    assert "跨链桥" in body["sub_direction"]
    assert body["chains"] >= 1


def test_login_dashboard(client):
    h = login(client)
    r = client.get("/api/dashboard", headers=h)
    assert r.status_code == 200
    assert r.json()["product"] == "跨链桥铸赎守卫台"


def test_official_mint_blocked_before_witness_seal(client):
    h = login(client, "operator", "mint123")
    before = client.get("/api/xchain/mint-vouchers", headers=h).json()
    n0 = sum(1 for x in before if x.get("voucher_kind") == "official" and x.get("status") == "active")
    r = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h,
        json={
            "voucher_code": f"MVT-BAD-{int(time.time())}",
            "intent_id": 2,
            "attestation_id": 2,
            "dst_chain_id": 2,
            "minted_amount": "1",
        },
    )
    assert r.status_code == 409, r.text
    after = client.get("/api/xchain/mint-vouchers", headers=h).json()
    n1 = sum(1 for x in after if x.get("voucher_kind") == "official" and x.get("status") == "active")
    assert n1 == n0


def test_seal_then_official_mint(client):
    h = login(client, "operator", "mint123")
    code = f"INT-T-{int(time.time())}"
    intent = client.post(
        "/api/xchain/lock-intents",
        headers=h,
        json={
            "intent_code": code,
            "bridge_id": 1,
            "src_chain_id": 1,
            "asset_symbol": "WETH",
            "amount_wei": "1000000000000000000",
            "depositor": "0xtest",
        },
    ).json()
    client.post(f"/api/xchain/lock-intents/{intent['id']}/lock", headers=h)
    wcode = f"WIT-T-{int(time.time())}"
    wit = client.post(
        "/api/xchain/witnesses",
        headers=h,
        json={"witness_code": wcode, "intent_id": intent["id"], "relayer_id": 1, "proof_digest": "0xabc"},
    ).json()
    client.post(f"/api/xchain/witnesses/{wit['id']}/seal", headers=h)
    vcode = f"MVT-T-{int(time.time())}"
    r = client.post(
        "/api/xchain/mint-vouchers/official",
        headers=h,
        json={
            "voucher_code": vcode,
            "intent_id": intent["id"],
            "attestation_id": wit["id"],
            "dst_chain_id": 2,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["voucher_kind"] == "official"


def test_stubs_501(client):
    h = login(client)
    r = client.post("/api/stubs/oracle_finality_bridge", headers=h)
    assert r.status_code == 501
    r = client.post("/api/stubs/compliance_screen_bridge", headers=h)
    assert r.status_code == 501
