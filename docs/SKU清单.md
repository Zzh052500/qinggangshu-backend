# SKU 清单（价签）

数据镜像自本地 SQLite `data/qinggangshu.db` 的 `sku` 表（2026-12-17），共 **23 个**：
1 个联调价签 + 华藏香堂 22 个香品商品。种子定义在 `scripts/seed_sku.py`；来源说明见 `docs/景区资料.md` §五。

## 字段说明

| 字段 | 含义 |
|---|---|
| `sku_id` | SKU 主键（`HZXT-INC-001` ~ `023`），查价 / 报修 `sku_id` 都用它 |
| `name` | 商品名称（`华藏香堂·` + 产品名） |
| `category` | 商品分类（`香品`） |
| `spec` | 规格：`等级｜香净重｜香长/香径` |
| `unit` | 单位（`盒`） |
| `price_cents` | 价格（**分**），6800 = 68.00 元 |
| `promo_price_cents` | 促销价（分），无则空 |
| `promo` | 促销说明 |
| `stock_status` | `in_stock` 可售 / `out_of_stock` 不可售 |
| `available` | 1 可售 / 0 不可售 |
| `merchant_id` | 商户 ID：`huazangxiangtang`（华藏香堂，全部 SKU 相同） |
| `poi_id` | 点位 ID：`P_HUAZANG`（华藏香堂，全部 SKU 相同） |

> **状态约定（2026-12-17 商户确认）**：华藏香堂不对外提供商品价格，22 个香品 SKU 为**占位不可售**
> （`price_cents=0`、`promo_price_cents=null`、`stock_status=out_of_stock`、`available=0`）。
> 价格类问答口径：到华藏香堂（需提前预约 **13186032620**）或游客中心售货点向工作人员咨询。
> 拿到报价后用 `PATCH /api/admin/sku/{sku_id}` 热更新并上架（`available=1`、`stock_status="in_stock"`）。

---

## 1. 联调价签（有价、可售）

| sku_id | 名称 | 分类 | 规格 | 单位 | price_cents | promo_price_cents | promo | stock_status | available |
|---|---|---|---|---|---|---|---|---|---|
| HZXT-INC-001 | 华藏天然藏香·柏木线香 | 香品 | — | 盒 | 6800（68 元） | 5980（59.80 元） | 景区纪念价 | in_stock | 1 |

## 2. 华藏香堂香品（22 个商品，占位不可售）

### 特级品（7 款）

| sku_id | 名称 | 等级 | 香净重 | 香长/香径 | unit | price_cents | stock_status | available |
|---|---|---|---|---|---|---|---|---|
| HZXT-INC-002 | 华藏香堂·沉檀传说 | 特级品 | 40g/单管 | 19.7cm / 1.8mm | 盒 | 0 | out_of_stock | 0 |
| HZXT-INC-003 | 华藏香堂·月支神香 | 特级品 | 60g/单管 | 19cm / 1.8mm | 盒 | 0 | out_of_stock | 0 |
| HZXT-INC-004 | 华藏香堂·曲水流觞 | 特级品 | 30g/单管 | 21cm / 1.8mm | 盒 | 0 | out_of_stock | 0 |
| HZXT-INC-005 | 华藏香堂·松吟·鹤舞 套装 | 特级品 | 36g/单管 | 25cm / 2.0mm | 盒 | 0 | out_of_stock | 0 |
| HZXT-INC-006 | 华藏香堂·福禄金钩 | 特级品 | 40g/单管 | 24cm / 2.2mm | 盒 | 0 | out_of_stock | 0 |
| HZXT-INC-007 | 华藏香堂·青蓮花蔓 | 特级品 | 40g/单管 | 24cm / 2.2mm | 盒 | 0 | out_of_stock | 0 |
| HZXT-INC-008 | 华藏香堂·木法沙与辛巴 | 特级品 | 60g/单管 | 20.6cm / 1.8mm | 盒 | 0 | out_of_stock | 0 |

### 一级品（15 款）

