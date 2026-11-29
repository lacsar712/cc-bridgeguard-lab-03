# -*- coding: utf-8 -*-
"""一次性生成 bridgeguard 母仓全部资源文件。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def w(rel: str, text: str) -> None:
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if not text.endswith("\n"):
        text += "\n"
    p.write_text(text, encoding="utf-8")


DB_PY = r'''"""SQLite 初始化与跨链桥夹具种子。"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

from models import DOMAIN, PRODUCT_NAME, SKELETON, SUB_DIRECTION, USERS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB_PATH = DATA / "app.db"
FIXTURES = ROOT / "fixtures"
FRONTEND = ROOT / "frontend"

PRODUCT_META = {
    "name": PRODUCT_NAME,
    "skeleton": SKELETON,
    "domain": DOMAIN,
    "sub": SUB_DIRECTION,
}


def connect() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS chains(
  id INTEGER PRIMARY KEY,
  chain_code TEXT UNIQUE NOT NULL,
  display_name TEXT NOT NULL,
  native_symbol TEXT NOT NULL,
  finality_blocks INTEGER NOT NULL DEFAULT 12,
  status TEXT NOT NULL,
  rpc_hint TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS bridges(
  id INTEGER PRIMARY KEY,
  bridge_code TEXT UNIQUE NOT NULL,
  title TEXT NOT NULL,
  src_chain_id INTEGER NOT NULL REFERENCES chains(id),
  dst_chain_id INTEGER NOT NULL REFERENCES chains(id),
  daily_cap_wei TEXT NOT NULL DEFAULT '0',
  status TEXT NOT NULL,
  challenge_hours INTEGER NOT NULL DEFAULT 72,
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS relayers(
  id INTEGER PRIMARY KEY,
  relayer_code TEXT UNIQUE NOT NULL,
  bridge_id INTEGER NOT NULL REFERENCES bridges(id),
  endpoint TEXT NOT NULL,
  pubkey TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL,
  last_heartbeat REAL,
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS lock_intents(
  id INTEGER PRIMARY KEY,
  intent_code TEXT UNIQUE NOT NULL,
  bridge_id INTEGER NOT NULL REFERENCES bridges(id),
  src_chain_id INTEGER NOT NULL REFERENCES chains(id),
  asset_symbol TEXT NOT NULL,
  amount_wei TEXT NOT NULL,
  depositor TEXT NOT NULL,
  status TEXT NOT NULL,
  locked_at REAL,
  dst_recipient TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS attestations(
  id INTEGER PRIMARY KEY,
  witness_code TEXT UNIQUE NOT NULL,
  intent_id INTEGER NOT NULL REFERENCES lock_intents(id),
  relayer_id INTEGER REFERENCES relayers(id),
  status TEXT NOT NULL,
  proof_digest TEXT NOT NULL DEFAULT '',
  sealed_at REAL,
  sealed_by TEXT,
  challenge_anchor TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS mint_vouchers(
  id INTEGER PRIMARY KEY,
  voucher_code TEXT UNIQUE NOT NULL,
  intent_id INTEGER NOT NULL REFERENCES lock_intents(id),
  attestation_id INTEGER REFERENCES attestations(id),
  voucher_kind TEXT NOT NULL,
  status TEXT NOT NULL,
  dst_chain_id INTEGER NOT NULL REFERENCES chains(id),
  minted_amount TEXT NOT NULL DEFAULT '0',
  minted_at REAL,
  minted_by TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS challenge_locks(
  id INTEGER PRIMARY KEY,
  lock_code TEXT UNIQUE NOT NULL,
  intent_id INTEGER NOT NULL REFERENCES lock_intents(id),
  status TEXT NOT NULL,
  started_at REAL NOT NULL,
  ends_at REAL NOT NULL,
  locked_by TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS redeem_books(
  id INTEGER PRIMARY KEY,
  book_code TEXT UNIQUE NOT NULL,
  intent_id INTEGER NOT NULL REFERENCES lock_intents(id),
  challenge_lock_id INTEGER NOT NULL REFERENCES challenge_locks(id),
  mint_voucher_id INTEGER NOT NULL REFERENCES mint_vouchers(id),
  status TEXT NOT NULL,
  redeem_amount TEXT NOT NULL DEFAULT '0',
  posted_at REAL,
  posted_by TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS release_orders(
  id INTEGER PRIMARY KEY,
  release_code TEXT UNIQUE NOT NULL,
  intent_id INTEGER NOT NULL REFERENCES lock_intents(id),
  redeem_book_id INTEGER NOT NULL REFERENCES redeem_books(id),
  status TEXT NOT NULL,
  released_at REAL,
  released_by TEXT NOT NULL DEFAULT '',
  tx_ref TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS audit_logs(
  id INTEGER PRIMARY KEY,
  code TEXT UNIQUE NOT NULL,
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  target TEXT NOT NULL,
  detail TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS lock_events(
  id INTEGER PRIMARY KEY,
  code TEXT UNIQUE NOT NULL,
  resource_key TEXT NOT NULL,
  holder TEXT NOT NULL,
  action TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS change_history(
  id INTEGER PRIMARY KEY,
  entity_type TEXT NOT NULL,
  entity_id INTEGER NOT NULL,
  field_name TEXT NOT NULL,
  old_value TEXT NOT NULL,
  new_value TEXT NOT NULL,
  actor TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS risk_flags(
  id INTEGER PRIMARY KEY,
  flag_code TEXT UNIQUE NOT NULL,
  intent_id INTEGER REFERENCES lock_intents(id),
  level TEXT NOT NULL,
  reason TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at REAL NOT NULL,
  cleared_at REAL
);
CREATE TABLE IF NOT EXISTS reconcile_runs(
  id INTEGER PRIMARY KEY,
  run_code TEXT UNIQUE NOT NULL,
  bridge_id INTEGER NOT NULL REFERENCES bridges(id),
  status TEXT NOT NULL,
  mismatch_count INTEGER NOT NULL DEFAULT 0,
  started_at REAL NOT NULL,
  finished_at REAL,
  note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sessions(
  token TEXT PRIMARY KEY,
  username TEXT NOT NULL,
  role TEXT NOT NULL,
  created_at REAL NOT NULL
);
"""


def _load_json(name: str):
    path = FIXTURES / name
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def record_change(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_id: int,
    field_name: str,
    old_value: str,
    new_value: str,
    actor: str,
) -> None:
    conn.execute(
        "INSERT INTO change_history(entity_type,entity_id,field_name,old_value,new_value,actor,created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (entity_type, entity_id, field_name, old_value, new_value, actor, time.time()),
    )


def _shift_ts(raw, now: float, anchor: float = 1732800000.0):
    if raw is None:
        return None
    return now + (float(raw) - anchor)


def seed(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT COUNT(*) c FROM chains").fetchone()["c"] > 0:
        return
    now = time.time()
    anchor = 1732800000.0
    far = now + 86400 * 365

    def t(v):
        return _shift_ts(v, now, anchor)

    for row in _load_json("chains.json"):
        conn.execute(
            "INSERT INTO chains(chain_code,display_name,native_symbol,finality_blocks,status,rpc_hint,note)"
            " VALUES(?,?,?,?,?,?,?)",
            (
                row["chain_code"],
                row["display_name"],
                row["native_symbol"],
                row.get("finality_blocks", 12),
                row["status"],
                row.get("rpc_hint", ""),
                row.get("note", ""),
            ),
        )
    for row in _load_json("bridges.json"):
        conn.execute(
            "INSERT INTO bridges(bridge_code,title,src_chain_id,dst_chain_id,daily_cap_wei,status,challenge_hours,note)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (
                row["bridge_code"],
                row["title"],
                row["src_chain_id"],
                row["dst_chain_id"],
                row.get("daily_cap_wei", "0"),
                row["status"],
                row.get("challenge_hours", 72),
                row.get("note", ""),
            ),
        )
    for row in _load_json("relayers.json"):
        conn.execute(
            "INSERT INTO relayers(relayer_code,bridge_id,endpoint,pubkey,status,last_heartbeat,note)"
            " VALUES(?,?,?,?,?,?,?)",
            (
                row["relayer_code"],
                row["bridge_id"],
                row["endpoint"],
                row.get("pubkey", ""),
                row["status"],
                t(row.get("last_heartbeat", anchor)),
                row.get("note", ""),
            ),
        )
    for row in _load_json("lock_intents.json"):
        conn.execute(
            "INSERT INTO lock_intents(intent_code,bridge_id,src_chain_id,asset_symbol,amount_wei,depositor,"
            "status,locked_at,dst_recipient,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                row["intent_code"],
                row["bridge_id"],
                row["src_chain_id"],
                row["asset_symbol"],
                row["amount_wei"],
                row["depositor"],
                row["status"],
                t(row.get("locked_at")),
                row.get("dst_recipient", ""),
                row.get("note", ""),
            ),
        )
    for row in _load_json("attestations.json"):
        conn.execute(
            "INSERT INTO attestations(witness_code,intent_id,relayer_id,status,proof_digest,sealed_at,sealed_by,"
            "challenge_anchor,note) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                row["witness_code"],
                row["intent_id"],
                row.get("relayer_id"),
                row["status"],
                row.get("proof_digest", ""),
                t(row.get("sealed_at")),
                row.get("sealed_by"),
                row.get("challenge_anchor", ""),
                row.get("note", ""),
            ),
        )
    for row in _load_json("mint_vouchers.json"):
        conn.execute(
            "INSERT INTO mint_vouchers(voucher_code,intent_id,attestation_id,voucher_kind,status,dst_chain_id,"
            "minted_amount,minted_at,minted_by,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                row["voucher_code"],
                row["intent_id"],
                row.get("attestation_id"),
                row["voucher_kind"],
                row["status"],
                row["dst_chain_id"],
                row.get("minted_amount", "0"),
                t(row.get("minted_at")),
                row.get("minted_by", ""),
                row.get("note", ""),
            ),
        )
    for row in _load_json("challenge_locks.json"):
        ends = t(row.get("ends_at", anchor + 86400 * 30))
        if ends and ends < now:
            ends = far
        conn.execute(
            "INSERT INTO challenge_locks(lock_code,intent_id,status,started_at,ends_at,locked_by,note)"
            " VALUES(?,?,?,?,?,?,?)",
            (
                row["lock_code"],
                row["intent_id"],
                row["status"],
                t(row.get("started_at", anchor)),
                ends,
                row.get("locked_by", ""),
                row.get("note", ""),
            ),
        )
    for row in _load_json("redeem_books.json"):
        conn.execute(
            "INSERT INTO redeem_books(book_code,intent_id,challenge_lock_id,mint_voucher_id,status,redeem_amount,"
            "posted_at,posted_by,note) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                row["book_code"],
                row["intent_id"],
                row["challenge_lock_id"],
                row["mint_voucher_id"],
                row["status"],
                row.get("redeem_amount", "0"),
                t(row.get("posted_at")),
                row.get("posted_by", ""),
                row.get("note", ""),
            ),
        )
    for row in _load_json("release_orders.json"):
        conn.execute(
            "INSERT INTO release_orders(release_code,intent_id,redeem_book_id,status,released_at,released_by,tx_ref,note)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (
                row["release_code"],
                row["intent_id"],
                row["redeem_book_id"],
                row["status"],
                t(row.get("released_at")),
                row.get("released_by", ""),
                row.get("tx_ref", ""),
                row.get("note", ""),
            ),
        )
    for row in _load_json("audit_logs.json"):
        conn.execute(
            "INSERT INTO audit_logs(code,actor,action,target,detail,created_at) VALUES(?,?,?,?,?,?)",
            (
                row["code"],
                row["actor"],
                row["action"],
                row["target"],
                row["detail"],
                t(row.get("created_at", anchor)),
            ),
        )
    for row in _load_json("lock_events.json"):
        conn.execute(
            "INSERT INTO lock_events(code,resource_key,holder,action,reason,created_at) VALUES(?,?,?,?,?,?)",
            (
                row["code"],
                row["resource_key"],
                row["holder"],
                row["action"],
                row.get("reason", ""),
                t(row.get("created_at", anchor)),
            ),
        )
    for row in _load_json("change_history.json"):
        conn.execute(
            "INSERT INTO change_history(entity_type,entity_id,field_name,old_value,new_value,actor,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (
                row["entity_type"],
                row["entity_id"],
                row["field_name"],
                row["old_value"],
                row["new_value"],
                row["actor"],
                t(row.get("created_at", anchor)),
            ),
        )
  conn.commit()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        seed(conn)


def row_to_dict(row: sqlite3.Row | None):
    if row is None:
        return None
    return {k: row[k] for k in row.keys()}


def rows_to_list(rows) -> list:
    return [row_to_dict(r) for r in rows]


def audit(conn: sqlite3.Connection, actor: str, action: str, target: str, detail: str) -> None:
    code = f"AUD-{int(time.time() * 1000) % 10_000_000:07d}-{os.urandom(3).hex()}"
    conn.execute(
        "INSERT INTO audit_logs(code,actor,action,target,detail,created_at) VALUES(?,?,?,?,?,?)",
        (code, actor, action, target, detail, time.time()),
    )


def require_users():
    return USERS
'''

# Fix indentation error in DB_PY seed - the conn.commit should be inside seed
DB_PY = DB_PY.replace("  conn.commit()", "    conn.commit()")


MINTS_SVC = '''"""目标链铸造凭证 — 正式证须先封存见证。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from policies import count_official_mints, require_attestation_sealed

router = APIRouter(prefix="/api/xchain/mint-vouchers", tags=["mint-vouchers"])


class MintBody(BaseModel):
    voucher_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    attestation_id: int
    dst_chain_id: int
    minted_amount: str = "0"
    note: str = ""


@router.get("")
def list_vouchers(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT m.*, i.intent_code FROM mint_vouchers m "
                "JOIN lock_intents i ON i.id=m.intent_id ORDER BY m.id DESC"
            ).fetchall()
        )


@router.get("/{voucher_id}")
def get_voucher(voucher_id: int, user=Depends(current_user)):
    with connect() as conn:
        row = conn.execute("SELECT * FROM mint_vouchers WHERE id=?", (voucher_id,)).fetchone()
        if not row:
            raise HTTPException(404, "凭证不存在")
        return row_to_dict(row)


@router.post("/official")
def mint_official(body: MintBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        before = count_official_mints(conn)
        att = require_attestation_sealed(conn, body.attestation_id)
        if att["intent_id"] != body.intent_id:
            raise HTTPException(409, "见证与锁定意图不匹配")
        if conn.execute("SELECT id FROM mint_vouchers WHERE voucher_code=?", (body.voucher_code,)).fetchone():
            raise HTTPException(409, "凭证号重复")
        intent = conn.execute("SELECT * FROM lock_intents WHERE id=?", (body.intent_id,)).fetchone()
        if not intent or intent["status"] not in ("locked", "minting"):
            raise HTTPException(409, "锁定意图状态不允许铸造")
        cur = conn.execute(
            "INSERT INTO mint_vouchers(voucher_code,intent_id,attestation_id,voucher_kind,status,dst_chain_id,"
            "minted_amount,minted_at,minted_by,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                body.voucher_code,
                body.intent_id,
                body.attestation_id,
                "official",
                "active",
                body.dst_chain_id,
                body.minted_amount or intent["amount_wei"],
                time.time(),
                user["username"],
                body.note,
            ),
        )
        vid = cur.lastrowid
        after = count_official_mints(conn)
        if after != before + 1:
            conn.rollback()
            raise HTTPException(500, "正式凭证计数异常")
        conn.execute("UPDATE lock_intents SET status='minting' WHERE id=?", (body.intent_id,))
        audit(conn, user["username"], "mint.official", body.voucher_code, body.minted_amount)
        record_change(conn, "mint_vouchers", vid, "voucher_kind", "", "official", user["username"])
        conn.commit()
        return get_voucher(vid, user)


@router.post("/shadow")
def mint_shadow(body: MintBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM mint_vouchers WHERE voucher_code=?", (body.voucher_code,)).fetchone():
            raise HTTPException(409, "凭证号重复")
        cur = conn.execute(
            "INSERT INTO mint_vouchers(voucher_code,intent_id,attestation_id,voucher_kind,status,dst_chain_id,"
            "minted_amount,minted_at,minted_by,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                body.voucher_code,
                body.intent_id,
                body.attestation_id,
                "shadow",
                "active",
                body.dst_chain_id,
                body.minted_amount,
                time.time(),
                user["username"],
                body.note,
            ),
        )
        conn.commit()
        return get_voucher(cur.lastrowid, user)
'''


def gen_crud_router(
    file_name: str,
    prefix: str,
    table: str,
    code_field: str,
    title: str,
    roles: str = "operator",
    extra_post: str = "",
) -> str:
    return f'''"""{title}。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change

router = APIRouter(prefix="{prefix}", tags=["{file_name.replace('_svc.py','')}"])
{extra_post}

@router.get("")
def list_rows(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM {table} ORDER BY id DESC").fetchall())


@router.get("/{{row_id}}")
def get_row(row_id: int, user=Depends(current_user)):
    with connect() as conn:
        row = conn.execute("SELECT * FROM {table} WHERE id=?", (row_id,)).fetchone()
        if not row:
            raise HTTPException(404, "记录不存在")
        return row_to_dict(row)
'''


def main() -> None:
    w("scripts/_db_bridgeguard.py.txt", DB_PY)
    w("backend/db.py", DB_PY)

    w("scripts/svc/mints_svc.py", MINTS_SVC)

    w(
        "scripts/svc/attestations_svc.py",
        '''"""见证封存 — 铸赎链路关口。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from policies import require_intent_open

router = APIRouter(prefix="/api/xchain/witnesses", tags=["witnesses"])


class WitnessBody(BaseModel):
    witness_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    relayer_id: int | None = None
    proof_digest: str = ""
    note: str = ""


@router.get("")
def list_witnesses(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT a.*, i.intent_code FROM attestations a "
                "JOIN lock_intents i ON i.id=a.intent_id ORDER BY a.id DESC"
            ).fetchall()
        )


@router.post("")
def open_witness(body: WitnessBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        require_intent_open(conn, body.intent_id)
        if conn.execute("SELECT id FROM attestations WHERE witness_code=?", (body.witness_code,)).fetchone():
            raise HTTPException(409, "见证号重复")
        cur = conn.execute(
            "INSERT INTO attestations(witness_code,intent_id,relayer_id,status,proof_digest,sealed_at,sealed_by,"
            "challenge_anchor,note) VALUES(?,?,?,?,?,?,?,?,?)",
            (body.witness_code, body.intent_id, body.relayer_id, "draft", body.proof_digest, None, None, "", body.note),
        )
        conn.commit()
        return get_witness(cur.lastrowid, user)


@router.get("/{witness_id}")
def get_witness(witness_id: int, user=Depends(current_user)):
    with connect() as conn:
        row = conn.execute("SELECT * FROM attestations WHERE id=?", (witness_id,)).fetchone()
        if not row:
            raise HTTPException(404, "见证不存在")
        return row_to_dict(row)


@router.post("/{witness_id}/seal")
def seal_witness(witness_id: int, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        row = conn.execute("SELECT * FROM attestations WHERE id=?", (witness_id,)).fetchone()
        if not row:
            raise HTTPException(404, "见证不存在")
        if row["status"] == "sealed":
            return row_to_dict(row)
        if row["status"] != "draft":
            raise HTTPException(409, "仅草案可封存")
        anchor = f"CH-{witness_id}-{int(time.time())}"
        conn.execute(
            "UPDATE attestations SET status='sealed', sealed_at=?, sealed_by=?, challenge_anchor=? WHERE id=?",
            (time.time(), user["username"], anchor, witness_id),
        )
        record_change(conn, "attestations", witness_id, "status", "draft", "sealed", user["username"])
        audit(conn, user["username"], "witness.seal", row["witness_code"], anchor)
        conn.commit()
        return get_witness(witness_id, user)
''',
    )

    # chains
    w(
        "scripts/svc/chains_svc.py",
        '''"""公链元数据台账。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/chains", tags=["chains"])


class ChainBody(BaseModel):
    chain_code: str = Field(min_length=2, max_length=24)
    display_name: str
    native_symbol: str
    finality_blocks: int = 12
    status: str = "active"
    rpc_hint: str = ""
    note: str = ""


@router.get("")
def list_chains(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM chains ORDER BY id").fetchall())


@router.post("")
def create_chain(body: ChainBody, user=Depends(require_roles("admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM chains WHERE chain_code=?", (body.chain_code,)).fetchone():
            raise HTTPException(409, "链码重复")
        cur = conn.execute(
            "INSERT INTO chains(chain_code,display_name,native_symbol,finality_blocks,status,rpc_hint,note)"
            " VALUES(?,?,?,?,?,?,?)",
            (
                body.chain_code,
                body.display_name,
                body.native_symbol,
                body.finality_blocks,
                body.status,
                body.rpc_hint,
                body.note,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM chains WHERE id=?", (cur.lastrowid,)).fetchone()
        return row_to_dict(row)
''',
    )

    w(
        "scripts/svc/bridges_svc.py",
        '''"""跨链桥路由配置。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/bridges", tags=["bridges"])


class BridgeBody(BaseModel):
    bridge_code: str = Field(min_length=2, max_length=32)
    title: str
    src_chain_id: int
    dst_chain_id: int
    daily_cap_wei: str = "0"
    status: str = "open"
    challenge_hours: int = 72
    note: str = ""


@router.get("")
def list_bridges(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT b.*, sc.display_name src_name, dc.display_name dst_name "
                "FROM bridges b JOIN chains sc ON sc.id=b.src_chain_id "
                "JOIN chains dc ON dc.id=b.dst_chain_id ORDER BY b.id"
            ).fetchall()
        )


@router.post("")
def create_bridge(body: BridgeBody, user=Depends(require_roles("admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM bridges WHERE bridge_code=?", (body.bridge_code,)).fetchone():
            raise HTTPException(409, "桥码重复")
        cur = conn.execute(
            "INSERT INTO bridges(bridge_code,title,src_chain_id,dst_chain_id,daily_cap_wei,status,challenge_hours,note)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (
                body.bridge_code,
                body.title,
                body.src_chain_id,
                body.dst_chain_id,
                body.daily_cap_wei,
                body.status,
                body.challenge_hours,
                body.note,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM bridges WHERE id=?", (cur.lastrowid,)).fetchone()
        return row_to_dict(row)
''',
    )

    w(
        "scripts/svc/lock_intents_svc.py",
        '''"""原链锁定意图登记。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from policies import guard_write_path

router = APIRouter(prefix="/api/xchain/lock-intents", tags=["lock-intents"])


class IntentBody(BaseModel):
    intent_code: str = Field(min_length=2, max_length=40)
    bridge_id: int
    src_chain_id: int
    asset_symbol: str
    amount_wei: str
    depositor: str
    dst_recipient: str = ""
    note: str = ""


@router.get("")
def list_intents(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT li.*, b.title bridge_title FROM lock_intents li "
                "JOIN bridges b ON b.id=li.bridge_id ORDER BY li.id DESC"
            ).fetchall()
        )


@router.post("")
def create_intent(body: IntentBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM lock_intents WHERE intent_code=?", (body.intent_code,)).fetchone():
            raise HTTPException(409, "意图号重复")
        cur = conn.execute(
            "INSERT INTO lock_intents(intent_code,bridge_id,src_chain_id,asset_symbol,amount_wei,depositor,"
            "status,locked_at,dst_recipient,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                body.intent_code,
                body.bridge_id,
                body.src_chain_id,
                body.asset_symbol,
                body.amount_wei,
                body.depositor,
                "draft",
                None,
                body.dst_recipient,
                body.note,
            ),
        )
        conn.commit()
        return get_intent(cur.lastrowid, user)


@router.get("/{intent_id}")
def get_intent(intent_id: int, user=Depends(current_user)):
    with connect() as conn:
        row = conn.execute("SELECT * FROM lock_intents WHERE id=?", (intent_id,)).fetchone()
        if not row:
            raise HTTPException(404, "意图不存在")
        return row_to_dict(row)


@router.post("/{intent_id}/lock")
def lock_on_origin(intent_id: int, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        guard_write_path(conn, f"intent:{intent_id}", user["username"])
        row = conn.execute("SELECT * FROM lock_intents WHERE id=?", (intent_id,)).fetchone()
        if not row:
            raise HTTPException(404, "意图不存在")
        if row["status"] != "draft":
            raise HTTPException(409, "仅草案可锁定原链")
        conn.execute(
            "UPDATE lock_intents SET status='locked', locked_at=? WHERE id=?",
            (time.time(), intent_id),
        )
        record_change(conn, "lock_intents", intent_id, "status", "draft", "locked", user["username"])
        audit(conn, user["username"], "intent.lock", row["intent_code"], row["amount_wei"])
        conn.commit()
        return get_intent(intent_id, user)
''',
    )

    w(
        "scripts/svc/redeems_svc.py",
        '''"""赎回册回写 — 须挑战期锁。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from policies import require_challenge_active

router = APIRouter(prefix="/api/xchain/redeem-books", tags=["redeem-books"])


class RedeemBody(BaseModel):
    book_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    challenge_lock_id: int
    mint_voucher_id: int
    redeem_amount: str = "0"
    note: str = ""


@router.get("")
def list_books(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM redeem_books ORDER BY id DESC").fetchall())


@router.post("/post")
def post_redeem_book(body: RedeemBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        before = conn.execute("SELECT COUNT(*) c FROM redeem_books WHERE status='posted'").fetchone()["c"]
        chal = require_challenge_active(conn, body.intent_id)
        if chal["id"] != body.challenge_lock_id:
            raise HTTPException(409, "挑战锁与意图不匹配")
        mint = conn.execute(
            "SELECT * FROM mint_vouchers WHERE id=? AND voucher_kind='official' AND status='active'",
            (body.mint_voucher_id,),
        ).fetchone()
        if not mint or mint["intent_id"] != body.intent_id:
            raise HTTPException(409, "须持有效正式凭证")
        if conn.execute("SELECT id FROM redeem_books WHERE book_code=?", (body.book_code,)).fetchone():
            raise HTTPException(409, "册号重复")
        cur = conn.execute(
            "INSERT INTO redeem_books(book_code,intent_id,challenge_lock_id,mint_voucher_id,status,redeem_amount,"
            "posted_at,posted_by,note) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                body.book_code,
                body.intent_id,
                body.challenge_lock_id,
                body.mint_voucher_id,
                "posted",
                body.redeem_amount or mint["minted_amount"],
                time.time(),
                user["username"],
                body.note,
            ),
        )
        bid = cur.lastrowid
        after = conn.execute("SELECT COUNT(*) c FROM redeem_books WHERE status='posted'").fetchone()["c"]
        if after != before + 1:
            conn.rollback()
            raise HTTPException(500, "赎回册计数异常")
        conn.execute("UPDATE lock_intents SET status='redeeming' WHERE id=?", (body.intent_id,))
        audit(conn, user["username"], "redeem.post", body.book_code, body.redeem_amount)
        record_change(conn, "redeem_books", bid, "status", "draft", "posted", user["username"])
        conn.commit()
        row = conn.execute("SELECT * FROM redeem_books WHERE id=?", (bid,)).fetchone()
        return row_to_dict(row)


@router.post("/shadow")
def shadow_redeem(body: RedeemBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM redeem_books WHERE book_code=?", (body.book_code,)).fetchone():
            raise HTTPException(409, "册号重复")
        cur = conn.execute(
            "INSERT INTO redeem_books(book_code,intent_id,challenge_lock_id,mint_voucher_id,status,redeem_amount,"
            "posted_at,posted_by,note) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                body.book_code,
                body.intent_id,
                body.challenge_lock_id,
                body.mint_voucher_id,
                "draft",
                body.redeem_amount,
                None,
                user["username"],
                body.note,
            ),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM redeem_books WHERE id=?", (cur.lastrowid,)).fetchone())
''',
    )

    w(
        "scripts/svc/challenges_svc.py",
        '''"""挑战期锁 — 赎回与释放前哨。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change

router = APIRouter(prefix="/api/xchain/challenge-locks", tags=["challenge-locks"])


class ChallengeBody(BaseModel):
    lock_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    hours: int = 72
    note: str = ""


@router.get("")
def list_challenges(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM challenge_locks ORDER BY id DESC").fetchall())


@router.post("")
def open_challenge(body: ChallengeBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        intent = conn.execute("SELECT * FROM lock_intents WHERE id=?", (body.intent_id,)).fetchone()
        if not intent:
            raise HTTPException(404, "意图不存在")
        if intent["status"] not in ("minting", "redeeming", "locked"):
            raise HTTPException(409, "意图阶段不可开挑战期")
        if conn.execute("SELECT id FROM challenge_locks WHERE lock_code=?", (body.lock_code,)).fetchone():
            raise HTTPException(409, "挑战锁号重复")
        started = time.time()
        ends = started + body.hours * 3600
        cur = conn.execute(
            "INSERT INTO challenge_locks(lock_code,intent_id,status,started_at,ends_at,locked_by,note)"
            " VALUES(?,?,?,?,?,?,?)",
            (body.lock_code, body.intent_id, "active", started, ends, user["username"], body.note),
        )
        audit(conn, user["username"], "challenge.open", body.lock_code, f"{body.hours}h")
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM challenge_locks WHERE id=?", (cur.lastrowid,)).fetchone())


@router.post("/{lock_id}/clear")
def clear_challenge(lock_id: int, user=Depends(require_roles("admin"))):
    with connect() as conn:
        row = conn.execute("SELECT * FROM challenge_locks WHERE id=?", (lock_id,)).fetchone()
        if not row:
            raise HTTPException(404, "挑战锁不存在")
        if time.time() < row["ends_at"]:
            raise HTTPException(409, "挑战期未满不可清锁")
        conn.execute("UPDATE challenge_locks SET status='cleared' WHERE id=?", (lock_id,))
        record_change(conn, "challenge_locks", lock_id, "status", "active", "cleared", user["username"])
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM challenge_locks WHERE id=?", (lock_id,)).fetchone())
''',
    )

    w(
        "scripts/svc/releases_svc.py",
        '''"""原链释放令 — 须赎回册与挑战满期。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import audit, connect, row_to_dict, rows_to_list, record_change
from policies import challenge_period_cleared, require_redeem_posted

router = APIRouter(prefix="/api/xchain/origin-releases", tags=["origin-releases"])


class ReleaseBody(BaseModel):
    release_code: str = Field(min_length=2, max_length=40)
    intent_id: int
    redeem_book_id: int
    challenge_lock_id: int
    tx_ref: str = ""
    note: str = ""


@router.get("")
def list_releases(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM release_orders ORDER BY id DESC").fetchall())


@router.post("/execute")
def execute_release(body: ReleaseBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        require_redeem_posted(conn, body.intent_id)
        chal = conn.execute("SELECT * FROM challenge_locks WHERE id=?", (body.challenge_lock_id,)).fetchone()
        if not chal or chal["intent_id"] != body.intent_id:
            raise HTTPException(409, "挑战锁不匹配")
        if not challenge_period_cleared(conn, body.challenge_lock_id):
            raise HTTPException(409, "挑战期未满不可释放原链资产")
        book = conn.execute(
            "SELECT * FROM redeem_books WHERE id=? AND status='posted'", (body.redeem_book_id,)
        ).fetchone()
        if not book or book["intent_id"] != body.intent_id:
            raise HTTPException(409, "赎回册无效")
        if conn.execute("SELECT id FROM release_orders WHERE release_code=?", (body.release_code,)).fetchone():
            raise HTTPException(409, "释放号重复")
        cur = conn.execute(
            "INSERT INTO release_orders(release_code,intent_id,redeem_book_id,status,released_at,released_by,tx_ref,note)"
            " VALUES(?,?,?,?,?,?,?,?)",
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
        conn.execute("UPDATE lock_intents SET status='released' WHERE id=?", (body.intent_id,))
        audit(conn, user["username"], "release.execute", body.release_code, body.tx_ref)
        record_change(conn, "release_orders", cur.lastrowid, "status", "pending", "released", user["username"])
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM release_orders WHERE id=?", (cur.lastrowid,)).fetchone())
''',
    )

    w(
        "scripts/svc/relayers_svc.py",
        '''"""中继节点心跳与路由。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/relayers", tags=["relayers"])


class HeartbeatBody(BaseModel):
    relayer_id: int
    status: str = "online"


@router.get("")
def list_relayers(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(
            conn.execute(
                "SELECT r.*, b.bridge_code FROM relayers r JOIN bridges b ON b.id=r.bridge_id ORDER BY r.id"
            ).fetchall()
        )


@router.post("/heartbeat")
def heartbeat(body: HeartbeatBody, user=Depends(require_roles("operator", "admin"))):
    with connect() as conn:
        row = conn.execute("SELECT * FROM relayers WHERE id=?", (body.relayer_id,)).fetchone()
        if not row:
            raise HTTPException(404, "中继不存在")
        conn.execute(
            "UPDATE relayers SET status=?, last_heartbeat=? WHERE id=?",
            (body.status, time.time(), body.relayer_id),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM relayers WHERE id=?", (body.relayer_id,)).fetchone())
''',
    )

    w(
        "scripts/svc/reconcile_svc.py",
        '''"""桥两侧余额对账跑批。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/reconcile", tags=["reconcile"])


class ReconcileBody(BaseModel):
    run_code: str = Field(min_length=2, max_length=32)
    bridge_id: int
    note: str = ""


@router.get("/runs")
def list_runs(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM reconcile_runs ORDER BY id DESC").fetchall())


@router.post("/runs")
def start_run(body: ReconcileBody, user=Depends(require_roles("admin"))):
    with connect() as conn:
        bridge = conn.execute("SELECT id FROM bridges WHERE id=?", (body.bridge_id,)).fetchone()
        if not bridge:
            raise HTTPException(404, "桥不存在")
        intents = conn.execute(
            "SELECT COUNT(*) c FROM lock_intents WHERE bridge_id=?", (body.bridge_id,)
        ).fetchone()["c"]
        mints = conn.execute(
            "SELECT COUNT(*) c FROM mint_vouchers m JOIN lock_intents i ON i.id=m.intent_id "
            "WHERE i.bridge_id=? AND m.voucher_kind='official'",
            (body.bridge_id,),
        ).fetchone()["c"]
        mismatch = abs(intents - mints)
        cur = conn.execute(
            "INSERT INTO reconcile_runs(run_code,bridge_id,status,mismatch_count,started_at,finished_at,note)"
            " VALUES(?,?,?,?,?,?,?)",
            (body.run_code, body.bridge_id, "done", mismatch, time.time(), time.time(), body.note),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM reconcile_runs WHERE id=?", (cur.lastrowid,)).fetchone())
''',
    )

    w(
        "scripts/svc/risk_svc.py",
        '''"""高风险意图旗标。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user, require_roles
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/xchain/risk", tags=["risk"])


class FlagBody(BaseModel):
    flag_code: str = Field(min_length=2, max_length=32)
    intent_id: int | None = None
    level: str = "medium"
    reason: str


@router.get("/flags")
def list_flags(user=Depends(current_user)):
    with connect() as conn:
        return rows_to_list(conn.execute("SELECT * FROM risk_flags ORDER BY id DESC").fetchall())


@router.post("/flags")
def raise_flag(body: FlagBody, user=Depends(require_roles("admin"))):
    with connect() as conn:
        if conn.execute("SELECT id FROM risk_flags WHERE flag_code=?", (body.flag_code,)).fetchone():
            raise HTTPException(409, "旗标重复")
        cur = conn.execute(
            "INSERT INTO risk_flags(flag_code,intent_id,level,reason,status,created_at,cleared_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (body.flag_code, body.intent_id, body.level, body.reason, "open", time.time(), None),
        )
        conn.commit()
        return row_to_dict(conn.execute("SELECT * FROM risk_flags WHERE id=?", (cur.lastrowid,)).fetchone())
''',
    )

    w(
        "scripts/svc/dashboard_svc.py",
        '''"""守卫台总览。"""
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
''',
    )

    w(
        "scripts/svc/stubs_svc.py",
        '''"""题面空桩 — 预言机终局 / 合规筛查。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from auth import current_user

router = APIRouter(prefix="/api/stubs", tags=["stubs"])


@router.get("")
def list_stubs(user=Depends(current_user)):
    return [
        {
            "key": "oracle_finality_bridge",
            "title": "终局性预言机桥",
            "status": "not_implemented",
            "path": "/api/stubs/oracle_finality_bridge",
        },
        {
            "key": "compliance_screen_bridge",
            "title": "合规筛查桥",
            "status": "not_implemented",
            "path": "/api/stubs/compliance_screen_bridge",
        },
    ]


@router.api_route("/oracle_finality_bridge", methods=["GET", "POST"])
def oracle_finality_bridge(user=Depends(current_user)):
    return JSONResponse(
        status_code=501,
        content={"detail": "oracle_finality_bridge 空桩未实现", "stub": "oracle_finality_bridge"},
    )


@router.api_route("/compliance_screen_bridge", methods=["GET", "POST"])
def compliance_screen_bridge(user=Depends(current_user)):
    return JSONResponse(
        status_code=501,
        content={"detail": "compliance_screen_bridge 空桩未实现", "stub": "compliance_screen_bridge"},
    )
''',
    )

    # fixtures
    fixtures = {
        "chains.json": [
            {"chain_code": "ETH-MAIN", "display_name": "以太坊主网", "native_symbol": "ETH", "finality_blocks": 12, "status": "active", "rpc_hint": "https://eth.example", "note": ""},
            {"chain_code": "ARB-ONE", "display_name": "Arbitrum One", "native_symbol": "ETH", "finality_blocks": 1, "status": "active", "rpc_hint": "https://arb.example", "note": ""},
            {"chain_code": "OP-MAIN", "display_name": "Optimism", "native_symbol": "ETH", "finality_blocks": 1, "status": "active", "note": ""},
        ],
        "bridges.json": [
            {"bridge_code": "BG-ETH-ARB", "title": "以太坊→Arbitrum 铸赎桥", "src_chain_id": 1, "dst_chain_id": 2, "daily_cap_wei": "500000000000000000000", "status": "open", "challenge_hours": 72, "note": "主链路"},
            {"bridge_code": "BG-ETH-OP", "title": "以太坊→Optimism 铸赎桥", "src_chain_id": 1, "dst_chain_id": 3, "daily_cap_wei": "200000000000000000000", "status": "throttled", "challenge_hours": 48, "note": ""},
        ],
        "relayers.json": [
            {"relayer_code": "RL-ARB-A", "bridge_id": 1, "endpoint": "wss://relay-arb-a.local", "pubkey": "0xrelaya", "status": "online", "last_heartbeat": 1732803600.0, "note": ""},
            {"relayer_code": "RL-OP-B", "bridge_id": 2, "endpoint": "wss://relay-op-b.local", "pubkey": "0xrelayb", "status": "degraded", "last_heartbeat": 1732807200.0, "note": ""},
        ],
        "lock_intents.json": [
            {"intent_code": "INT-9001", "bridge_id": 1, "src_chain_id": 1, "asset_symbol": "WETH", "amount_wei": "1500000000000000000", "depositor": "0xdep001", "status": "locked", "locked_at": 1732801000.0, "dst_recipient": "0xdst001", "note": "已锁原链"},
            {"intent_code": "INT-9002", "bridge_id": 1, "src_chain_id": 1, "asset_symbol": "USDC", "amount_wei": "2500000000", "depositor": "0xdep002", "status": "locked", "locked_at": 1732802000.0, "dst_recipient": "0xdst002", "note": "待见证"},
            {"intent_code": "INT-9003", "bridge_id": 2, "src_chain_id": 1, "asset_symbol": "WETH", "amount_wei": "800000000000000000", "depositor": "0xdep003", "status": "minting", "locked_at": 1732800500.0, "dst_recipient": "0xdst003", "note": "铸造中"},
        ],
        "attestations.json": [
            {"witness_code": "WIT-7001", "intent_id": 1, "relayer_id": 1, "status": "sealed", "proof_digest": "0xproof7001", "sealed_at": 1732803000.0, "sealed_by": "operator", "challenge_anchor": "CH-1", "note": ""},
            {"witness_code": "WIT-7002", "intent_id": 2, "relayer_id": 1, "status": "draft", "proof_digest": "0xproof7002", "sealed_at": None, "sealed_by": None, "challenge_anchor": "", "note": "未封存"},
            {"witness_code": "WIT-7003", "intent_id": 3, "relayer_id": 2, "status": "sealed", "proof_digest": "0xproof7003", "sealed_at": 1732804000.0, "sealed_by": "operator", "challenge_anchor": "CH-3", "note": ""},
        ],
        "mint_vouchers.json": [
            {"voucher_code": "MVT-5001", "intent_id": 1, "attestation_id": 1, "voucher_kind": "official", "status": "active", "dst_chain_id": 2, "minted_amount": "1500000000000000000", "minted_at": 1732803200.0, "minted_by": "operator", "note": ""},
            {"voucher_code": "MVT-5003", "intent_id": 3, "attestation_id": 3, "voucher_kind": "official", "status": "active", "dst_chain_id": 3, "minted_amount": "800000000000000000", "minted_at": 1732804200.0, "minted_by": "operator", "note": ""},
        ],
        "challenge_locks.json": [
            {"lock_code": "CHL-3001", "intent_id": 1, "status": "active", "started_at": 1732803300.0, "ends_at": 1733062500.0, "locked_by": "admin", "note": ""},
            {"lock_code": "CHL-3003", "intent_id": 3, "status": "active", "started_at": 1732804300.0, "ends_at": 1733063500.0, "locked_by": "admin", "note": ""},
        ],
        "redeem_books.json": [
            {"book_code": "RDM-2001", "intent_id": 1, "challenge_lock_id": 1, "mint_voucher_id": 1, "status": "posted", "redeem_amount": "1500000000000000000", "posted_at": 1732803400.0, "posted_by": "operator", "note": ""},
        ],
        "release_orders.json": [],
        "audit_logs.json": [
            {"code": "AUD-001", "actor": "admin", "action": "bridge.open", "target": "BG-ETH-ARB", "detail": "开局", "created_at": 1732800000.0},
        ],
        "lock_events.json": [
            {"code": "LK-001", "resource_key": "intent:1", "holder": "operator", "action": "acquire", "reason": "铸赎写闸", "created_at": 1732803100.0},
        ],
        "change_history.json": [
            {"entity_type": "attestations", "entity_id": 1, "field_name": "status", "old_value": "draft", "new_value": "sealed", "actor": "operator", "created_at": 1732803000.0},
            {"entity_type": "lock_intents", "entity_id": 1, "field_name": "status", "old_value": "draft", "new_value": "locked", "actor": "operator", "created_at": 1732801000.0},
            {"entity_type": "mint_vouchers", "entity_id": 1, "field_name": "voucher_kind", "old_value": "", "new_value": "official", "actor": "operator", "created_at": 1732803200.0},
        ],
    }
    for name, data in fixtures.items():
        path = ROOT / "scripts" / "fixtures_json" / name
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    gen_frontend()
    gen_tests()
    print("gen_all OK")


def _camel(vid: str) -> str:
    return "".join(p.capitalize() for p in vid.split("_"))


def gen_frontend() -> None:
    pack = ROOT / "scripts" / "frontend_pack"
    views_dir = pack / "views"
    views_dir.mkdir(parents=True, exist_ok=True)

    nav = [
        ("dashboard", "总览"),
        ("chains", "公链台账"),
        ("bridges", "跨链桥"),
        ("intents", "锁定意图"),
        ("witnesses", "见证封存"),
        ("mints", "铸造凭证"),
        ("challenges", "挑战期锁"),
        ("redeems", "赎回册"),
        ("releases", "原链释放"),
        ("relayers", "中继节点"),
        ("reconcile", "对账跑批"),
        ("risk", "风险旗标"),
        ("history", "沿革审计"),
        ("stubs", "空桩模块"),
        ("locks", "写闸争用"),
        ("audit", "审计日志"),
    ]

    for vid, title in nav:
        cname = f"BG{_camel(vid)}View"
        if vid == "dashboard":
            extra = """
      async mounted() { await this.load(); },
      watch: { refreshKey() { this.load(); } },
      methods: {
        async load() {
          try { this.summary = await BridgeAPI.dashboard(); }
          catch (e) { this.error = e.message; }
        },
      },"""
            tpl_cols = """
        <div class="stat"><span>公链</span><b>{{ summary.chains }}</b></div>
        <div class="stat"><span>跨链桥</span><b>{{ summary.bridges }}</b></div>
        <div class="stat"><span>锁定意图</span><b>{{ summary.lock_intents }}</b></div>
        <div class="stat"><span>封存见证</span><b>{{ summary.sealed_witnesses }}</b></div>
        <div class="stat"><span>正式凭证</span><b>{{ summary.official_vouchers }}</b></div>
        <div class="stat"><span>赎回入账</span><b>{{ summary.posted_redeems }}</b></div>"""
        elif vid == "stubs":
            extra = """
      async mounted() { await this.load(); },
      methods: {
        async load() { this.rows = await BridgeAPI.stubs(); },
        async ping(key) {
          try { await BridgeAPI.callStub(key); this.note = '意外成功'; }
          catch (e) { this.note = 'HTTP ' + e.status; }
        },
      },"""
            tpl_cols = """
        <li v-for="s in rows" :key="s.key">
          {{ s.title }} — <button @click="ping(s.key)">探测</button> {{ note }}
        </li>"""
        elif vid == "history":
            extra = """
      data() { return { timeline: null, error: '' }; },
      async mounted() { await this.load(); },
      methods: {
        async load() { this.timeline = await BridgeAPI.timeline(); },
      },"""
            tpl_cols = """
        <h3>审计</h3>
        <ul class="dense"><li v-for="a in timeline.audits" :key="a.id">{{ a.action }} · {{ a.target }}</li></ul>
        <h3>沿革</h3>
        <ul class="dense"><li v-for="c in timeline.changes" :key="c.id">{{ c.entity_type }}#{{ c.entity_id }}</li></ul>"""
        else:
            extra = f"""
      data() {{ return {{ rows: [], error: '', note: '' }}; }},
      async mounted() {{ await this.reload(); }},
      watch: {{ refreshKey() {{ this.reload(); }} }},
      methods: {{
        async reload() {{
          try {{
            this.rows = await BridgeAPI.list_{vid}();
            this.error = '';
          }} catch (e) {{ this.error = e.message; }}
        }},
      }},"""
            tpl_cols = """
        <table class="data-table" v-if="rows.length">
          <thead><tr><th>ID</th><th>详情</th><th>状态</th></tr></thead>
          <tbody>
            <tr v-for="r in rows" :key="r.id">
              <td>{{ r.id }}</td>
              <td class="mono">{{ JSON.stringify(r).slice(0,120) }}…</td>
              <td>{{ r.status || r.voucher_kind || '—' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="hint">暂无记录</p>"""

        help_block = f"""
      <details class="help-block">
        <summary>守卫台说明 · {title}</summary>
        <p>本页用于观测跨链铸赎守卫台中的{title}数据。正式铸造凭证须先封存见证；赎回册回写须已开挑战期锁；原链释放在挑战满期且赎回册入账后方可执行。</p>
        <p>影子草案路径仅供题面 H3 切口预留，不计入正式账口径。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>写路径互斥：正式拒写 vs 影子升正（须择一）</li>
          <li>空桩：终局性预言机桥、合规筛查桥返回 501</li>
        </ul>
      </details>"""
        view_js = f"""const {cname} = {{
  props: ["refreshKey"],
  data() {{
    return {{ summary: null, rows: [], error: '', note: '', filter: '' }};
  }},
  computed: {{
    filtered() {{
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    }},
  }},
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>{title}</h2>
        <p class="hint">跨链桥铸赎守卫 · {title}视图</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>
      {help_block}
      <p v-if="error" class="err">{{{{ error }}}}</p>
      {tpl_cols.replace("rows", "filtered") if "rows" in tpl_cols else tpl_cols}
    </section>
  `,{extra}
}};
"""
        w(f"scripts/frontend_pack/views/{vid}_view.js", view_js)

    api_methods = [
        "dashboard: () => req('/api/dashboard'),",
        "timeline: () => req('/api/history/timeline'),",
        "stubs: () => req('/api/stubs'),",
        "callStub: (key) => req('/api/stubs/' + key, { method: 'POST' }),",
        "list_chains: () => req('/api/xchain/chains'),",
        "list_bridges: () => req('/api/xchain/bridges'),",
        "list_intents: () => req('/api/xchain/lock-intents'),",
        "list_witnesses: () => req('/api/xchain/witnesses'),",
        "list_mints: () => req('/api/xchain/mint-vouchers'),",
        "list_challenges: () => req('/api/xchain/challenge-locks'),",
        "list_redeems: () => req('/api/xchain/redeem-books'),",
        "list_releases: () => req('/api/xchain/origin-releases'),",
        "list_relayers: () => req('/api/xchain/relayers'),",
        "list_reconcile: () => req('/api/xchain/reconcile/runs'),",
        "list_risk: () => req('/api/xchain/risk/flags'),",
        "list_locks: () => req('/api/locks'),",
        "list_audit: () => req('/api/audit'),",
    ]
    w(
        "scripts/frontend_pack/api.js",
        "window.BridgeAPI = (function () {\n"
        '  const KEY = "bridgeguard_token";\n'
        "  function token() { return localStorage.getItem(KEY) || ''; }\n"
        "  function setToken(t) { localStorage.setItem(KEY, t || ''); }\n"
        "  async function req(path, opts) {\n"
        "    opts = opts || {};\n"
        '    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});\n'
        "    const t = token();\n"
        '    if (t) headers.Authorization = "Bearer " + t;\n'
        "    const res = await fetch(path, Object.assign({}, opts, { headers }));\n"
        "    const text = await res.text();\n"
        "    let data = null;\n"
        "    try { data = text ? JSON.parse(text) : null; } catch (e) { data = { raw: text }; }\n"
        "    if (!res.ok) {\n"
        "      const err = new Error((data && data.detail) || res.statusText);\n"
        "      err.status = res.status;\n"
        "      throw err;\n"
        "    }\n"
        "    return data;\n"
        "  }\n"
        "  return {\n"
        "    getToken: token, setToken,\n"
        "    login: (u,p) => req('/api/auth/login', { method: 'POST', body: JSON.stringify({username:u,password:p}) }),\n"
        "    me: () => req('/api/auth/me'),\n"
        "    logout: () => req('/api/auth/logout', { method: 'POST' }),\n"
        "    health: () => req('/api/health'),\n"
        + "\n    ".join(api_methods)
        + "\n  };\n})();\n",
    )

    comp_lines = "\n".join(f"    {v}: BG{_camel(v)}View," for v, _ in nav)
    script_lines = "\n".join(
        f'  <script src="/assets/js/views/{v}_view.js"></script>' for v, _ in nav
    )
    nav_json = json.dumps([{"id": v, "title": t} for v, t in nav], ensure_ascii=False)

    w(
        "scripts/frontend_pack/app.js",
        f"""const {{ createApp, ref, computed, onMounted }} = Vue;
const NAV = {nav_json};

createApp({{
  components: {{
{comp_lines}
  }},
  setup() {{
    const user = ref(null);
    const page = ref('dashboard');
    const refreshKey = ref(0);
    const loginForm = ref({{ username: 'admin', password: 'bridge123' }});
    const err = ref('');
    const health = ref(null);
    const title = computed(() => (NAV.find(x => x.id === page.value) || {{}}).title || '');

    async function tryMe() {{
      if (!BridgeAPI.getToken()) return;
      try {{ user.value = await BridgeAPI.me(); err.value = ''; }}
      catch (e) {{ BridgeAPI.setToken(''); user.value = null; }}
    }}

    async function pullHealth() {{
      try {{ health.value = await BridgeAPI.health(); }} catch (e) {{ health.value = null; }}
    }}

    async function doLogin() {{
      try {{
        const res = await BridgeAPI.login(loginForm.value.username, loginForm.value.password);
        BridgeAPI.setToken(res.token);
        user.value = res;
        page.value = 'dashboard';
        refreshKey.value++;
        await pullHealth();
      }} catch (e) {{ err.value = e.message; }}
    }}

    async function doLogout() {{
      try {{ await BridgeAPI.logout(); }} catch (e) {{}}
      BridgeAPI.setToken('');
      user.value = null;
    }}

    onMounted(async () => {{ await tryMe(); await pullHealth(); }});

    return {{ user, page, refreshKey, loginForm, err, health, title, NAV, doLogin, doLogout, pullHealth }};
  }},
  template: `
    <div class="shell" v-if="!user">
      <div class="login-card">
        <h1>跨链桥铸赎守卫台</h1>
        <p class="hint">其它垂类 · web3 跨链桥资产铸赎</p>
        <input v-model="loginForm.username" placeholder="账号" />
        <input v-model="loginForm.password" type="password" placeholder="密码" />
        <button @click="doLogin">登录</button>
        <p class="err" v-if="err">{{{{ err }}}}</p>
      </div>
    </div>
    <div class="shell logged" v-else>
      <aside class="side">
        <div class="brand">BridgeGuard</div>
        <button v-for="n in NAV" :key="n.id" :class="{{ active: page === n.id }}" @click="page=n.id">{{{{ n.title }}}}</button>
        <button class="ghost" @click="doLogout">退出</button>
      </aside>
      <main class="main">
        <header class="top">
          <h1>{{{{ title }}}}</h1>
          <span v-if="health" class="pill">{{{{ health.product }}}}</span>
        </header>
        <component :is="page" :refreshKey="refreshKey" />
      </main>
    </div>
  `,
}}).mount('#app');
""",
    )

    css = (ROOT / "frontend" / "css" / "app.css").read_text(encoding="utf-8")
    css += """
/* bridgeguard theme */
:root { --bg-a: #0c1222; --bg-b: #121a2e; --accent: #5eead4; --accent2: #818cf8; }
body { background: linear-gradient(145deg, var(--bg-a), var(--bg-b)); }
.side .brand { color: var(--accent); letter-spacing: 0.08em; }
.bridge-panel .stat { border-left: 3px solid var(--accent2); padding-left: 0.6rem; }
.data-table .mono { font-size: 0.72rem; max-width: 28rem; overflow: hidden; }
.pill { background: rgba(94,234,212,0.15); color: var(--accent); }
.help-block { margin: 1rem 0; padding: 0.75rem 1rem; background: rgba(129,140,248,0.08); border-radius: 8px; }
.help-block summary { cursor: pointer; font-weight: 600; color: var(--accent2); }
.filter { margin-top: 0.5rem; width: 100%; max-width: 20rem; padding: 0.35rem 0.5rem; border-radius: 6px; border: 1px solid #334155; background: #0f172a; color: #e2e8f0; }
.bridge-panel .panel-head h2 { font-family: 'Zilla Slab', serif; }
"""
    w("scripts/frontend_pack/app.css", css)

    w(
        "scripts/frontend_pack/index.html",
        f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>跨链桥铸赎守卫台</title>
  <script src="https://unpkg.com/vue@3/dist/vue.global.prod.js"></script>
  <link rel="stylesheet" href="/assets/css/app.css" />
</head>
<body>
  <div id="app"></div>
  <script src="/assets/js/api.js"></script>
{script_lines}
  <script src="/assets/js/app.js"></script>
</body>
</html>
""",
    )


def gen_tests() -> None:
    w(
        "scripts/tests_pack/test_smoke.py",
        '''"""冒烟：健康、登录、见证门闸、空桩。"""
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
''',
    )
    w(
        "scripts/tests_pack/test_paths.py",
        '''"""路径：赎回门闸、争用锁。"""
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
''',
    )


if __name__ == "__main__":
    main()