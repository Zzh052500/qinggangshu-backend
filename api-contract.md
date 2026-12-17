# 青杠树服务中台 — API 契约（给 ma / LinkSoul 联调）

- 版本：v0.4（2026-12-16，问题受理与安全运行闭环：`create_ticket` 工具定义、工单列表/处置/重发、`safety` 事件）
- 对应代码：`app/api/sku.py`、`app/api/tickets.py`、`app/api/stats.py`
- 用途：ma 在 LinkSoul 配置自定义工具 `get_sku_price`，查询景区商户商品的价格与促销信息

## 1. 服务地址

| 项 | 值 |
|---|---|
| 本地联调 Base URL | `http://<本机局域网IP>:8000`（同公司 WiFi，不需要 cpolar） |
| Swagger 文档 | `http://<IP>:8000/docs` |
| 健康检查 | `GET /health` → `{"ok": true, "app": "Qinggangshu Backend", "rss_mb": 77.7}` |
| 鉴权 | 无 |

启动方式（在 `qinggangshu-backend` 目录下）：

```bash
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

注意：必须 `--host 0.0.0.0`（不能是 127.0.0.1），防火墙放行 8000，公司 WiFi 无 AP 隔离。

## 2. LinkSoul 工具定义：`get_sku_price`

| 项 | 值 |
|---|---|
| 工具名 | `get_sku_price` |
| 描述（给 Agent 的说明） | 按 SKU 编号查询景区商户商品的价格、促销、库存状态。回答价格类问题前必须调用；查不到时不要编造价格。 |
| 方法 | `GET` |
| URL | `http://<IP>:8000/api/sku/{sku_id}` |
| 参数 | `sku_id`（path，字符串，必填），例如 `HZXT-INC-001` |
| 鉴权 | 无 |
| 建议超时 | 3 秒 |

## 3. 响应

### 200 OK（JSON，SKU 完整对象）

| 字段 | 类型 | 说明 |
|---|---|---|
| `sku_id` | string | 商品唯一编号（主键） |
| `merchant_id` | string | 商户编号，如 `huazangxiangtang` |
| `poi_id` | string \| null | 所属点位编号，如 `P_HUAZANG` |
| `name` | string | 商品名称 |
| `category` | string | 分类，如 `香品` |
| `spec` | string | 规格，可为空 |
| `unit` | string | 单位，如 `盒` |
| `price_cents` | int | 原价，**整数分**（6800 = 68.00 元），不要用浮点换算后回写 |
| `promo_price_cents` | int \| null | 促销价（整数分）；无促销为 `null` |
| `promo` | string | 促销说明，如 `景区纪念价` |
| `channel_url` | string | 线上渠道链接，可为空 |
| `stock_status` | string | 库存状态，如 `in_stock` |
| `available` | int | 是否可售：1 可售 / 0 不可售 |
| `version` | int | 数据版本号（热更新自增） |
| `is_deleted` | int | 软删除标记；接口只返回未删除的商品（恒为 0） |
| `updated_at` | string | 更新时间，ISO8601 UTC |

示例（库内 seed 数据 `HZXT-INC-001`）：

```json
{
  "sku_id": "HZXT-INC-001",
  "merchant_id": "huazangxiangtang",
  "poi_id": "P_HUAZANG",
  "name": "华藏天然藏香·柏木线香",
  "category": "香品",
  "spec": "",
  "unit": "盒",
  "price_cents": 6800,
  "promo_price_cents": 5980,
  "promo": "景区纪念价",
  "channel_url": "",
  "stock_status": "in_stock",
  "available": 1,
  "version": 1,
  "is_deleted": 0,
  "updated_at": "2026-12-10T00:00:00+00:00"
}
```

### 404 Not Found（SKU 不存在或已软删）

```json
{"detail": "SKU HZXT-INC-999 not found"}
```

### 超时 / 连接失败 / 5xx

按「暂时查不到价格」处理，不要编造。

## 4. Agent 回答口径建议（防幻觉）

- 价格一律以接口返回值换算：`price_cents / 100` 元，保留两位小数（例如 `6800 → 68.00 元`）。
- 若 `available == 1` 且 `promo_price_cents` 非空：先报促销价，再说明原价与 `promo` 文案；
  否则只报原价。
- `available == 0` 或 `stock_status != "in_stock"`：说明该商品当前暂不可售。
- **404 → 确定性拒答**：说明没有查到该商品的价格，建议到店咨询；不得猜测或沿用别的商品价格。
- 超时/接口异常 → 确定性兜底话术，不得编造。

