"""跨链桥铸赎守卫台 — FastAPI 入口。"""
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


@app.get("/login")
def login_page():
    return FileResponse(FRONTEND / "index.html")
