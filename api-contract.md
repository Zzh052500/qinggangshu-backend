# 青杠树服务中台 — API 契约（给 ma / LinkSoul 联调）

- 版本：v0.1（2026-12-15）
- 对应代码：`app/api/sku.py`
- 用途：ma 在 LinkSoul 配置自定义工具 `get_sku_price`，查询景区商户商品的价格与促销信息

## 1. 服务地址

| 项 | 值 |
|---|---|
| 本地联调 Base URL | `http://<本机局域网IP>:8000`（同公司 WiFi，不需要 cpolar） |
| Swagger 文档 | `http://<IP>:8000/docs` |
| 健康检查 | `GET /health` → `{"ok": true, "app": "Qinggangshu Backend"}` |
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

## 6. 待补接口（P0，后续版本另行补充契约）

- `POST /api/tickets`（工单上报，飞书 webhook 失败不阻塞）
- `POST /api/stats`（运营流水）
- `PATCH /api/admin/sku/{sku_id}`（SKU 热更新）
