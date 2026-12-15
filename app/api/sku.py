from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field as PField
from sqlmodel import Session

from app.db import get_session
from app.models import SKU, now_utc

router = APIRouter(prefix="/api/sku", tags=["sku"])
admin_router = APIRouter(prefix="/api/admin/sku", tags=["admin-sku"])


@router.get("/{sku_id}")
def get_sku(sku_id: str, session: Session = Depends(get_session)):
    sku = session.get(SKU, sku_id)
    if not sku or sku.is_deleted:
        raise HTTPException(404, f"SKU {sku_id} not found")
    return sku


class SkuPatch(BaseModel):
    """局部更新：只传要改的字段；promo_price_cents / poi_id 显式传 null 表示清空。"""

    merchant_id: Optional[str] = PField(default=None, min_length=1, max_length=64)
    poi_id: Optional[str] = PField(default=None, max_length=64)
    name: Optional[str] = PField(default=None, min_length=1, max_length=128)
    category: Optional[str] = PField(default=None, max_length=32)
    spec: Optional[str] = PField(default=None, max_length=128)
    unit: Optional[str] = PField(default=None, max_length=16)
    price_cents: Optional[int] = PField(default=None, ge=0)
    promo_price_cents: Optional[int] = PField(default=None, ge=0)
    promo: Optional[str] = PField(default=None, max_length=128)
    channel_url: Optional[str] = PField(default=None, max_length=512)
    stock_status: Optional[str] = PField(default=None, max_length=32)
    available: Optional[Literal[0, 1]] = None
    is_deleted: Optional[Literal[0, 1]] = None


_NON_NULLABLE = {
    "merchant_id",
    "name",
    "category",
    "spec",
    "unit",
    "price_cents",
    "promo",
    "channel_url",
    "stock_status",
    "available",
    "is_deleted",
}


@admin_router.patch("/{sku_id}", response_model=SKU)
def patch_sku(sku_id: str, body: SkuPatch, session: Session = Depends(get_session)):
    sku = session.get(SKU, sku_id)
    if sku is None:
        raise HTTPException(404, f"SKU {sku_id} not found")
    patch = body.model_dump(exclude_unset=True)
    if not patch:
        raise HTTPException(422, "没有需要更新的字段")
    for key, value in patch.items():
        if key in _NON_NULLABLE and value is None:
            raise HTTPException(422, f"字段 {key} 不能为 null")
        setattr(sku, key, value)
    sku.version += 1
    sku.updated_at = now_utc()
    session.add(sku)
    session.commit()
    session.refresh(sku)
    return sku
