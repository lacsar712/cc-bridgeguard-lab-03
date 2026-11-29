# -*- coding: utf-8 -*-
"""将 oreassay 拷贝骨架改写为 cc-bridgeguard-lab 母仓。"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FIXTURES = ROOT / "fixtures"
FRONTEND = ROOT / "frontend"


def w(rel: str, text: str) -> None:
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(text, encoding="utf-8")


def drop_oreassay_modules() -> None:
    for name in (
        "assays_svc.py",
        "grades_svc.py",
        "labs_svc.py",
        "lots_svc.py",
        "mine_svc.py",
        "moisture_svc.py",
        "rejects_svc.py",
        "samples_svc.py",
        "settle_svc.py",
        "ship_svc.py",
    ):
        p = BACKEND / name
        if p.exists():
            p.unlink()
    for old in FIXTURES.glob("*.json"):
        if old.name not in (
            "audit_logs.json",
            "lock_events.json",
            "change_history.json",
        ):
            old.unlink()
    for v in (FRONTEND / "js" / "views").glob("*.js"):
        v.unlink()


def write_root() -> None:
    w(
        "README.md",
        """# 跨链桥铸赎守卫台（cc-bridgeguard-lab）

**所属领域：其它垂类行业 · 子方向：web3 跨链桥资产铸赎**

产品链路：原链锁定意图 → 跨链桥路由 → 见证封存 → 目标链铸造凭证 → 挑战期锁 → 赎回册回写 → 中继监控 → 原链释放。

## 骨架一句话

原链资产锁定后须先封存有效见证，才能铸造目标链凭证并回写赎回册；未封存见证则正式铸造凭证与赎回册零增；挑战期锁定后才能释放原链资产。

## H3 写路径备选

1. 见证封存→铸造凭证：未封存整笔拒写正式凭证 vs 影子凭证草案待封存后原子升正
2. 挑战期→赎回册：缺挑战锁整笔拒写赎回 vs 影子赎回草案
3. 挑战满期→原链释放：未满期整笔拒释放 vs 影子释放草案

## 一键起环境

```bash
docker compose up -d --build
```

浏览器：http://localhost:12340

| 账号 | 密码 | 角色 |
| --- | --- | --- |
| admin | bridge123 | 桥治理 |
| operator | mint123 | 铸造操作员 |
| viewer | view123 | 只读 |

## 本地开发

```powershell
cd projects/cc-bridgeguard-lab
$env:PYTHONPATH="backend"
python -m uvicorn app:app --app-dir backend --reload --port 8040
python -m pytest -q
python scripts/count_loc.py
```

## 空桩（501）

- `oracle_finality_bridge` — 终局性预言机桥
- `compliance_screen_bridge` — 合规筛查桥
""",
    )
    w(
        "docker-compose.yml",
        """name: bridgeguard
services:
  app:
    build: .
    ports:
      - "12340:8000"
    volumes:
      - ./data:/app/data
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"]
      interval: 5s
      timeout: 5s
      retries: 12
""",
    )
    w(
        "scripts/count_loc.py",
        """from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {"node_modules", "__pycache__", ".git", ".pytest_cache", "data", "scripts"}
EXTS = {".py", ".js", ".html", ".css", ".vue"}


def main() -> None:
    total = 0
    files = 0
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.name == "vue.global.prod.js":
            continue
        if p.suffix.lower() not in EXTS:
            continue
        n = len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
        total += n
        files += 1
        print(f"{n:5d}  {p.relative_to(ROOT)}")
    print(f"TOTAL {total} lines in {files} files")


if __name__ == "__main__":
    main()
