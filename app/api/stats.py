from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field as PField
from sqlmodel import Session

from app.db import get_session
from app.models import Stat

router = APIRouter(prefix="/api", tags=["运营流水"])

EventType = Literal["turn", "interrupt", "tool_call", "lead", "ticket", "safety", "error", "other"]
Modality = Literal["voice", "screen", "manual"]
LeadResult = Literal["success", "failed", "aborted"]


class StatIn(BaseModel):
    """运营流水上报入参（对话轮次 / 路线导引 / 安全事件等）。"""

    model_config = {"title": "运营流水上报入参"}

    session_id: str = PField(min_length=1, max_length=64, description="会话 ID")
    event_type: EventType = PField(description="事件类型：turn 对话、interrupt 打断、tool_call 工具调用、lead 导引、ticket 工单、safety 安全事件、error 错误、other 其他")
    modality: Optional[Modality] = PField(default=None, description="交互方式：voice 语音、screen 屏幕、manual 人工")
    topic: str = PField(default="", max_length=128, description="主题/话题")
    intent: str = PField(default="", max_length=64, description="意图；safety 事件填 takeover / estop / fault_alert / obstacle_stop")
    poi_id: Optional[str] = PField(default=None, max_length=64, description="点位 ID")
    sku_id: Optional[str] = PField(default=None, max_length=64, description="商品 SKU ID")
    ticket_id: Optional[str] = PField(default=None, max_length=64, description="关联工单 ID")
    lead_result: Optional[LeadResult] = PField(default=None, description="导引结果：success / failed / aborted")
    takeover: Literal[0, 1] = PField(default=0, description="是否人工接管：1 是，0 否")
    is_offline: Literal[0, 1] = PField(default=0, description="是否离线兜底：1 是，0 否")
    confidence: Optional[float] = PField(default=None, ge=0.0, le=1.0, description="置信度 0~1")
    latency_ms: Optional[int] = PField(default=None, ge=0, description="端到端耗时（毫秒）")
    user_text_masked: str = PField(default="", max_length=500, description="游客话语（脱敏后）")
    response_summary: str = PField(default="", max_length=500, description="回复摘要 / 事件说明")


@router.post(
    "/stats",
    status_code=201,
    summary="上报运营流水 / 安全事件",
    description="记录对话、导引、工单、安全事件（`event_type=safety`，`intent` 取 takeover/estop/fault_alert/obstacle_stop）等运营流水，返回新建记录的 `id`。",
)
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
