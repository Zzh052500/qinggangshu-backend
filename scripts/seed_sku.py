"""向数据库写入 seed SKU（幂等：已存在则跳过）。

- HZXT-INC-001：联调价签（有价，可售）
- HZXT-INC-002 ~ HZXT-INC-023：华藏香堂 20 款香品（1 款合写拆 3 款、2 款各分礼盒/单盒两个独立产品，共 22 个商品；
  来源 docs/景区资料.md §五）
  2026-12-17 商户确认不提供价格，保持占位不可售（price_cents=0、stock_status=out_of_stock、available=0），
  价格类问答口径为到店咨询；华藏香堂需提前预约 13186032620；HZXT-INC-016 度母香9款单盒装已售罄。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session

from app.db import engine, init_db
from app.models import SKU


# 华藏香堂售香信息：(sku_id, 产品名称, 等级, 香净重, 香长/香径)
# 原文附件「穆库尔没药、西藏天木、薰陆」为 3 款合写一行，这里拆成 3 个 SKU；
# 「香魂四韵」「朴真茗香」礼盒装/单盒装为两个独立产品，拆为 4 个 SKU（014/015 礼盒装，022/023 单盒装）。
HUAZANG_INCENSE = [
    ("HZXT-INC-002", "沉檀传说", "特级品", "40g/单管", "19.7cm / 1.8mm"),
    ("HZXT-INC-003", "月支神香", "特级品", "60g/单管", "19cm / 1.8mm"),
    ("HZXT-INC-004", "曲水流觞", "特级品", "30g/单管", "21cm / 1.8mm"),
    ("HZXT-INC-005", "松吟·鹤舞 套装", "特级品", "36g/单管", "25cm / 2.0mm"),
    ("HZXT-INC-006", "福禄金钩", "特级品", "40g/单管", "24cm / 2.2mm"),
    ("HZXT-INC-007", "青蓮花蔓", "特级品", "40g/单管", "24cm / 2.2mm"),
    ("HZXT-INC-008", "木法沙与辛巴", "特级品", "60g/单管", "20.6cm / 1.8mm"),
    ("HZXT-INC-009", "玉烛景风 6玻璃管礼盒装", "一级品", "16g/单管", "13cm / 1.8mm"),
    ("HZXT-INC-010", "茶礼 6玻璃管礼盒装", "一级品", "16g/单管", "13cm / 1.8mm"),
    ("HZXT-INC-011", "浮士绘 6玻璃管礼盒装", "一级品", "16g/单管", "13cm / 1.8mm"),
    ("HZXT-INC-012", "晨曦·暮霭 双管玻璃管套装", "一级品", "20g/单管", "17cm / 2.0mm"),
    ("HZXT-INC-013", "薄伽梵歌·曼陀罗舞", "一级品", "20g/单管", "17cm / 2.0mm"),
    ("HZXT-INC-014", "香魂四韵 礼盒装", "一级品", "18g/单管", "17cm / 1.8mm"),
    ("HZXT-INC-015", "朴真茗香 礼盒装", "一级品", "18g/单管", "17cm / 1.8mm"),
    ("HZXT-INC-016", "莲花宝鬘 度母香9款 单盒装", "一级品", "25g/单管", "14.5cm / 1.8mm"),
    ("HZXT-INC-017", "穆库尔没药", "一级品", "80g/单管", "24cm / 2.2mm"),
    ("HZXT-INC-018", "西藏天木", "一级品", "80g/单管", "24cm / 2.2mm"),
    ("HZXT-INC-019", "薰陆", "一级品", "80g/单管", "24cm / 2.2mm"),
    ("HZXT-INC-020", "乳甲檀沉", "一级品", "17g/单管", "17cm / 1.8mm"),
    ("HZXT-INC-021", "印度老山檀", "一级品", "17g/单管", "17cm / 1.8mm"),
    # 「香魂四韵」「朴真茗香」礼盒装/单盒装是两个独立产品（2026-12-17 确认），单盒装单列 SKU
    ("HZXT-INC-022", "香魂四韵 单盒装", "一级品", "15g/单管", "13cm / 1.8mm"),
    ("HZXT-INC-023", "朴真茗香 单盒装", "一级品", "15g/单管", "13cm / 1.8mm"),
]


def _incense_sku(sku_id: str, name: str, grade: str, weight: str, size: str) -> SKU:
    return SKU(
        sku_id=sku_id,
        merchant_id="huazangxiangtang",
        poi_id="P_HUAZANG",
        name=f"华藏香堂·{name}",
        category="香品",
        spec=f"{grade}｜{weight}｜{size}",
        unit="盒",
        price_cents=0,
        promo_price_cents=None,
        promo="",
        channel_url="",
        stock_status="out_of_stock",
        available=0,
        version=1,
        is_deleted=0,
    )


SEED_SKUS = [
    SKU(
        sku_id="HZXT-INC-001",
        merchant_id="huazangxiangtang",
        poi_id="P_HUAZANG",
        name="华藏天然藏香·柏木线香",
        category="香品",
        spec="",
        unit="盒",
        price_cents=6800,
        promo_price_cents=5980,
        promo="景区纪念价",
        channel_url="",
        stock_status="in_stock",
        available=1,
        version=1,
        is_deleted=0,
        updated_at="2026-12-10T00:00:00+00:00",
    ),
    *[_incense_sku(*row) for row in HUAZANG_INCENSE],
]


def main() -> None:
    init_db()
    with Session(engine) as session:
        for sku in SEED_SKUS:
            if session.get(SKU, sku.sku_id) is None:
                session.add(sku)
                print(f"seed: 已写入 {sku.sku_id} {sku.name}")
            else:
                print(f"seed: 已存在 {sku.sku_id}，跳过")
        session.commit()


if __name__ == "__main__":
    main()
