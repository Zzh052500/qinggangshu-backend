from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field as PField
from sqlmodel import Session

from app.db import get_session
from app.models import Stat

router = APIRouter(prefix="/api", tags=["stats"])

EventType = Literal["turn", "interrupt", "tool_call", "lead", "ticket", "safety", "error", "other"]
Modality = Literal["voice", "screen", "manual"]
LeadResult = Literal["success", "failed", "aborted"]


class StatIn(BaseModel):
    session_id: str = PField(min_length=1, max_length=64)
    event_type: EventType
    modality: Optional[Modality] = None
    topic: str = PField(default="", max_length=128)
    intent: str = PField(default="", max_length=64)
    poi_id: Optional[str] = PField(default=None, max_length=64)
    sku_id: Optional[str] = PField(default=None, max_length=64)
    ticket_id: Optional[str] = PField(default=None, max_length=64)
    lead_result: Optional[LeadResult] = None
    takeover: Literal[0, 1] = 0
    is_offline: Literal[0, 1] = 0
    confidence: Optional[float] = PField(default=None, ge=0.0, le=1.0)
    latency_ms: Optional[int] = PField(default=None, ge=0)
    user_text_masked: str = PField(default="", max_length=500)
    response_summary: str = PField(default="", max_length=500)


@router.post("/stats", status_code=201)
def create_stat(body: StatIn, session: Session = Depends(get_session)):
    stat = Stat(
        session_id=body.session_id,
        event_type=body.event_type,
        modality=body.modality or "",
        topic=body.topic,
        intent=body.intent,
        poi_id=body.poi_id,
        sku_id=body.sku_id,
        ticket_id=body.ticket_id,
        lead_result=body.lead_result or "",
        takeover=body.takeover,
        is_offline=body.is_offline,
        confidence=body.confidence,
        latency_ms=body.latency_ms,
        user_text_masked=body.user_text_masked,
        response_summary=body.response_summary,
    )
    session.add(stat)
    session.commit()
    session.refresh(stat)
    return {"id": stat.id}
