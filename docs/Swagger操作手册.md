# Swagger（/docs）操作手册

`http://127.0.0.1:8000/docs` 是可点击执行的接口说明书（Swagger UI）：页面上每个接口都能直接调，**操作真实写入 SQLite**（`data/qinggangshu.db`）。
接口字段完整定义见 [api-contract.md](../api-contract.md)。

> **访问地址（2026-12-31 PC2 已部署，systemd 常驻）**
> - **PC2 上（现场用这个）**：`http://192.168.10.103:8000/docs` —— PC2 在机器人局域网里的 IP，浏览器操作必须用 PC2 的 IP，不要用 127.0.0.1。
> - 本机开发：`http://127.0.0.1:8000/docs`
> - 机器人**上电后服务自动启动**（systemd --user + `Linger=yes`），不用登录 PC2 手动起，等约 1 分钟再访问；**必须和 PC2 在同一网段**才能打开。
> - 若 `192.168.10.103` 打不开：ssh 进 PC2 跑 `hostname -I` 看当前 IP（可能是 DHCP 变了），`systemctl --user status qinggangshu-backend` 看服务是否 active。
> - 根路径 `/` 没有页面，返回 `{"detail":"Not Found"}`（404）**是正常的**；`/health` 返回 `{"ok":true,"app":"Qinggangshu Backend","rss_mb":...}` 也是正常的（JSON 就是它的返回值）；可点击操作的界面在 `/docs`。

---

## 0. 页面结构怎么读

- **分组**：
  - 系统：健康检查 `GET /health`
  - 商品价签（查询）：`GET /api/sku/{sku_id}`
  - 商品价签（后台）：`PATCH /api/admin/sku/{sku_id}`
  - 工单（受理/查询）：`POST /api/tickets`、`GET /api/tickets`、`GET /api/tickets/{ticket_id}`
  - 工单管理（后台）：`PATCH /api/admin/tickets/{ticket_id}`、`POST /api/admin/tickets/{ticket_id}/webhook`
  - 运营流水：`POST /api/stats`
- **颜色**：GET 蓝、POST 绿、PATCH 橙。
- **单个接口操作流程**：点开一行 → 点右上角「**试一试**」→ 填参数/请求体 → 点「**执行**」→ 看下方 **Server response**（状态码 + 响应 JSON）。
  - 200 / 201 / 202：成功
  - 404：对象不存在（如 `sku_id`/`ticket_id` 不存在）
  - 409：冲突（如对已 `sent` 的工单重发 webhook）
  - 422：请求体字段不符合要求，响应 `detail` 数组里的 `loc` 指出字段、`msg` 指出错误
- 「取消」退出编辑；「清空」清空请求体文本框。
- **不需要登录**（内网接口无鉴权）。

> ⚠️ 点「试一试」后请求体会有默认示例（很多 `"string"`）。**请整段替换成下面给的 JSON**，别在原模板上只改一部分，否则选填字段里的 `"string"` 可能触发 422 或写入垃圾数据。

---

## 1. 查 SKU 价签（`GET /api/sku/{sku_id}`）

- 「商品价签（查询）」分组 → 点开 → 试一试 → `sku_id` 填 `HZXT-INC-001` → 执行。
- 返回该 SKU 完整对象（`price_cents` 单位是**分**，6800 = 68.00 元）。
- 填不存在的 ID → 404。

当前库里的 `sku_id`（`HZXT-INC-` 开头）：
- `HZXT-INC-001` 华藏天然藏香·柏木线香（68 元、可售，联调价签）
- `HZXT-INC-002` ~ `008` 特级品 7 款；`HZXT-INC-009` ~ `021` 一级品；`HZXT-INC-022` 香魂四韵单盒装、`023` 朴真茗香单盒装
- 除 001 外均为占位不可售（`price_cents=0`、`available=0`、`stock_status=out_of_stock`）

查全部 SKU：

```bash
sqlite3 -header -column ~/qinggangshu-backend/data/qinggangshu.db \
  "select sku_id, name, price_cents, available from sku order by sku_id;"
```

