# 青杠树服务中台（qinggangshu-backend）

青杠树景区机器人导览导购项目的本地服务中台：FastAPI + SQLite 普通 Web 后端（不碰 ROS2 / PC1）。
最终打成 ARM64 容器跑在 X2 的 PC2 上（Ubuntu 22.04，systemd --user + rootless podman），由 ma 的 Agent（LinkSoul）通过 HTTP 调用。

## 环境

- Python 3.11+、[uv](https://docs.astral.sh/uv/)、sqlite3
- 首次安装依赖：`uv sync`

## 启动（本地联调）

```bash
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- 健康检查：`GET /health` → `{"ok": true, "app": "Qinggangshu Backend", "rss_mb": 77.7}`
- Swagger：`http://<本机IP>:8000/docs`
- 写入 seed 数据（可重复执行）：`uv run python scripts/seed_sku.py`
- 配置：复制 `.env.example` 为 `.env`，`FEISHU_WEBHOOK` 留空时工单 `webhook_status` 记 `skipped`

## 已实现接口（P0）

契约详见 [api-contract.md](api-contract.md)。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 存活检查，带 `rss_mb` |
| GET | `/api/sku/{sku_id}` | 查 SKU 价签（给 Agent 工具 `get_sku_price`）；不存在/软删 404 |
| PATCH | `/api/admin/sku/{sku_id}` | SKU 热更新（局部更新，`version+1`） |
| POST | `/api/tickets` | 工单上报（201；可选飞书 Webhook，默认不接 → `webhook_status=skipped`） |
| GET | `/api/tickets` | 工单列表：按 status/category/severity/source/webhook_status/ticket_no/session_id 筛选 + `limit/offset` 分页 |
| GET | `/api/tickets/{ticket_id}` | 查工单 |
| PATCH | `/api/admin/tickets/{ticket_id}` | 工单处置：转交 `assignee`、状态 `open/in_progress/closed`、处理结果 `resolution`（关闭自动写 `closed_at`） |
| POST | `/api/admin/tickets/{ticket_id}/webhook` | 重发飞书通知（可选：启用飞书后对 `failed/skipped` 工单补发，202 后台发送） |
| POST | `/api/stats` | 运营流水上报（201，返回 `{"id": n}`）；`event_type=safety` 记录人工接管/急停/故障提示 |

## 脚本

| 脚本 | 用途 |
|---|---|
| `scripts/seed_sku.py` | 写入 seed SKU（幂等）：`HZXT-INC-001` 联调价签 + 华藏香堂 22 个香品商品（`HZXT-INC-002`~`023`，含香魂四韵/朴真茗香礼盒装与单盒装各两个独立 SKU；暂无报价，占位 `available=0` / `out_of_stock`） |
| `scripts/stress_test.py` | 并发压测：`uv run python scripts/stress_test.py --base-url http://127.0.0.1:8000 --workers 50` |
| `scripts/smoke_ticket_flow.py` | 问题受理与安全运行冒烟：建单→筛选→转交→关闭→处理结果→safety 事件→异常分支；`uv run python scripts/smoke_ticket_flow.py --base-url http://127.0.0.1:8000` |
| `scripts/backup.sh` | 备份 SQLite（`.backup`）+ 拷 `maps/` + 校验 `integrity_check`/各表行数；`KEEP` 默认保留 14 份 |
| `scripts/check_pc2.sh` | PC2 巡检：容器状态、`/health`、近 24h webhook 失败工单数；用法 `scripts/check_pc2.sh user@pc2-host` |

定时任务（crontab -e）：

```cron
# 每天 23:00 备份（先手动跑一次 scripts/backup.sh 确保 backups/ 存在）
0 23 * * * /home/aitech/qinggangshu-backend/scripts/backup.sh >> /home/aitech/qinggangshu-backend/backups/backup.log 2>&1
# 每 30 分钟巡检 PC2（开发机上）
*/30 * * * * /home/aitech/qinggangshu-backend/scripts/check_pc2.sh >> /home/aitech/qinggangshu-backend/backups/check_pc2.log 2>&1
```

## 部署（PC2 ARM64 容器）

```bash
# 在 PC2 的 ~/qinggangshu-backend 下构建镜像（arm64）
podman build -t localhost/qinggangshu-backend:latest .
# 封板前离线留存
podman save localhost/qinggangshu-backend:latest -o qinggangshu-backend.tar

# systemd --user 常驻（Restart=on-failure / RestartSec=5）
mkdir -p ~/.config/systemd/user
cp scripts/systemd/qinggangshu-backend.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now qinggangshu-backend.service
loginctl enable-linger "$USER"   # 不登录也自启（需 sudo）
```

- 容器把 `~/qinggangshu-backend/data` 挂到 `/app/data`，`--env-file .env`
- 临时手动跑：`podman run -d --restart unless-stopped --name qinggangshu-backend -p 8000:8000 -v $PWD/data:/app/data:Z --env-file .env localhost/qinggangshu-backend:latest`

## 目录

```
app/
  main.py          FastAPI 入口、/health、RSS 中间件（单请求涨超 5MB 记 warning）
  db.py            SQLite 引擎 + 连接级 PRAGMA、init_db()、get_session()
  core/config.py   配置（.env）
  models/          SQLModel 表定义：POI / SKU / Ticket / Stat
  api/             路由：sku.py（含 admin PATCH）、tickets.py、stats.py
  services/webhook.py  飞书 Webhook 发送（指数退避重试）与工单投递
scripts/           seed_sku.py、backup.sh、check_pc2.sh、stress_test.py、systemd/
docs/景区资料.md   景区资料结构化整理（景点/商户/路线/华藏香堂香品），供 POI/SKU/文案用
docs/部署联调测试手册.md  本地联调 → PC2 部署 → 测试分层与现场注意事项
docs/现场确认清单.md  现场与景区/团队对齐「问题受理与安全运行」的 4 项确认 + 演示 8 步 + 记录表
docs/Swagger操作手册.md  /docs 怎么用：各接口怎么填、常见 422/404 排查、清理测试数据
docs/SKU清单.md  全部 23 个 SKU 一览（联调价签 + 华藏香堂 22 个香品商品）与查询/热更新方式
Dockerfile/.dockerignore
api-contract.md    给 ma / LinkSoul 的接口契约
data/              SQLite 数据库文件（不入库）
backups/           备份输出（不入库）
```

## 数据库

- SQLite，`data/qinggangshu.db`（可用 `.env` 的 `DB_PATH` 改）
- 连接 PRAGMA：`journal_mode=WAL`、`synchronous=NORMAL`、`foreign_keys=ON`、`busy_timeout=5000`
- 价格统一用整数分（`price_cents`），SKU 软删除（`is_deleted`）
- `ticket_no` 形如 `QGS-YYYYMMDD-NNNN`（UTC 日期 + 当日序号），进程内加锁串行取号
- 启动时 `init_db()` 会给老库补新增列（如 `tickets.resolution`），幂等
- 报表/接口统计用索引：`tickets(created_at, category, status, webhook_status)`、`stats(session_id, event_type, created_at)`
