import logging
import secrets
import threading
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field as PField
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.config import settings
from app.db import get_session
from app.models import Ticket, now_utc
from app.services.webhook import deliver_ticket_webhook

logger = logging.getLogger("qinggangshu.tickets")

router = APIRouter(prefix="/api", tags=["tickets"])
admin_router = APIRouter(prefix="/api/admin/tickets", tags=["admin-tickets"])

_GEN_RETRIES = 5
# 单进程内串行化「取号 + commit」，避免并发读同一最大序号撞号；
# IntegrityError 重试保留作多进程/外部写入时的兜底。
_TICKET_LOCK = threading.Lock()

TicketStatus = Literal["open", "in_progress", "closed"]
TicketCategory = Literal["product", "device", "service"]
TicketSeverity = Literal["low", "medium", "high", "critical"]
TicketSource = Literal["agent", "h5", "tablet", "operator"]
WebhookStatus = Literal["pending", "sent", "failed", "skipped"]


class TicketIn(BaseModel):
    session_id: Optional[str] = PField(default=None, max_length=64)
    category: TicketCategory
    sub_category: str = PField(default="", max_length=64)
    source: TicketSource = "agent"
    severity: TicketSeverity = "medium"
    summary: str = PField(min_length=1, max_length=200)
    detail: str = PField(default="", max_length=2000)
    poi_id: Optional[str] = PField(default=None, max_length=64)
    sku_id: Optional[str] = PField(default=None, max_length=64)
    assignee: str = PField(default="", max_length=64)


class TicketPatch(BaseModel):
    """运营/工作人员更新工单：只传要改的字段。"""

    status: Optional[TicketStatus] = None
    assignee: Optional[str] = PField(default=None, max_length=64)
    resolution: Optional[str] = PField(default=None, max_length=1000)


class TicketListOut(BaseModel):
    total: int
    items: list[Ticket]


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
    logger.info(
        "工单创建 %s (%s) category=%s/%s severity=%s source=%s session=%s webhook=%s",
        ticket.ticket_no,
        ticket.ticket_id,
        ticket.category,
        ticket.sub_category or "-",
        ticket.severity,
        ticket.source,
        ticket.session_id or "-",
        ticket.webhook_status,
    )
    if webhook_status == "pending":
        # 工单已 commit，再交给后台发飞书；失败不影响已返回的工单
        background.add_task(deliver_ticket_webhook, ticket.ticket_id)
    return ticket


@router.get("/tickets", response_model=TicketListOut, tags=["tickets"])
def list_tickets(
    status: Optional[TicketStatus] = None,
    category: Optional[TicketCategory] = None,
    severity: Optional[TicketSeverity] = None,
    source: Optional[TicketSource] = None,
    webhook_status: Optional[WebhookStatus] = None,
    ticket_no: Optional[str] = Query(default=None, max_length=32),
    session_id: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    """工单列表（新→旧），支持按状态/类别/级别/来源/webhook/工单号/会话筛选，供看板与工作人员查询。"""
    conditions = []
    if status is not None:
        conditions.append(Ticket.status == status)
    if category is not None:
        conditions.append(Ticket.category == category)
    if severity is not None:
        conditions.append(Ticket.severity == severity)
    if source is not None:
        conditions.append(Ticket.source == source)
    if webhook_status is not None:
        conditions.append(Ticket.webhook_status == webhook_status)
    if ticket_no:
        conditions.append(Ticket.ticket_no == ticket_no)
    if session_id:
        conditions.append(Ticket.session_id == session_id)

    total = session.exec(select(func.count()).select_from(Ticket).where(*conditions)).one()
    items = session.exec(
        select(Ticket)
        .where(*conditions)
        .order_by(Ticket.created_at.desc(), Ticket.ticket_no.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return TicketListOut(total=total, items=list(items))


@router.get("/tickets/{ticket_id}", response_model=Ticket, tags=["tickets"])
def get_ticket(ticket_id: str, session: Session = Depends(get_session)):
    ticket = session.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(404, f"Ticket {ticket_id} not found")
    return ticket


@admin_router.patch("/{ticket_id}", response_model=Ticket)
def update_ticket(ticket_id: str, body: TicketPatch, session: Session = Depends(get_session)):
    """工作人员处理工单：转交（assignee）、状态流转（open→in_progress→closed）、填写处理结果（resolution）。"""
    ticket = session.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(404, f"Ticket {ticket_id} not found")
    patch = body.model_dump(exclude_unset=True)
    if not patch:
        raise HTTPException(422, "没有需要更新的字段")
    for key, value in patch.items():
        if value is None:
            raise HTTPException(422, f"字段 {key} 不能为 null")

    now = now_utc()
    if "status" in patch and patch["status"] != ticket.status:
        if patch["status"] == "closed":
            ticket.closed_at = now
        elif ticket.status == "closed":
            # 重新打开：清掉关闭时间
            ticket.closed_at = None
    for key, value in patch.items():
        setattr(ticket, key, value)
    ticket.updated_at = now
    session.add(ticket)
    session.commit()
    session.refresh(ticket)
    logger.info(
        "工单更新 %s (%s) status=%s assignee=%s resolution=%s",
        ticket.ticket_no,
        ticket.ticket_id,
        ticket.status,
        ticket.assignee or "-",
        "有" if ticket.resolution else "-",
    )
    return ticket


@admin_router.post("/{ticket_id}/webhook", status_code=202, response_model=Ticket)
def resend_ticket_webhook(
    ticket_id: str,
    background: BackgroundTasks,
    session: Session = Depends(get_session),
):
    """重发飞书通知（用于 webhook_status=failed / skipped 的工单）。返回 202，后台发送，轮询 GET 看结果。"""
    if not settings.feishu_webhook:
        raise HTTPException(400, "FEISHU_WEBHOOK 未配置，无法发送")
    ticket = session.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(404, f"Ticket {ticket_id} not found")
    if ticket.webhook_status == "sent":
        raise HTTPException(409, "该工单 Webhook 已发送成功，无需重发")
    ticket.webhook_status = "pending"
    ticket.updated_at = now_utc()
    session.add(ticket)
    session.commit()
    session.refresh(ticket)
    background.add_task(deliver_ticket_webhook, ticket.ticket_id)
    logger.info("工单 %s 重新发送 webhook", ticket.ticket_no)
    return ticket