## 5. 联调步骤（12.20 前）

1. 本地启动：`uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`
2. 本机验证：
   ```bash
   curl http://127.0.0.1:8000/health
   curl http://127.0.0.1:8000/api/sku/HZXT-INC-001
   curl -i http://127.0.0.1:8000/api/sku/HZXT-INC-999   # 应返回 404
   ```
3. 查本机局域网 IP：`hostname -I`，确认 ma 浏览器能打开 `http://<IP>:8000/docs`
4. ma 在 LinkSoul 自定义工具里配置 `get_sku_price`（按第 2 节）
5. ma 用 `sku_id=HZXT-INC-001` 调试调通；服务端 uvicorn 日志出现 `200 OK`
6. **验收标志：ma 回复「接口契约确认」**

## 6. POST /api/stats — 运营流水上报（P0）

> 状态：已按本契约实现（v0.3，2026-12-15）；字段如有调整请告诉后端同步改。

给 ma 的 Agent（及伴侣 H5）上报每轮交互/事件流水用。无鉴权，`Content-Type: application/json`。

### 请求体

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `session_id` | string | 是 | 会话 ID（同一次对话内保持一致），≤64 字符 |
| `event_type` | string | 是 | 事件类型：`turn`（一轮对话结束）/ `interrupt`（被打断/接管）/ `tool_call`（调了工具或技能）/ `lead`（导览带路）/ `ticket`（产生工单）/ `safety`（安全事件：人工接管/急停/故障提示，见第 13 节）/ `error`（异常/兜底）/ `other` |
| `modality` | string | 否 | 交互方式：`voice`（语音）/ `screen`（平板/屏）/ `manual`（人工） |
| `topic` | string | 否 | 话题，自由文本，≤128 字符 |
| `intent` | string | 否 | 意图，如 `price_query` / `directions` / `intro` / `ticket` / `chitchat` / `other` |
| `poi_id` | string | 否 | 关联点位，如 `P_HUAZANG` |
| `sku_id` | string | 否 | 关联商品，如 `HZXT-INC-001` |
| `ticket_id` | string | 否 | 关联工单（event_type=ticket 时） |
| `lead_result` | string | 否 | 导览结果：`success` / `failed` / `aborted`，非导览可空 |
| `takeover` | int | 否 | 是否人工/遥控接管：0/1，默认 0 |
| `is_offline` | int | 否 | 是否离线兜底回复：0/1，默认 0 |
| `confidence` | float | 否 | 回答置信度 0~1（有则填） |
| `latency_ms` | int | 否 | 本轮响应耗时（毫秒），≥0 |
| `user_text_masked` | string | 否 | **脱敏后**的用户原话，≤500 字符（不要传手机号/姓名等隐私） |
| `response_summary` | string | 否 | 回复摘要，≤500 字符 |

### 响应

- `201 Created`：`{"id": 1}`（`id` 为 Stats 自增主键）
- `422`：字段校验失败（FastAPI 标准格式）

### 调用时机建议（对应 Python Agent SDK 回调）

| 时机 | 建议上报 |
|---|---|
| `on_llm_done()`（一轮结束） | `event_type="turn"`，带 `intent`、`latency_ms`、`confidence`、`user_text_masked`、`response_summary`、`is_offline` |
| `on_interrupt()`（被打断） | `event_type="interrupt"`，`takeover=1` |
| 调 `get_sku_price` / 下发技能（`on_skill`） | `event_type="tool_call"`，带 `sku_id` |
| 导览带路结束 | `event_type="lead"`，`lead_result`、`poi_id` |
| 产生工单 | `event_type="ticket"`，带 `ticket_id` |
| 安全事件（人工接管 / 急停 / 故障提示） | `event_type="safety"`，`intent` 取 `takeover` / `estop` / `fault_alert`，`takeover=1` 表示人工接管（见第 13 节） |
| 异常/兜底回复 | `event_type="error"`，`response_summary` 写兜底原因 |

## 7. POST /api/tickets — 工单上报（P0）

> 状态：已按本契约实现（v0.3，2026-12-15）；字段如有调整请告诉后端同步改。

来源：ma 的 Agent（设备异常/语音报修/商品问题）、伴侣 H5 报修入口、人工值守补录。
无鉴权，`Content-Type: application/json`。

