from sqlmodel import SQLModel, Field
from typing import Optional
from datetime import datetime, timezone


def now_utc():
    return datetime.now(timezone.utc).isoformat()


class SKU(SQLModel, table=True):
    __tablename__ = "sku"
    sku_id: str = Field(primary_key=True)
    merchant_id: str
    poi_id: Optional[str] = None
    name: str
    category: str = "other"
    spec: str = ""
    unit: str = "件"
    price_cents: int = 0
    promo_price_cents: Optional[int] = None
    promo: str = ""
    channel_url: str = ""
    stock_status: str = "in_stock"
    available: int = 1
    version: int = 1
    is_deleted: int = 0
    updated_at: str = Field(default_factory=now_utc)
