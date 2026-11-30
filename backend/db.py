"""SQLite 初始化与跨链桥夹具种子。"""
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
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    # 满期释放互斥并发争用：遇锁等待而非立即抛 database is locked
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def connect_autocommit() -> sqlite3.Connection:
    """autocommit 连接（isolation_level=None）：调用方完全手写 BEGIN/COMMIT/ROLLBACK。

    供满期释放互斥这类需要 BEGIN IMMEDIATE 串行化的写路径使用，
    避免 sqlite3 模块隐式事务与手写事务控制互相干扰。
    """
    DATA.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(
        DB_PATH, check_same_thread=False, timeout=30.0, isolation_level=None
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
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
CREATE UNIQUE INDEX IF NOT EXISTS ux_release_orders_one_released_per_intent
ON release_orders(intent_id) WHERE status='released';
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