### 请求体

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `session_id` | string | 否 | 关联会话 ID |
| `category` | string | 是 | `product`（商品/价格/缺货）/ `device`（机器人/屏幕/网络设备）/ `service`（服务/流程） |
| `sub_category` | string | 否 | 细分类，自由文本，如 `price_error` / `out_of_stock` / `robot_offline` / `touch_screen` / `route_error` |
| `source` | string | 否 | 来源：`agent`（默认）/ `h5` / `tablet` / `operator` |
| `severity` | string | 否 | `low` / `medium`（默认）/ `high` / `critical` |
| `summary` | string | 是 | 一句话摘要，≤200 字符 |
| `detail` | string | 否 | 详情，≤2000 字符 |
| `poi_id` | string | 否 | 关联点位 |
| `sku_id` | string | 否 | 关联商品 |
| `assignee` | string | 否 | 处理人，默认 `""`（未指派） |

服务端生成的字段（请求里**不要**传）：`ticket_id`、`ticket_no`、`status`、`resolution`、`webhook_status`、`created_at`、`updated_at`、`closed_at`。

### 响应 `201 Created`

```json
{
  "ticket_id": "t_9f2c1a7b4e5d",
  "ticket_no": "QGS-20261215-0001",
  "session_id": "sess-abc123",
  "category": "device",
  "sub_category": "robot_offline",
  "source": "agent",
  "severity": "high",
  "status": "open",
  "summary": "机器人屏幕无响应",
  "detail": "游客反馈触摸屏点击无反应，已重启一次",
  "poi_id": "P_HUAZANG",
  "sku_id": null,
  "assignee": "",
  "resolution": "",
  "webhook_status": "pending",
  "created_at": "2026-12-15T07:00:00+00:00",
  "updated_at": "2026-12-15T07:00:00+00:00",
  "closed_at": null
}
```

字段说明：

| 字段 | 说明 |
|---|---|
| `ticket_id` | 服务端生成的主键（`t_` + 12 位十六进制） |
| `ticket_no` | 服务端生成的工单号：`QGS-YYYYMMDD-NNNN`（当日序号） |
| `status` | 新建恒为 `open`；后续 `in_progress` / `closed` |
| `webhook_status` | `pending`（响应返回时）→ 后台发飞书成功后 `sent` / 失败 `failed` / 未配置 webhook 为 `skipped` |

### 飞书 Webhook 约定（重要）

> 当前阶段（模拟演示）**默认不接飞书**：`.env` 的 `FEISHU_WEBHOOK` 留空即可，工单 `webhook_status=skipped`，通知以 `GET /api/tickets` 列表 / Swagger 展示为准；代码与重发接口均保留，现场需要时填地址即启用。以下约定在启用飞书时适用。

- **先 commit 写库，再发 Webhook**：接口不等待 Webhook 结果，立即返回 201；
- 发送失败只记日志并更新 `webhook_status=failed`，**不阻塞、不回滚工单**；
- 重试：429 / 5xx / 网络错误按指数退避重试（1s、2s、4s、8s、16s + 抖动，最多 5 次），尊重飞书单机器人 5 次/秒、100 次/分钟限频；
- Webhook 地址在服务端 `.env` 的 `FEISHU_WEBHOOK` 配置，调用方不用传。

### 调用时机建议

| 场景 | 建议参数 |
|---|---|
| `on_robot_offline()` / 设备异常 | `category="device"`，`sub_category="robot_offline"`，`severity="high"`，`source="agent"` |
| 游客反馈价格不符 / 缺货 | `category="product"`，`sub_category="price_error"` / `"out_of_stock"`，带 `sku_id`、`poi_id` |
| 伴侣平板/H5 报修入口 | `category="device"` 或 `"service"`，`source="h5"` |
| 技能下发失败 / 导览失败 | `category="service"`，`sub_category="route_error"`，带 `poi_id` |

### 说明：与知识库的关系

知识库检索走智元独立 REST API（`POST /api/V1/open-portal/app/retriever/search/agent_kb`，按 `agent_code`、`query`），**不经过本中台**，也不写入本中台 SQLite。本中台的四张表只负责 POI 坐标镜像、SKU 价签、工单（Tickets）、运营流水（Stats）。

## 8. PATCH /api/admin/sku/{sku_id} — SKU 热更新（P0，运营后台用）

> 状态：已按本契约实现（v0.3，2026-12-15）。

局部更新某个 SKU 的价格、促销、库存、上下架等，**只传要改的字段**，没出现的字段保持原值。无鉴权（内网使用），`Content-Type: application/json`。

