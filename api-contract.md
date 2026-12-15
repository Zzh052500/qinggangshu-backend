# 青杠树服务中台 — API 契约（给 ma / LinkSoul 联调）

- 版本：v0.3（2026-12-15，P0 全部接口已实现；新增 `PATCH /api/admin/sku/{sku_id}` 契约）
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
| `event_type` | string | 是 | 事件类型：`turn`（一轮对话结束）/ `interrupt`（被打断/接管）/ `tool_call`（调了工具或技能）/ `lead`（导览带路）/ `ticket`（产生工单）/ `error`（异常/兜底）/ `other` |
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

服务端生成的字段（请求里**不要**传）：`ticket_id`、`ticket_no`、`status`、`webhook_status`、`created_at`、`updated_at`、`closed_at`。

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