""",
    )


def write_db() -> None:
    pass  # db.py written by _gen_all.py


def write_policies() -> None:
    w(
        "backend/policies.py",
        '''"""跨链铸赎写路径策略。"""
from __future__ import annotations

import sqlite3

from fastapi import HTTPException

from locks import try_acquire


def require_intent_open(conn: sqlite3.Connection, intent_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM lock_intents WHERE id=?", (intent_id,)).fetchone()
    if not row:
        raise HTTPException(404, "锁定意图不存在")
    if row["status"] not in ("locked", "minting", "redeeming"):
        raise HTTPException(409, f"意图状态 {row['status']} 不可继续铸赎")
    return row


def require_attestation_sealed(conn: sqlite3.Connection, attestation_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM attestations WHERE id=?", (attestation_id,)).fetchone()
    if not row:
        raise HTTPException(404, "见证不存在")
    if row["status"] != "sealed":
        raise HTTPException(409, "须先封存有效见证方可铸造正式凭证")
    return row


def count_official_mints(conn: sqlite3.Connection) -> int:
    return conn.execute(
        "SELECT COUNT(*) c FROM mint_vouchers WHERE voucher_kind='official' AND status='active'"
    ).fetchone()["c"]


def require_challenge_active(conn: sqlite3.Connection, intent_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM challenge_locks WHERE intent_id=? AND status='active' ORDER BY id DESC LIMIT 1",
        (intent_id,),
    ).fetchone()
    if not row:
        raise HTTPException(409, "须先锁定挑战期方可回写赎回册")
    return row


def require_redeem_posted(conn: sqlite3.Connection, intent_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM redeem_books WHERE intent_id=? AND status='posted' ORDER BY id DESC LIMIT 1",
        (intent_id,),
    ).fetchone()
    if not row:
        raise HTTPException(409, "须有已入账赎回册方可释放原链")
    return row


def challenge_period_cleared(conn: sqlite3.Connection, challenge_id: int) -> bool:
    row = conn.execute("SELECT * FROM challenge_locks WHERE id=?", (challenge_id,)).fetchone()
    if not row:
        return False
    import time

    if row["status"] == "cleared":
        return True
    if row["status"] != "active":
        return False
    return time.time() >= row["ends_at"]


def guard_write_path(conn: sqlite3.Connection, resource_key: str, holder: str, *, mandatory: bool = True) -> None:
    if not try_acquire(conn, resource_key, holder, "铸赎写路径"):
        if mandatory:
            raise HTTPException(409, f"写路径资源被占用：{resource_key}")
''',
    )


def write_auth_patch() -> None:
    text = (BACKEND / "auth.py").read_text(encoding="utf-8")
    text = text.replace("化验室角色", "跨链桥角色")
    text = text.replace('"assayer"', '"operator"')
    text = text.replace("化验员", "铸造操作员")
    w("backend/auth.py", text)


def write_locks_patch() -> None:
    text = (BACKEND / "locks.py").read_text(encoding="utf-8")
    text = text.replace("化验台", "中继写闸")
    text = text.replace('"assayer"', '"operator"')
    w("backend/locks.py", text)


def write_svc(name: str) -> None:
    src = ROOT / "scripts" / "svc" / name
    w(f"backend/{name}", src.read_text(encoding="utf-8"))


def write_all_svcs() -> None:
    svc_dir = ROOT / "scripts" / "svc"
    for p in sorted(svc_dir.glob("*.py")):
        write_svc(p.name)


def write_fixtures() -> None:
    fd = ROOT / "scripts" / "fixtures_json"
    for p in fd.glob("*.json"):
        shutil.copy2(p, FIXTURES / p.name)


def write_app() -> None:
    w(
        "backend/app.py",
        '''"""跨链桥铸赎守卫台 — FastAPI 入口。"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from attestations_svc import router as attestations_router
from audit_svc import router as audit_router
from auth import router as auth_router
from bridges_svc import router as bridges_router
from chains_svc import router as chains_router
from challenges_svc import router as challenges_router
from dashboard_svc import router as dashboard_router
from db import FRONTEND, PRODUCT_META, init_db
from history_svc import router as history_router
from lock_intents_svc import router as intents_router
from locks import router as locks_router
from mints_svc import router as mints_router
from redeems_svc import router as redeems_router
from reconcile_svc import router as reconcile_router
from releases_svc import router as releases_router
from relayers_svc import router as relayers_router
from risk_svc import router as risk_router
from stubs_svc import router as stubs_router

PRODUCT = PRODUCT_META["name"]
SKELETON = PRODUCT_META["skeleton"]

app = FastAPI(title=PRODUCT, description=SKELETON)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (
    auth_router,
    dashboard_router,
    chains_router,
    bridges_router,
    intents_router,
    attestations_router,
    mints_router,
    redeems_router,
    challenges_router,
    releases_router,
    relayers_router,
    reconcile_router,
    risk_router,
    history_router,
    locks_router,
    audit_router,
    stubs_router,
):
    app.include_router(r)


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/api/health")
def health():
    from db import DB_PATH, connect

    with connect() as conn:
        chains = conn.execute("SELECT COUNT(*) c FROM chains").fetchone()["c"]
        intents = conn.execute("SELECT COUNT(*) c FROM lock_intents").fetchone()["c"]
        sealed = conn.execute(
            "SELECT COUNT(*) c FROM attestations WHERE status='sealed'"
        ).fetchone()["c"]
        tables = conn.execute(
            "SELECT COUNT(*) c FROM sqlite_master WHERE type='table'"
        ).fetchone()["c"]
    return {
        "ok": True,
        "product": PRODUCT,
        "domain": PRODUCT_META["domain"],
        "sub_direction": PRODUCT_META["sub"],
        "skeleton": SKELETON,
        "chains": chains,
        "lock_intents": intents,
        "sealed_witnesses": sealed,
        "tables": tables,
        "db": str(DB_PATH),
    }


app.mount("/assets", StaticFiles(directory=str(FRONTEND)), name="assets")


@app.get("/")
def index():
    return FileResponse(FRONTEND / "index.html")
''',
    )


def write_frontend() -> None:
    fe = ROOT / "scripts" / "frontend_pack"
    w("frontend/index.html", (fe / "index.html").read_text(encoding="utf-8"))
    w("frontend/css/app.css", (fe / "app.css").read_text(encoding="utf-8"))
    w("frontend/js/api.js", (fe / "api.js").read_text(encoding="utf-8"))
    w("frontend/js/app.js", (fe / "app.js").read_text(encoding="utf-8"))
    for v in (fe / "views").glob("*.js"):
        w(f"frontend/js/views/{v.name}", v.read_text(encoding="utf-8"))


def write_tests() -> None:
    w("tests/test_smoke.py", (ROOT / "scripts" / "tests_pack" / "test_smoke.py").read_text(encoding="utf-8"))
    w("tests/test_paths.py", (ROOT / "scripts" / "tests_pack" / "test_paths.py").read_text(encoding="utf-8"))


def main() -> None:
    drop_oreassay_modules()
    write_root()
    write_policies()
    write_auth_patch()
    write_locks_patch()
    write_all_svcs()
    write_fixtures()
    write_app()
    write_frontend()
    write_tests()
    print("morph OK", ROOT)


if __name__ == "__main__":
    main()