- URL：`PATCH http://<IP>:8000/api/admin/sku/{sku_id}`
- `sku_id`（path，必填）：要更新的商品编号；不存在返回 404（不做 upsert）

### 请求体（全部字段可选，至少传一个）

| 字段 | 类型 | 说明 |
|---|---|---|
| `merchant_id` | string | 商户编号，≤64，不能为 null |
| `poi_id` | string \| null | 所属点位；**显式传 `null` 表示清空** |
| `name` | string | 商品名称，≤128，不能为 null |
| `category` | string | 分类，≤32，不能为 null |
| `spec` | string | 规格，≤128，不能为 null |
| `unit` | string | 单位，≤16，不能为 null |
| `price_cents` | int | 原价（整数分），≥0，不能为 null |
| `promo_price_cents` | int \| null | 促销价（整数分），≥0；**显式传 `null` 表示取消促销** |
| `promo` | string | 促销说明，≤128，不能为 null |
| `channel_url` | string | 线上渠道链接，≤512，不能为 null |
| `stock_status` | string | 库存状态（如 `in_stock` / `out_of_stock`），≤32，不能为 null |
| `available` | int | 是否可售：`0` / `1`，不能为 null |
| `is_deleted` | int | 软删除：`0` / `1`；传 `1` 后 `GET /api/sku/{sku_id}` 将返回 404 |

### 行为

- 每次成功更新：`version += 1`，`updated_at` 置为当前 UTC 时间，并返回更新后的 SKU 完整对象。
- 空请求体 `{}` → `422 {"detail": "没有需要更新的字段"}`。
- 非可空字段显式传 `null` → `422 {"detail": "字段 <name> 不能为 null"}`。
- `sku_id` 不存在 → `404 {"detail": "SKU HZXT-INC-999 not found"}`。

### 响应 `200 OK`

返回更新后的 SKU 完整对象（字段同第 3 节）。

```bash
# 改促销价
curl -X PATCH http://127.0.0.1:8000/api/admin/sku/HZXT-INC-001 \
  -H 'Content-Type: application/json' \
  -d '{"promo_price_cents": 5880, "promo": "景区限时价"}'

# 取消促销（清空促销价，promo 文案也一并改掉）
curl -X PATCH http://127.0.0.1:8000/api/admin/sku/HZXT-INC-001 \
  -H 'Content-Type: application/json' \
  -d '{"promo_price_cents": null, "promo": ""}'

# 下架 / 软删除
curl -X PATCH http://127.0.0.1:8000/api/admin/sku/HZXT-INC-001 \
  -H 'Content-Type: application/json' -d '{"available": 0}'
curl -X PATCH http://127.0.0.1:8000/api/admin/sku/HZXT-INC-001 \
  -H 'Content-Type: application/json' -d '{"is_deleted": 1}'
```

### 错误

| 状态码 | 场景 |
|---|---|
| `404` | SKU 不存在 |
| `422` | 请求体为空、字段类型/范围不合法、非可空字段传 null |

## 9. 辅助接口

### GET /api/tickets/{ticket_id}

按 `ticket_id` 查询工单（字段同第 7 节 Ticket 完整对象），用于 H5 / 看板轮询 `webhook_status` 或查看工单详情。

- 不存在：`404 {"detail": "Ticket t_xxx not found"}`

---

## 10. LinkSoul 工具定义：`create_ticket`（问题受理）

对应基础任务「问题受理与安全运行」：把游客反馈的商品 / 设备 / 服务问题登记成工单并转交工作人员。

| 项 | 值 |
|---|---|
| 工具名 | `create_ticket` |
| 描述（给 Agent 的说明） | 当游客反馈商品、设备或服务问题时，登记服务工单并转交景区工作人员。问题必须归入 product（商品）/ device（设备）/ service（服务）三类之一；summary 只写游客描述的事实，不要编造；成功后会返回工单号 ticket_no，请念给游客。 |
| 方法 | `POST` |
| URL | `http://<IP>:8000/api/tickets` |
| 鉴权 | 无（内网） |
| 建议超时 | 3 秒 |
| 请求体字段 | `category`（必填）、`summary`（必填）、`session_id`、`sub_category`、`severity`、`detail`、`poi_id`、`sku_id`（字段约束见第 7 节） |

### 分类口径（Agent 归类表）

