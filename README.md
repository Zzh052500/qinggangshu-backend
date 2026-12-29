# 青杠树服务中台（qinggangshu-backend）

> 元苼具身智能部署态应用挑战赛 · 成都赛区 · 赛题 2「青杠树景区机器人导览导引与智能导购」的**本地服务中台**。
> 机型 AGIBOT X2；2027-01-08 技能冻结，2027-01-11 ~ 01-15 现场部署，2027-01-18 评奖。

一个**普通 FastAPI + SQLite Web 后端**（不碰 ROS2 / PC1）：把景区数据（点位、商品价签、工单、运营流水）落到本地 SQLite，供 ma 的 Agent（LinkSoul）通过 HTTP 调用；最终打成 ARM64 容器跑在 X2 的 PC2（Jetson Orin NX 16GB，Ubuntu 22.04，systemd --user + rootless podman）上。

```
游客语音/屏幕 → Agent（LinkSoul，云端/PC3）→ HTTP JSON → 本中台（PC2 容器，:8000）→ SQLite
                                └─ 知识库检索走智元独立 REST API，不经过本中台
```

---

## 给不同角色看哪里

| 你是 | 先看 |
|---|---|
| **Agent / LinkSoul 接入方（ma）** | [api-contract.md](api-contract.md)：接口字段、`get_sku_price` / `create_ticket` 工具定义、Agent 回答口径、安全事件约定 |
| **值守 / 运营 / 现场人员** | [docs/Swagger操作手册.md](docs/Swagger操作手册.md)、[docs/现场确认清单.md](docs/现场确认清单.md) |
| **部署同学** | [docs/部署联调测试手册.md](docs/部署联调测试手册.md)：本地联调 → PC2 容器 → systemd → 测试分层 |
| **数据 / 文案同学** | [docs/SKU清单.md](docs/SKU清单.md)、[docs/景区资料.md](docs/景区资料.md)、[docs/青杠树景区FAQ.xlsx](docs/青杠树景区FAQ.xlsx) |

---

## 状态一览

| 赛题任务 | 状态 |
|---|---|
| 必选 · 迎宾问答 | ✅ 团队已完成（FAQ 89 条见 `docs/青杠树景区FAQ.xlsx`） |
| 必选 · 文化导览 | ✅ 团队已完成 |
| 必选 · 路线查询与导引 | ⏳ 缺 li 的 `poi_topology.json` 坐标（POI 表只有结构、暂无接口） |
| 必选 · 商户与商品导购 | 🟡 中台侧 `GET /api/sku/{sku_id}` 价签查询就绪（华藏香堂 22 个香品为占位不可售，商户不提供价格）；待 ma 配 LinkSoul 工具 |
| 必选 · 问题受理与安全运行 | ✅ **中台侧闭环已完成**：建单 →（可选飞书通知）→ 列表/详情 → 转交/关闭 + 处理结果 → 安全事件流水；冒烟 20 项全过；现场按模拟演示走 |
| 挑战 · 个性化游览推荐 / 特色商户服务 / 连续服务与运营统计 | 🟡 中台已有 `POST /api/stats` 流水；统计看板 + CSV 导出属 P1，未做 |
| 加分项（方言、香道手作教学等） | ⏳ 未开始 |

**当前默认约定（2026-12-17）**：整体按**模拟演示**走，**不接飞书机器人**——`.env` 的 `FEISHU_WEBHOOK` 留空，工单 `webhook_status=skipped`，通知以 `GET /api/tickets` 列表 / Swagger 展示为准。飞书发送（指数退避重试）与重发接口 `POST /api/admin/tickets/{ticket_id}/webhook` 代码均保留，现场需要时填 Webhook 地址重启即启用。

---

## 快速开始