## 2. SKU 热更新（`PATCH /api/admin/sku/{sku_id}`）

- 「商品价签（后台）」分组 → 点开 → 试一试。
- `sku_id` 填要改的（如 `HZXT-INC-014`），请求体**只留要改的字段**：

```json
{"price_cents": 12800, "available": 1, "stock_status": "in_stock"}
```

- 执行后返回更新后的 SKU，`version` 加 1、`updated_at` 刷新，立即生效无需重启。
- 清空可选字段（`promo_price_cents` / `poi_id`）显式传 `null`；其他字段不能传 `null`（422）。

## 3. 建工单（`POST /api/tickets`）

- 「工单（受理/查询）」分组 → 点开 → 试一试 → 整段替换请求体。最小可用（必填只有 `category` 和 `summary`）：

```json
{"category": "device", "summary": "触摸屏点了没反应"}
```

- 推荐的完整示例：

```json
{
  "session_id": "sess-test",
  "category": "device",
  "sub_category": "touch_screen",
  "source": "agent",
  "severity": "medium",
  "summary": "触摸屏点了没反应",
  "detail": "游客中心，屏幕点了没反应",
  "assignee": ""
}
```

- 执行返回 `201`，响应里有：
  - `ticket_id`：`t_` 开头（接口用：查详情 / PATCH / 重发 webhook）
  - `ticket_no`：`QGS-YYYYMMDD-NNNN`（给游客念、给人看的工单号）
  - `webhook_status`：默认不接飞书时为 `skipped`；若配置了 `FEISHU_WEBHOOK`，建单时为 `pending`，后台发送后变 `sent`/`failed`

**字段取值必须用英文枚举：**

| 字段 | 可选值 |
|---|---|
| `category`（必填） | `product` / `device` / `service` |
| `severity` | `low` / `medium` / `high` / `critical` |
| `source` | `agent` / `h5` / `tablet` / `operator` |
| `sub_category` | 自由文本（建议按契约：`price_error` / `out_of_stock` / `quality` / `robot_offline` / `touch_screen` / `audio` / `route_error` / `staff` / `other`） |

- `poi_id`、`sku_id` 选填，要么填真实编号（如 `P_HUAZANG`、`HZXT-INC-001`），要么删掉不写，别留 `"string"`。

## 4. 查工单（`GET /api/tickets` 列表、`GET /api/tickets/{ticket_id}` 详情）

- 列表：试一试 → 在 `status` 下拉选 `open`（或在输入框填 `webhook_status=failed`、`ticket_no=QGS-20261217-0001`、`limit=20` 等）→ 执行，返回 `{"total": n, "items": [...]}`。
- 详情：**路径参数 `{ticket_id}` 只能填 `t_` 开头的内部 ID（如 `t_84ade4b9fa91`）**，填 `QGS-...` 会 404。
  - 只有 `ticket_no` 时：用列表接口的 `ticket_no` 参数查，从 `items` 里拿 `ticket_id`。

## 5. 值守接单 / 关单（`PATCH /api/admin/tickets/{ticket_id}`）

「工单管理（后台）」分组 → 点开 → 试一试。

**接单（转交 + 处理中）**：
- `ticket_id` 填 `t_84ade4b9fa91`（你自己的单的 `ticket_id`）
- 请求体：

```json
{"assignee": "景区值守", "status": "in_progress"}
```

**关单（处理完写处理结果）**：
- 同一个接口同一张单，请求体改为：

```json
{"status": "closed", "resolution": "已重启触摸屏并复测正常"}
```

执行 `200`，响应里 `status=closed`、`resolution` 有值、`closed_at` 为 UTC 时间。

补充：
- 只传要改的字段；空请求体 `{}` → 422「没有需要更新的字段」；字段传 `null` → 422。
- 改回未指派：`{"assignee": ""}`（空串，不是 null）。
- 重开已关闭的单：`{"status": "open"}` 或 `{"status": "in_progress"}`，`closed_at` 自动清空。
- 状态：`open` 待处理 / `in_progress` 处理中 / `closed` 已解决。

