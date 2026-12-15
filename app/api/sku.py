from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session
from app.db import get_session
from app.models import SKU


router = APIRouter(prefix="/api/sku", tags=["sku"])


@router.get("/{sku_id}")
def get_sku(sku_id: str, session: Session = Depends(get_session)):
    sku = session.get(SKU, sku_id)
    if not sku or sku.is_deleted:
        raise HTTPException(404, f"SKU {sku_id} not found")
    return sku