环境：Python 3.11+、[uv](https://docs.astral.sh/uv/)、sqlite3。

```bash
uv sync                                  # 首次安装依赖
cp .env.example .env                     # 默认即可用（FEISHU_WEBHOOK 留空）
uv run python scripts/seed_sku.py        # 幂等写入 23 个 SKU（可重复执行）
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- 健康检查：`GET /health` → `{"ok": true, "app": "Qinggangshu Backend", "rss_mb": 77.7}`
- 接口文档（中文）：<http://127.0.0.1:8000/docs> —— 用法见 [docs/Swagger操作手册.md](docs/Swagger操作手册.md)
- 局域网其他设备访问：`http://<本机IP>:8000/docs`（`hostname -I` 查 IP；同一 WiFi、无 AP 隔离、防火墙放行 8000）

配置（`.env`，模板见 `.env.example`）：

| 变量 | 说明 |
|---|---|
| `DB_PATH` | SQLite 路径，默认 `./data/qinggangshu.db`（容器内 `/app/data/qinggangshu.db`） |
| `FEISHU_WEBHOOK` | 飞书群机器人地址；**留空 = 不接飞书**（`webhook_status=skipped`） |
| `RSS_WARN_DELTA_MB` | 单请求 RSS 增长告警阈值（MB，默认 5.0） |

`.env` 不入库，交付时单独传。

---

## 数据表（SQLite `data/qinggangshu.db`）

连接 PRAGMA：`journal_mode=WAL`、`synchronous=NORMAL`、`foreign_keys=ON`、`busy_timeout=5000`。
启动时 `init_db()` 自动建表，并给老库幂等补新增列（如 `tickets.resolution`）。

| 表 | 说明 | 要点 |
|---|---|---|
| `poi` | 景区点位 | `poi_topology.json` 只读镜像（坐标等 li 提供，不编造）；当前仅约定 `P_HUAZANG` 华藏香堂 |
| `sku` | 商品价签 | 主键 `sku_id`；价格用整数**分**（`price_cents`）；软删 `is_deleted`；`PATCH` 热更新不重启，`version+1` |
| `tickets` | 工单 | `ticket_id`（`t_`+12位hex）、`ticket_no`（`QGS-YYYYMMDD-NNNN`，UTC 日期 + 当日序号，进程内加锁取号）；`status` open/in_progress/closed；`resolution` 处理结果；`closed_at` 自动维护；`webhook_status` pending/sent/failed/skipped |
| `stats` | 运营流水 | 对话、导引、工单、安全事件（`event_type=safety`，`intent` = takeover/estop/fault_alert/obstacle_stop，`takeover=1` 表示人工接管） |

索引用途：`tickets(created_at, category, status, webhook_status)`、`stats(session_id, event_type, created_at)`。

---

## 已实现接口

完整字段见 [api-contract.md](api-contract.md)。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 存活检查，带 `rss_mb`（单请求涨超阈值记 warning） |
| GET | `/api/sku/{sku_id}` | 查 SKU 价签（给 Agent 工具 `get_sku_price`）；不存在/软删 404 |
| PATCH | `/api/admin/sku/{sku_id}` | SKU 热更新（局部更新，`version+1`；Swagger 默认模板会覆盖字段，测试时整段替换为要改的 JSON） |
| POST | `/api/tickets` | 工单上报（201；生成工单号；配置了飞书才后台发送，不阻塞） |
| GET | `/api/tickets` | 工单列表：按 status/category/severity/source/webhook_status/ticket_no/session_id 筛选 + `limit/offset` 分页，返回 `{total, items}` |
| GET | `/api/tickets/{ticket_id}` | 查工单（路径里是 `t_` 开头的 `ticket_id`；按 `ticket_no` 查请用列表接口的 `ticket_no` 参数） |
| PATCH | `/api/admin/tickets/{ticket_id}` | 工单处置：转交 `assignee`、状态 `open/in_progress/closed`、处理结果 `resolution`；关闭自动写 `closed_at`，重开清空 |
| POST | `/api/admin/tickets/{ticket_id}/webhook` | 重发飞书通知（可选；`failed/skipped` 工单补发，202 后台发送） |
| POST | `/api/stats` | 运营流水 / 安全事件上报（201，返回 `{"id": n}`） |

---

## 脚本

| 脚本 | 用途 |
|---|---|
| `scripts/seed_sku.py` | 幂等写入 SKU seed：`HZXT-INC-001` 联调价签 + 华藏香堂 22 个香品商品（`002`~`023`，暂无报价，占位 `available=0` / `out_of_stock`） |
| `scripts/smoke_ticket_flow.py` | 问题受理与安全运行冒烟（20 项）：建单 → 筛选 → 转交 → 关闭/处理结果 → 安全事件 → 异常分支；`uv run python scripts/smoke_ticket_flow.py --base-url http://127.0.0.1:8000` |
| `scripts/stress_test.py` | 并发压测：`uv run python scripts/stress_test.py --base-url http://127.0.0.1:8000 --workers 50` |
| `scripts/backup.sh` | 备份 SQLite（`.backup` 热备）+ 拷 `maps/` + 校验 `integrity_check`/各表行数；`KEEP` 默认保留 14 份 |
| `scripts/check_pc2.sh` | PC2 巡检：容器状态、`/health`、近 24h webhook 失败工单数；`scripts/check_pc2.sh user@pc2-host` |
| `scripts/systemd/qinggangshu-backend.service` | systemd --user 单元（`Restart=on-failure`、`RestartSec=5`、挂载 `%h/qinggangshu-backend/data:/app/data:Z`） |

定时任务（crontab -e）：

```cron
# 每天 23:00 备份（先手动跑一次 scripts/backup.sh 确保 backups/ 存在）
0 23 * * * /home/aitech/qinggangshu-backend/scripts/backup.sh >> /home/aitech/qinggangshu-backend/backups/backup.log 2>&1
# 每 30 分钟巡检 PC2（开发机上）
*/30 * * * * /home/aitech/qinggangshu-backend/scripts/check_pc2.sh >> /home/aitech/qinggangshu-backend/backups/check_pc2.log 2>&1
```

---

## 部署（PC2 ARM64 容器）

详细步骤见 [docs/部署联调测试手册.md](docs/部署联调测试手册.md)。PC2 上首次部署按顺序：

```bash
# 1) 拉代码（GitHub public，无需登录）；PC2 连不上 GitHub 时见手册 2.1.1（开发机 git bundle / tar 中转）
git clone https://github.com/Zzh052500/qinggangshu-backend.git ~/qinggangshu-backend
cd ~/qinggangshu-backend
mkdir -p data
cp .env.example .env            # 不接飞书：FEISHU_WEBHOOK 留空即可（webhook_status=skipped）

# 2) 数据库二选一：
#    A 带现有数据：开发机 scripts/backup.sh 出一致快照 → scp 到 PC2 的 ~/qinggangshu-backend/data/qinggangshu.db
#    B 空库 + seed：第 3 步 build 完后执行（不 seed 的话 /api/sku/HZXT-INC-001 会 404）
#      podman run --rm -v $PWD/data:/app/data:Z --env-file .env \
#        localhost/qinggangshu-backend:latest python scripts/seed_sku.py

# 3) 在 PC2（ARM64）构建，不要在 x86 开发机 build
podman build -t localhost/qinggangshu-backend:latest .
podman save localhost/qinggangshu-backend:latest -o qinggangshu-backend.tar   # 封板前离线留存

# 4) 临时验证容器
podman run -d --restart unless-stopped --name qinggangshu-backend \
  -p 8000:8000 -v $PWD/data:/app/data:Z --env-file .env localhost/qinggangshu-backend:latest
curl http://127.0.0.1:8000/health
podman exec qinggangshu-backend python scripts/smoke_ticket_flow.py --base-url http://127.0.0.1:8000

# 5) 切 systemd --user 常驻
podman rm -f qinggangshu-backend
mkdir -p ~/.config/systemd/user
cp scripts/systemd/qinggangshu-backend.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now qinggangshu-backend.service
loginctl enable-linger "$USER"   # 需 sudo；不登录也自启

# 6) 后续更新（开发机 push 后，PC2 上执行；拉不到 GitHub 见手册 2.1.1）
git pull && podman build -t localhost/qinggangshu-backend:latest . \
  && systemctl --user restart qinggangshu-backend
```

- 前提：PC2 已装 podman 和 sqlite3（`backup.sh`/巡检用），且能访问 github.com（clone）和 PyPI（`podman build` 联网装依赖）；不通时见手册 2.1.1
- 数据在宿主机 `~/qinggangshu-backend/data` 挂载进容器 `/app/data`，重建镜像不丢；`.env` 和 `data/` 不入库，`git pull` 不会覆盖
- 自愈验证：`podman kill qinggangshu-backend` → 约 5 秒后 `curl /health` 恢复
- 同步数据：本机 `scripts/backup.sh` 出一致快照 → `scp` 到 PC2 `data/qinggangshu.db`

### 部署后怎么访问（局域网其他机器）

容器 `-p 8000:8000` 发布到 PC2 所有网卡，局域网内直接访问 `http://<PC2-IP>:8000`（PC2 上 `hostname -I` 查 IP）：

```bash
# 局域网其他机器（开发机 / PC3 / 同 WiFi 设备）上验证
curl http://<PC2-IP>:8000/health                  # {"ok":true,...}
curl http://<PC2-IP>:8000/api/sku/HZXT-INC-001    # price_cents=6800
# 浏览器打开中文 Swagger（用 PC2 的 IP，不要用 127.0.0.1）
http://<PC2-IP>:8000/docs
```

- 访问方与 PC2 同网段、WiFi 无 AP 隔离；**PC2 防火墙放行 8000**：`sudo ufw status`（active 时）→ `sudo ufw allow 8000/tcp`
- LinkSoul 工具 `get_sku_price` / `create_ticket` 的 base URL 填 `http://<PC2-IP>:8000`（字段按 [api-contract.md](api-contract.md)）
- ⚠️ 中台无登录鉴权，管理接口 `PATCH /api/admin/...` 也直接开放，只用于可信局域网，不要暴露公网

---

## 目录

```
app/
  main.py          FastAPI 入口、/health、RSS 中间件、中文 /docs（openapi_tags + Swagger 文案中文化）
  db.py            SQLite 引擎 + 连接级 PRAGMA、init_db()、幂等轻量迁移
  core/config.py   配置（.env）
  models/          SQLModel 表定义：POI / SKU / Ticket / Stat
  api/             路由：sku.py（查询 + admin PATCH）、tickets.py（受理/查询 + admin 处置）、stats.py
  services/webhook.py  飞书 Webhook 发送（指数退避重试，默认不接）与工单投递
scripts/           seed_sku.py、smoke_ticket_flow.py、stress_test.py、backup.sh、check_pc2.sh、systemd/
api-contract.md    给 ma / LinkSoul 的接口契约（v0.4）
docs/
  部署联调测试手册.md  本地联调 → PC2 部署 → 测试分层 → 现场注意
  Swagger操作手册.md   /docs 怎么用：各接口怎么填、常见 422/404 排查、清理测试数据
  现场确认清单.md      现场与景区/团队对齐「问题受理与安全运行」4 项确认 + 演示 8 步 + 记录表
  SKU清单.md            全部 23 个 SKU 一览与查询/热更新方式
  景区资料.md           景区资料结构化整理（景点/商户/路线/营业信息/华藏香堂香品）
  青杠树景区FAQ.xlsx    面向游客的 FAQ 问答表（89 条）
  知识库_SKU商品FAQ.xlsx  给 LinkSoul 知识库上传的 SKU 对照 FAQ（Question/Answer，sku_id ↔ 商品名，价格走 get_sku_price）
Dockerfile / .dockerignore / .env.example / pyproject.toml / uv.lock
data/              SQLite 数据库文件（不入库）
backups/           备份输出（不入库）
```

---

## 数据现状（2026-12-17）

- **SKU 共 23 个**（见 [docs/SKU清单.md](docs/SKU清单.md)）：`HZXT-INC-001` 联调价签（68 元、可售）+ 华藏香堂 22 个香品商品（`HZXT-INC-002` ~ `023`，特级品 7 + 一级品 15）。香品占位不可售（`price_cents=0`、`out_of_stock`、`available=0`）——商户不对外提供价格，价格口径为到店咨询；`HZXT-INC-016` 度母香 9 款单盒装已售罄；`014/015` 香魂四韵/朴真茗香礼盒装、`022/023` 单盒装为四个独立 SKU；**华藏香堂需提前预约 13186032620**。
- **景区营业信息**（已写入 FAQ/景区资料）：全天 24h 开放（含夜间）、开放式景区免门票、游客中心 9:00–17:00、停车场 24h（15 分钟内免费，15 分钟–24h 10 元）、服务热线 15982805451 可对游客公布。
- **晚风里**：营地音乐餐厅/露天酒馆，烤肉套餐 168 双人 / 288 3-4 人 / 438 6 人，火锅 128 双人餐 / 228 5 人餐，晚间驻唱，无需预约，10:00–24:00。
- FAQ 更新后需崔榆苓同步进 Agent 知识库。

---

## 测试与验收

| 时机 | 测什么 | 命令 / 方式 | 通过标准 |
|---|---|---|---|
| 每次改代码 | 回归 | `smoke_ticket_flow.py` + curl `GET /api/sku/HZXT-INC-001` + PATCH 热更新 | 20 项全 PASS、无 500 |
| 联调期 | 与 ma 链路 | LinkSoul 调 `get_sku_price` / `create_ticket`，在 `GET /api/tickets?status=open` 看到工单 | 日志 200/201，列表可见 |
| 压测 | 并发稳定 | `stress_test.py --workers 50` | 无 5xx / `database is locked` |
| 上 PC2 | 部署正确 | `/health`、容器内冒烟、`podman kill` 自愈、`check_pc2.sh`、`backup.sh` | 全过 |
| 现场每日 | 值守 | `check_pc2.sh` + 看板/日志 | 容器 running |
| 演示前 | 清理测试数据 | 见 `docs/Swagger操作手册.md` §9 | 无 `sess-test`/`sess-demo`/`smoke-*` 残留 |

---

## 待办 / 下一步

- [ ] **与 ma 联调**：LinkSoul 配置 `get_sku_price`、`create_ticket` 工具；Agent 回答口径按契约第 10 节
- [ ] **路线查询与导引**：等 li 的 `poi_topology.json` 坐标，再建 POI 接口/数据
- [ ] **现场对齐**（01-11 起）：问题受理与安全运行的模拟演示形式、安全事件操作人/上报人、工单由谁处置、兜底话术（清单见 `docs/现场确认清单.md`）
- [ ] **P1**：统计看板 + CSV 导出、热更新 Web 表单（若现场要极简工单处置表单页，归这里）、200 题红线脚本、断网离线兜底
- [ ] **P2 可砍**：50 轮压测简化、H5 静态降级、HDS/PMU 只日志告警、镜像封板
- [ ] 华藏香堂商品条码/实物编号（商户待提供）
