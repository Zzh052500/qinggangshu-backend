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

router = APIRouter(prefix="/api", tags=["工单（受理/查询）"])
admin_router = APIRouter(prefix="/api/admin/tickets", tags=["工单管理（后台）"])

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
    """创建工单入参。"""

    model_config = {"title": "工单创建入参"}

    session_id: Optional[str] = PField(default=None, max_length=64, description="会话 ID")
    category: TicketCategory = PField(description="类别：product 商品、device 设备、service 服务")
    sub_category: str = PField(default="", max_length=64, description="子类：price_error / out_of_stock / quality / robot_offline / touch_screen / audio / route_error / staff / other")
    source: TicketSource = "agent"
    severity: TicketSeverity = "medium"
    summary: str = PField(min_length=1, max_length=200, description="现象摘要")
    detail: str = PField(default="", max_length=2000, description="详细描述")
    poi_id: Optional[str] = PField(default=None, max_length=64, description="点位 ID")
    sku_id: Optional[str] = PField(default=None, max_length=64, description="商品 SKU ID（商品类工单）")
    assignee: str = PField(default="", max_length=64, description="指派处理人，留空表示未指派")


class TicketPatch(BaseModel):
    """工单处置入参：只传要改的字段。"""

    model_config = {"title": "工单处置入参"}

    status: Optional[TicketStatus] = PField(default=None, description="状态：open 待处理、in_progress 处理中、closed 已解决")
    assignee: Optional[str] = PField(default=None, max_length=64, description="处理人；传空串表示改回未指派")
    resolution: Optional[str] = PField(default=None, max_length=1000, description="处理结果说明（关单时填写）")


class TicketListOut(BaseModel):
    """工单列表响应。"""

    total: int = PField(description="符合条件的工单总数")
    items: list[Ticket] = PField(description="当前页的工单")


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


@router.post(
    "/tickets",
    status_code=201,
    response_model=Ticket,
    summary="上报工单（建单）",
    description="给 Agent 工具 `create_ticket` 使用。生成工单号 `QGS-YYYYMMDD-NNNN`；若配置了 `FEISHU_WEBHOOK`，后台异步发送飞书通知（失败不影响返回）。",
)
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


@router.get("/tickets", response_model=TicketListOut, summary="查询工单列表（筛选 + 分页）", description="按创建时间倒序返回，供看板、工作人员查询进度和值守检查 webhook 状态。")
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


@router.get("/tickets/{ticket_id}", response_model=Ticket, summary="查询单个工单", description="按 ticket_id 查询工单详情；不存在返回 404。")
def get_ticket(ticket_id: str, session: Session = Depends(get_session)):
    ticket = session.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(404, f"Ticket {ticket_id} not found")
    return ticket


@admin_router.patch(
    "/{ticket_id}",
    response_model=Ticket,
    summary="处置工单（转交 / 处理中 / 关闭 + 处理结果）",
    description="局部更新，只传要改的字段。状态改为 `closed` 时自动写 `closed_at`，从 `closed` 改回其他状态会清空 `closed_at`。空请求体或字段传 null 返回 422。",
)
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


@admin_router.post(
    "/{ticket_id}/webhook",
    status_code=202,
    response_model=Ticket,
    summary="重发工单飞书通知",
    description="用于 `webhook_status=failed` / `skipped` 的工单补发。`FEISHU_WEBHOOK` 未配置返回 400；已发送成功（`sent`）返回 409。受理后返回 202，后台发送，可轮询 GET 看最终状态。",
)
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
