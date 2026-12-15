# 青杠树服务中台（qinggangshu-backend）

青杠树景区机器人导览导购项目的本地服务中台：FastAPI + SQLite 普通 Web 后端（不碰 ROS2 / PC1）。
最终打成 ARM64 容器跑在 X2 的 PC2 上，由 ma 的 Agent（LinkSoul）通过 HTTP 调用。

## 环境

- Python 3.11+、[uv](https://docs.astral.sh/uv/)、sqlite3
- 首次安装依赖：`uv sync`

## 启动（本地联调）

```bash
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- 健康检查：`GET /health`
- Swagger：`http://<本机IP>:8000/docs`
- 写入 seed 数据（可重复执行）：`uv run python scripts/seed_sku.py`

## 接口契约

见 [api-contract.md](api-contract.md)（给 ma / LinkSoul 的 `get_sku_price` 工具定义）。

当前已实现：
- `GET /health`
- `GET /api/sku/{sku_id}`

## 目录

```
app/
  main.py          FastAPI 入口、/health
  db.py            SQLite 引擎、init_db()、get_session()
  core/config.py   配置（.env）
  models/          SQLModel 表定义（当前：SKU）
  api/             路由（当前：sku）
scripts/
  seed_sku.py      联调 seed 数据
data/              SQLite 数据库文件（不入库）
```

## 数据库

- SQLite，`data/qinggangshu.db`（可用 `.env` 的 `DB_PATH` 改）
- PRAGMA：WAL、foreign_keys=ON、busy_timeout=5000
- 价格统一用整数分（`price_cents`），SKU 软删除（`is_deleted`）
