import logging
import secrets
import threading
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field as PField
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.config import settings
from app.db import get_session
from app.models import Ticket, now_utc
from app.services.webhook import deliver_ticket_webhook

logger = logging.getLogger("qinggangshu.tickets")

router = APIRouter(prefix="/api", tags=["tickets"])

_GEN_RETRIES = 5
# 单进程内串行化「取号 + commit」，避免并发读同一最大序号撞号；
# IntegrityError 重试保留作多进程/外部写入时的兜底。
_TICKET_LOCK = threading.Lock()


class TicketIn(BaseModel):
    session_id: Optional[str] = PField(default=None, max_length=64)
    category: Literal["product", "device", "service"]
    sub_category: str = PField(default="", max_length=64)
    source: Literal["agent", "h5", "tablet", "operator"] = "agent"
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    summary: str = PField(min_length=1, max_length=200)
    detail: str = PField(default="", max_length=2000)
    poi_id: Optional[str] = PField(default=None, max_length=64)
    sku_id: Optional[str] = PField(default=None, max_length=64)
    assignee: str = PField(default="", max_length=64)


def _next_ticket_no(session: Session, day: str) -> str:
    prefix = f"QGS-{day}-"
    latest = session.exec(
        select(Ticket.ticket_no)
        .where(Ticket.ticket_no.like(prefix + "%"))
        .order_by(Ticket.ticket_no.desc())
        .limit(1)
    ).first()
    seq = int(latest.rsplit("-", 1)[1]) + 1 if latest else 1
    return f"{prefix}{seq:04d}"


@router.post("/tickets", status_code=201, response_model=Ticket)
def create_ticket(
    body: TicketIn,
    background: BackgroundTasks,
    session: Session = Depends(get_session),
):
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    now = now_utc()
    webhook_status = "pending" if settings.feishu_webhook else "skipped"

    ticket = None
    with _TICKET_LOCK:
        for _ in range(_GEN_RETRIES):
            ticket = Ticket(
                ticket_id="t_" + secrets.token_hex(6),
                ticket_no=_next_ticket_no(session, day),
                session_id=body.session_id,
                category=body.category,
                sub_category=body.sub_category,
                source=body.source,
                severity=body.severity,
                status="open",
                summary=body.summary,
                detail=body.detail,
                poi_id=body.poi_id,
                sku_id=body.sku_id,
                assignee=body.assignee,
                webhook_status=webhook_status,
                created_at=now,
                updated_at=now,
            )
            session.add(ticket)
            try:
                session.commit()
                break
            except IntegrityError:
                # 并发下 ticket_no 撞号，回滚后重新取号
                session.rollback()
                ticket = None
    if ticket is None:
        raise HTTPException(500, "工单号生成冲突，请重试")

    session.refresh(ticket)
    if webhook_status == "pending":
        # 工单已 commit，再交给后台发飞书；失败不影响已返回的工单
        background.add_task(deliver_ticket_webhook, ticket.ticket_id)
    return ticket


@router.get("/tickets/{ticket_id}", response_model=Ticket, tags=["tickets"])
def get_ticket(ticket_id: str, session: Session = Depends(get_session)):
    ticket = session.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(404, f"Ticket {ticket_id} not found")
    return ticket
