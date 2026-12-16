from sqlmodel import SQLModel, Field
from typing import Optional
from datetime import datetime, timezone


def now_utc():
    return datetime.now(timezone.utc).isoformat()


class POI(SQLModel, table=True):
    """点位：poi_topology.json 的只读镜像（坐标由 li 实测填写，后台不改）。"""

    __tablename__ = "poi"
    poi_id: str = Field(primary_key=True)
    name: str
    category: str = "other"
    map_id: str = ""
    point_id: str = ""
    x: float = 0.0
    y: float = 0.0
    yaw: float = 0.0
    allow_autonomous_lead: int = 0
    lead_speed_mps: float = 0.0
    verbal_direction: str = ""
    region_id: str = ""
    tags_json: str = "[]"
    status: str = "active"
    source_hash: str = ""
    source_version: str = ""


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


class Ticket(SQLModel, table=True):
    """工单：先落库再发飞书 webhook，失败不影响工单本身。"""

    __tablename__ = "tickets"
    ticket_id: str = Field(primary_key=True)
    ticket_no: str = Field(index=True, unique=True)
    session_id: Optional[str] = None
    category: str = Field(index=True)
    sub_category: str = ""
    source: str = "agent"
    severity: str = "medium"
    status: str = Field(default="open", index=True)
    summary: str
    detail: str = ""
    poi_id: Optional[str] = None
    sku_id: Optional[str] = None
    assignee: str = ""
    resolution: str = ""
    webhook_status: str = Field(default="pending", index=True)
    created_at: str = Field(default_factory=now_utc, index=True)
    updated_at: str = Field(default_factory=now_utc)
    closed_at: Optional[str] = None


class Stat(SQLModel, table=True):
    """运营流水：高写入，按常见查询字段建索引。"""

    __tablename__ = "stats"
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    event_type: str = Field(index=True)
    modality: str = ""
    topic: str = ""
    intent: str = ""
    poi_id: Optional[str] = None
    sku_id: Optional[str] = None
    ticket_id: Optional[str] = None
    lead_result: str = ""
    takeover: int = 0
    is_offline: int = 0
    confidence: Optional[float] = None
    latency_ms: Optional[int] = None
    user_text_masked: str = ""
    response_summary: str = ""
    created_at: str = Field(default_factory=now_utc, index=True)