| sku_id | 名称 | 等级 | 香净重 | 香长/香径 | unit | price_cents | stock_status | available | 备注 |
|---|---|---|---|---|---|---|---|---|---|
| HZXT-INC-009 | 华藏香堂·玉烛景风 6玻璃管礼盒装 | 一级品 | 16g/单管 | 13cm / 1.8mm | 盒 | 0 | out_of_stock | 0 | |
| HZXT-INC-010 | 华藏香堂·茶礼 6玻璃管礼盒装 | 一级品 | 16g/单管 | 13cm / 1.8mm | 盒 | 0 | out_of_stock | 0 | |
| HZXT-INC-011 | 华藏香堂·浮士绘 6玻璃管礼盒装 | 一级品 | 16g/单管 | 13cm / 1.8mm | 盒 | 0 | out_of_stock | 0 | |
| HZXT-INC-012 | 华藏香堂·晨曦·暮霭 双管玻璃管套装 | 一级品 | 20g/单管 | 17cm / 2.0mm | 盒 | 0 | out_of_stock | 0 | |
| HZXT-INC-013 | 华藏香堂·薄伽梵歌·曼陀罗舞 | 一级品 | 20g/单管 | 17cm / 2.0mm | 盒 | 0 | out_of_stock | 0 | |
| HZXT-INC-014 | 华藏香堂·香魂四韵 礼盒装 | 一级品 | 18g/单管 | 17cm / 1.8mm | 盒 | 0 | out_of_stock | 0 | 与 022 单盒装是两个独立产品 |
| HZXT-INC-015 | 华藏香堂·朴真茗香 礼盒装 | 一级品 | 18g/单管 | 17cm / 1.8mm | 盒 | 0 | out_of_stock | 0 | 与 023 单盒装是两个独立产品 |
| HZXT-INC-016 | 华藏香堂·莲花宝鬘 度母香9款 单盒装 | 一级品 | 25g/单管 | 14.5cm / 1.8mm | 盒 | 0 | out_of_stock | 0 | **已售罄，需提前预约 13186032620** |
| HZXT-INC-017 | 华藏香堂·穆库尔没药 | 一级品 | 80g/单管 | 24cm / 2.2mm | 盒 | 0 | out_of_stock | 0 | 独立商品（2026-12-17 确认） |
| HZXT-INC-018 | 华藏香堂·西藏天木 | 一级品 | 80g/单管 | 24cm / 2.2mm | 盒 | 0 | out_of_stock | 0 | 独立商品（2026-12-17 确认） |
| HZXT-INC-019 | 华藏香堂·薰陆 | 一级品 | 80g/单管 | 24cm / 2.2mm | 盒 | 0 | out_of_stock | 0 | 独立商品（2026-12-17 确认） |
| HZXT-INC-020 | 华藏香堂·乳甲檀沉 | 一级品 | 17g/单管 | 17cm / 1.8mm | 盒 | 0 | out_of_stock | 0 | |
| HZXT-INC-021 | 华藏香堂·印度老山檀 | 一级品 | 17g/单管 | 17cm / 1.8mm | 盒 | 0 | out_of_stock | 0 | |
| HZXT-INC-022 | 华藏香堂·香魂四韵 单盒装 | 一级品 | 15g/单管 | 13cm / 1.8mm | 盒 | 0 | out_of_stock | 0 | 与 014 礼盒装是两个独立产品 |
| HZXT-INC-023 | 华藏香堂·朴真茗香 单盒装 | 一级品 | 15g/单管 | 13cm / 1.8mm | 盒 | 0 | out_of_stock | 0 | 与 015 礼盒装是两个独立产品 |

> 商品条码/实物编号：商户尚未提供，待确认。

---

## 3. 查询方式

```bash
# SQLite 直接查全部
sqlite3 -header -column ~/qinggangshu-backend/data/qinggangshu.db \
  "select sku_id, name, spec, price_cents, stock_status, available, version from sku order by sku_id;"

# 接口查单个（Swagger：商品价签（查询）→ GET /api/sku/{sku_id}）
curl http://127.0.0.1:8000/api/sku/HZXT-INC-001
```

## 4. 改价 / 上架（热更新）

`PATCH /api/admin/sku/{sku_id}`（Swagger：商品价签（后台）），只传要改的字段，`price_cents` 用**分**：

```json
{"price_cents": 6800, "promo_price_cents": 5980, "promo": "景区纪念价", "available": 1, "stock_status": "in_stock"}
```

成功后 `version+1`、立即生效无需重启。占位不可售的香品在拿到报价前不要把 `available` 改成 1、也不要填 0 以外的价格（避免 Agent 报 0 元）。

## 5. 变更记录

- 2026-12-17：华藏香堂确认「香魂四韵」「朴真茗香」分礼盒装/单盒装两个独立产品 → `HZXT-INC-014/015` 改为礼盒装（18g/17cm），新增 `HZXT-INC-022/023` 单盒装（15g/13cm）。