| 游客原话举例 | `category` | `sub_category` | `severity` | 附带字段 |
|---|---|---|---|---|
| 价签和商品对不上 / 价格不对 | `product` | `price_error` | `medium` | `sku_id` |
| 想买的商品没货 / 买不到 | `product` | `out_of_stock` | `low` | `sku_id` |
| 商品有质量问题 | `product` | `quality` | `medium` | `sku_id` |
| 机器人没反应 / 死机 / 不动了 | `device` | `robot_offline` | `high` | `poi_id` |
| 屏幕点不动 / 听不到声音 | `device` | `touch_screen` / `audio` | `high` | `poi_id` |
| 带路走错 / 中途停下 | `service` | `route_error` | `medium` | `poi_id` |
| 找不到工作人员 / 投诉服务 | `service` | `staff` | `medium` | — |
| 其它 | 就近归类 | `other` | `medium` | — |

### Agent 回答口径（防幻觉 + 人工协同）

1. **先确认再登记**：调用前用一句话复述问题（"我帮您登记一下：触摸屏点了没反应，在游客中心，对吗？"），游客确认后再调 `create_ticket`。
2. **成功**：念出返回的 `ticket_no`（如 `QGS-20261216-0001`），说明"工作人员会尽快处理，可以到游客中心咨询进度"；并上报 `POST /api/stats` `event_type="ticket"`、带 `ticket_id`。
3. **超时 / 5xx / 网络失败**：确定性兜底——"工单没有登记成功，请到游客中心找工作人员，或拨打服务热线咨询"；**不得编造工单号**，不得说"已登记"。
4. **游客要求人工 / 情绪激动**：不建工单或同时建 `service/staff` 工单，按第 13 节上报人工接管事件，并指引游客中心位置。
5. 同一问题同一会话不重复建单；先按 `session_id` 查 `GET /api/tickets?session_id=...` 有 open 工单就复用。

> 调通标志：ma 在 LinkSoul 用"屏幕点不动了"调试，uvicorn 日志出现 `POST /api/tickets 201`，`GET /api/tickets?status=open` 能看到该工单。

## 11. GET /api/tickets — 工单列表（看板 / 工作人员 / 进度查询）

按创建时间倒序返回工单，支持组合筛选与分页。

| 查询参数 | 类型 | 说明 |
|---|---|---|
| `status` | string | `open` / `in_progress` / `closed` |
| `category` | string | `product` / `device` / `service` |
| `severity` | string | `low` / `medium` / `high` / `critical` |
| `source` | string | `agent` / `h5` / `tablet` / `operator` |
| `webhook_status` | string | `pending` / `sent` / `failed` / `skipped`（值守查 `failed`） |
| `ticket_no` | string | 工单号精确匹配（游客/工作人员凭单号查进度） |
| `session_id` | string | 按会话筛选 |
| `limit` | int | 默认 50，范围 1~200 |
| `offset` | int | 默认 0 |

响应 `200 OK`：

```json
{"total": 12, "items": [ /* Ticket 完整对象，字段同第 7 节 */ ]}
```

示例：`GET /api/tickets?status=open&limit=20`、`GET /api/tickets?ticket_no=QGS-20261216-0001`、`GET /api/tickets?webhook_status=failed`。

## 12. PATCH /api/admin/tickets/{ticket_id} — 工作人员处置（转交 / 处理 / 关闭）

局部更新，只传要改的字段。无鉴权（内网使用），`Content-Type: application/json`。

| 字段 | 类型 | 说明 |
|---|---|---|
| `status` | string | `open`（待处理）/ `in_progress`（处理中）/ `closed`（已解决） |
| `assignee` | string | 处理人，≤64，传 `""` 表示改回未指派 |
| `resolution` | string | 处理结果说明，≤1000，如"已更换价签并复核" |

### 行为

- `status` 改为 `closed`：`closed_at` 自动记为当前 UTC 时间；从 `closed` 改回 `open`/`in_progress` 会清空 `closed_at`（重开）。
- 每次成功更新：`updated_at` 刷新，返回更新后的 Ticket 完整对象。
- 空请求体 `{}` → `422 {"detail": "没有需要更新的字段"}`；任意字段显式传 `null` → `422 {"detail": "字段 <name> 不能为 null"}`；工单不存在 → `404`。

```bash
# 转交并开始处理
curl -X PATCH http://127.0.0.1:8000/api/admin/tickets/t_9f2c1a7b4e5d \
  -H 'Content-Type: application/json' -d '{"assignee": "li", "status": "in_progress"}'

# 处理完成：关闭并写服务结果
curl -X PATCH http://127.0.0.1:8000/api/admin/tickets/t_9f2c1a7b4e5d \
  -H 'Content-Type: application/json' \
  -d '{"status": "closed", "resolution": "已重启触摸屏服务并复测正常"}'
```

