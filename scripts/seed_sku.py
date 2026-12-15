"""向数据库写入最小联调 seed（SKU HZXT-INC-001），可重复执行（已存在则跳过）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session

from app.db import engine, init_db
from app.models import SKU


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
]


def main() -> None:
    init_db()
    with Session(engine) as session:
        for sku in SEED_SKUS:
            if session.get(SKU, sku.sku_id) is None:
                session.add(sku)
                print(f"seed: 已写入 {sku.sku_id}")
            else:
                print(f"seed: 已存在 {sku.sku_id}，跳过")
        session.commit()


if __name__ == "__main__":
    main()