## 6. 重发飞书通知（`POST /api/admin/tickets/{ticket_id}/webhook`，可选）

> 默认不接飞书（整体模拟演示，`.env` 的 `FEISHU_WEBHOOK` 留空 → 工单 `webhook_status=skipped`），这一节平时用不到；现场若启用飞书后需要补发再看。

- 适合 `webhook_status=failed` 或 `skipped` 的工单补发；点开 → 试一试 → `ticket_id` 填 `t_...` → 执行。
- 返回 `202`（此时 `webhook_status=pending`），后台发送后刷新详情看 `sent` / `failed`。
- 未配置 `FEISHU_WEBHOOK` → 400；已是 `sent` → 409。

## 7. 记录人工接管 / 急停（`POST /api/stats`）

「运营流水」分组 → 点开 → 试一试 → 请求体**整段替换**。

**人工接管**（游客要求人工 / 工作人员 rc 手柄接管）：

```json
{
  "session_id": "sess-demo",
  "event_type": "safety",
  "modality": "voice",
  "intent": "takeover",
  "takeover": 1,
  "response_summary": "游客要求人工协助"
}
```

**急停 / 安全停止**：

```json
{
  "session_id": "sess-demo",
  "event_type": "safety",
  "modality": "voice",
  "intent": "estop",
  "takeover": 0,
  "response_summary": "模拟急停"
}
```

执行返回 `201 {"id": n}`。

| 字段 | 说明 |
|---|---|
| `session_id` | 会话 ID，必填 |
| `event_type` | 安全事件固定 `"safety"`（其他：`turn` / `interrupt` / `tool_call` / `lead` / `ticket` / `error` / `other`） |
| `modality` | `voice` / `screen` / `manual` |
| `intent` | `takeover` 人工接管 / `estop` 急停 / `fault_alert` 故障提示 / `obstacle_stop` 遇障停止 |
| `takeover` | 接管填 `1`，其他填 `0`（数字不是字符串） |
| `response_summary` | 一句话说明 |
| `poi_id` | 选填，如 `P_HUAZANG` |

没有安全事件查询接口，直接查库确认：

```bash
sqlite3 -header -column ~/qinggangshu-backend/data/qinggangshu.db \
  "select id, session_id, event_type, intent, takeover, response_summary, created_at from stats where event_type='safety' order by id desc;"
```

---

## 8. 常见报错速查

| 现象 | 原因 | 解决 |
|---|---|---|
| `POST /api/tickets` 422 | `severity` 填了中文 / 缺 `category` 或 `summary` / 枚举值写错 / JSON 引号逗号写错 | 看响应 `detail` 的 `loc` 与 `msg`；对照第 3 节 |
| `POST /api/stats` 422 | 模板里的 `confidence: "string"` 等没替换 | 整段替换请求体 |
| `GET /api/tickets/QGS-...` 404 | `{ticket_id}` 路径要 `t_` 开头的 `ticket_id`，不是 `ticket_no` | 填 `t_...`，或用 `GET /api/tickets?ticket_no=QGS-...` |
| `GET /api/sku/xxx` 404 | `sku_id` 不存在或已软删 | 用第 1 节列的 `HZXT-INC-001` ~ `023` |
| PATCH 422「没有需要更新的字段」 | 请求体是 `{}` | 至少传一个字段 |
| PATCH 422「字段 X 不能为 null」 | 显式传了 `null` | 改回未指派传 `""`；清空 `promo_price_cents`/`poi_id` 才允许 `null` |
| 重发 webhook 400 / 409 | 未配 `FEISHU_WEBHOOK` / 该单已 `sent` | 检查 `.env`；已发送的无需重发 |

## 9. 演示前清理测试数据

Swagger 上手测试的数据会留在库里，正式演示前清理：

