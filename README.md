# 跨链桥铸赎守卫台（cc-bridgeguard-lab）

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