### 重发飞书通知：POST /api/admin/tickets/{ticket_id}/webhook

用于 `webhook_status=failed`（重试耗尽）或 `skipped`（当时未配置）的工单补发。

- 未配置 `FEISHU_WEBHOOK` → `400 {"detail": "FEISHU_WEBHOOK 未配置，无法发送"}`
- 工单不存在 → `404`；`webhook_status` 已是 `sent` → `409 {"detail": "该工单 Webhook 已发送成功，无需重发"}`
- 成功受理 → `202`，返回工单（此时 `webhook_status="pending"`），后台发送；轮询 `GET /api/tickets/{ticket_id}` 看最终 `sent` / `failed`。

## 13. 安全运行事件：人工接管 / 故障提示 / 安全停止

机器人侧的急停、避障停止、rc 手柄/语音接管动作本身由 AimDK / 遥控端执行，**中台只负责记录事件与结果**，不控制机器人。事件统一走 `POST /api/stats`，`event_type="safety"`：

| `intent` | 含义 | 其他建议字段 |
|---|---|---|
| `takeover` | 人工接管（游客要求人工 / 工作人员用 rc 手柄接管） | `takeover=1`，`modality`、`poi_id` |
| `estop` | 急停 / 安全停止（按下急停、遇障停止） | `takeover=0`，`poi_id`，`response_summary` 写触发原因 |
| `fault_alert` | 故障提示（机器人播报自身/设备异常提示） | `takeover=0`，`response_summary` 写故障现象 |
| `obstacle_stop` | 导览途中遇障停止 | 可同时报 `event_type="lead"`、`lead_result="aborted"` |

```bash
curl -X POST http://127.0.0.1:8000/api/stats \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"sess-abc123","event_type":"safety","modality":"voice","intent":"takeover","takeover":1,"poi_id":"P_HUAZANG","response_summary":"游客要求人工协助"}'
```

约定：

- 安全事件是**流水日志**（进 Stats）；如果事件需要工作人员后续跟进（设备损坏、屏幕黑屏等），另建工单 `category="device"`、`severity="high"`/`"critical"`。
- 语音打断（游客插话）仍按第 6 节报 `event_type="interrupt"`、`takeover=1`；用 rc 手柄/工作人员接管时建议再补一条 `safety/takeover`。
- 需要保存"服务结果"的，一律落到对应工单的处置记录：`assignee` + `status="closed"` + `resolution` + `closed_at`。

## 14. 问题受理与安全运行 — 验收演练脚本

一键冒烟（先起服务）：`uv run python scripts/smoke_ticket_flow.py --base-url http://127.0.0.1:8000`

| 步骤 | 操作 | 验收点 |
|---|---|---|
| 1 受理 | 游客语音说"这屏幕点了没反应" → Agent 确认后调 `create_ticket` | `POST /api/tickets 201`，返回 `ticket_no`；`GET /api/tickets?status=open` 可见 |
| 2 转交 | 值守/工作人员在列表 `GET /api/tickets?status=open` 看到工单并 `PATCH` 指派 `assignee`、`status=in_progress` | 列表可见工单号/类别/摘要；PATCH 200 |
| 3 结果 | 处理完 `PATCH status=closed` + `resolution` | `closed_at` 非空；`GET /api/tickets?status=closed` 可见处理结果 |
| 4 故障提示 | 模拟设备异常：Agent 调 `create_ticket`（`device/robot_offline/high`）+ 明确告游客"暂时无法服务，请到游客中心" | 不编造能力；工单入库 |
| 5 安全停止 | 导览中按下急停/遇障停止 → 上报 `safety/estop`（及 `lead aborted`） | Stats 可查到安全事件；机器人物理停止 |
| 6 人工接管 | 工作人员 rc 手柄接管 / 游客要求人工 → 上报 `safety/takeover`、`takeover=1` | Stats `takeover` 计数 +1 |
| 7 断网兜底 | 断开外网仍能受理（本地 SQLite），`is_offline=1` 入流水；恢复后 `webhook_status=failed` 可重发 | `POST /api/admin/tickets/{id}/webhook` 202，轮询后 `sent` |
| 8 日志 | uvicorn 日志含 `工单创建` / `工单更新` / `webhook 已发送/失败` 行 | 可追溯 |
