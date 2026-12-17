from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field as PField
from sqlmodel import Session

from app.db import get_session
from app.models import SKU, now_utc

router = APIRouter(prefix="/api/sku", tags=["商品价签（查询）"])
admin_router = APIRouter(prefix="/api/admin/sku", tags=["商品价签（后台）"])


@router.get("/{sku_id}", summary="查询单个 SKU 价签", description="给 Agent 工具 `get_sku_price` 使用；不存在或已软删返回 404。")
def get_sku(sku_id: str, session: Session = Depends(get_session)):
    sku = session.get(SKU, sku_id)
    if not sku or sku.is_deleted:
        raise HTTPException(404, f"SKU {sku_id} not found")
    return sku


class SkuPatch(BaseModel):
    """SKU 局部更新入参：只传要改的字段；`promo_price_cents` / `poi_id` 显式传 null 表示清空。"""

    model_config = {"title": "SKU 局部更新"}

    merchant_id: Optional[str] = PField(default=None, min_length=1, max_length=64, description="商户 ID")
    poi_id: Optional[str] = PField(default=None, max_length=64, description="关联点位 ID；传 null 清空")
    name: Optional[str] = PField(default=None, min_length=1, max_length=128, description="商品名称")
    category: Optional[str] = PField(default=None, max_length=32, description="商品分类，如「香品」")
    spec: Optional[str] = PField(default=None, max_length=128, description="规格，如「一级品｜18g/单管｜17cm / 1.8mm」")
    unit: Optional[str] = PField(default=None, max_length=16, description="单位，如「盒」")
    price_cents: Optional[int] = PField(default=None, ge=0, description="价格（单位：分），如 6800 = 68.00 元")
    promo_price_cents: Optional[int] = PField(default=None, ge=0, description="促销价（分）；传 null 清空")
    promo: Optional[str] = PField(default=None, max_length=128, description="促销说明")
    channel_url: Optional[str] = PField(default=None, max_length=512, description="购买/详情链接")
    stock_status: Optional[str] = PField(default=None, max_length=32, description="库存状态：in_stock / out_of_stock")
    available: Optional[Literal[0, 1]] = PField(default=None, description="是否可售：1 可售，0 不可售")
    is_deleted: Optional[Literal[0, 1]] = PField(default=None, description="软删标记：1 已删除，0 正常")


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


@admin_router.patch(
    "/{sku_id}",
    response_model=SKU,
    summary="SKU 热更新（改价/上下架/改名称）",
    description=(
        "局部更新，只传要改的字段；成功后 `version+1`、`updated_at` 刷新，立即生效无需重启。"
        "空请求体或必填字段传 null 返回 422，SKU 不存在返回 404。"
        "⚠️ 注意：Swagger 默认请求体模板里的 `\"string\"` / `0` 会把没想改的字段一起覆盖成乱数据——"
        "测试时请整段删除默认模板，只保留要改的字段（如 `{\"price_cents\": 12800, \"available\": 1}`）。"
    ),
)
def patch_sku(sku_id: str, body: SkuPatch, session: Session = Depends(get_session)):
    """局部更新 SKU；空 body → 422「没有需要更新的字段」，不可空字段显式传 null → 422。"""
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