```bash
sqlite3 ~/qinggangshu-backend/data/qinggangshu.db \
  "DELETE FROM tickets WHERE session_id LIKE 'sess-test%' OR session_id LIKE 'smoke-%' OR session_id LIKE 'stress-%';
   DELETE FROM stats WHERE session_id LIKE 'sess-demo%' OR session_id LIKE 'smoke-%' OR session_id LIKE 'stress-%';"
```

（SKU 改价测试用 `PATCH` 改回去即可。）

---

## 10. LinkSoul 工具定义（给 ma 配 Agent 用，摘自 api-contract.md）

机器人 Agent（LinkSoul）通过下面两个自定义工具调用中台；在 Swagger 上手自测时用同一套参数。
服务地址统一用 PC2：`http://192.168.10.103:8000`。

### 10.1 `get_sku_price`（查商品价格）

| 项 | 值 |
|---|---|
| 工具名 | `get_sku_price` |
| 描述（给 Agent 的说明） | 按 SKU 编号查询景区商户商品的价格、促销、库存状态。回答价格类问题前必须调用；查不到时不要编造价格。 |
| 方法 | `GET` |
| URL | `http://192.168.10.103:8000/api/sku/{sku_id}` |
| 参数 | `sku_id`（path，字符串，必填），例如 `HZXT-INC-001` |
| 鉴权 | 无 |
| 建议超时 | 3 秒 |

响应字段/示例见本文第 1 节和 `api-contract.md` 第 3 节。

**Agent 回答口径（防幻觉）：**

- 价格一律按 `price_cents / 100` 元换算，保留两位小数（`6800 → 68.00 元`）；
- `available == 1` 且 `promo_price_cents` 非空 → 先报促销价，再说明原价与 `promo` 文案；否则只报原价；
- `available == 0` 或 `stock_status != "in_stock"` → 说明该商品当前暂不可售；
- 404 → 确定性拒答：说明没有查到该商品的价格，建议到店咨询；**不得猜测或沿用别的商品价格**；
- 超时 / 接口异常 → 确定性兜底话术，不得编造。

### 10.2 `create_ticket`（问题受理，建工单）

| 项 | 值 |
|---|---|
| 工具名 | `create_ticket` |
| 描述（给 Agent 的说明） | 当游客反馈商品、设备或服务问题时，登记服务工单并转交景区工作人员。问题必须归入 product（商品）/ device（设备）/ service（服务）三类之一；summary 只写游客描述的事实，不要编造；成功后会返回工单号 ticket_no，请念给游客。 |
| 方法 | `POST` |
| URL | `http://192.168.10.103:8000/api/tickets` |
| 鉴权 | 无（内网） |
| 建议超时 | 3 秒 |
| 请求体字段 | `category`（必填）、`summary`（必填）、`session_id`、`sub_category`、`severity`、`detail`、`poi_id`、`sku_id`（字段约束见本文第 3 节 / `api-contract.md` 第 7 节） |

**分类口径（Agent 归类表）：**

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

**Agent 回答口径（防幻觉 + 人工协同）：**

1. **先确认再登记**：调用前用一句话复述问题（"我帮您登记一下：触摸屏点了没反应，在游客中心，对吗？"），游客确认后再调 `create_ticket`。
2. **成功**：念出返回的 `ticket_no`（如 `QGS-20261216-0001`），说明"工作人员会尽快处理，可以到游客中心咨询进度"；并上报 `POST /api/stats` `event_type="ticket"`、带 `ticket_id`。
3. **超时 / 5xx / 网络失败**：确定性兜底——"工单没有登记成功，请到游客中心找工作人员，或拨打服务热线 15982805451"；**不得编造工单号**，不得说"已登记"。
4. **游客要求人工 / 情绪激动**：不建工单或同时建 `service/staff` 工单，按 `api-contract.md` 第 13 节上报人工接管事件，并指引游客中心位置。
5. 同一问题同一会话不重复建单；先按 `session_id` 查 `GET /api/tickets?session_id=...` 有 open 工单就复用。

> 现场验证：让 ma 在 LinkSoul 用"屏幕点不动了"调试 → 服务端日志出现 `POST /api/tickets 201`，`GET /api/tickets?status=open` 能看到该工单。
