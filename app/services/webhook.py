"""飞书 Webhook 发送：先写库、后台发送、失败重试不阻塞工单。"""
import logging
import random
import time
from typing import Optional

import requests
from sqlmodel import Session

from app.core.config import settings
from app.db import engine
from app.models import Ticket, now_utc

logger = logging.getLogger("qinggangshu.webhook")

MAX_ATTEMPTS = 5
BACKOFF_BASE = 1.0  # 秒：1、2、4、8（共 5 次尝试）
MAX_BACKOFF = 30.0
REQUEST_TIMEOUT = 5.0


def build_ticket_text(ticket: Ticket) -> str:
    sub = f"/{ticket.sub_category}" if ticket.sub_category else ""
    return (
        f"【青杠树工单 {ticket.ticket_no}】{ticket.summary}\n"
        f"类别: {ticket.category}{sub}  级别: {ticket.severity}  来源: {ticket.source}\n"
        f"点位: {ticket.poi_id or '-'}  商品: {ticket.sku_id or '-'}  会话: {ticket.session_id or '-'}\n"
        f"详情: {ticket.detail or '-'}"
    )


def _is_success(resp) -> bool:
    if resp.status_code != 200:
        return False
    try:
        data = resp.json()
    except ValueError:
        return False
    # 飞书自定义机器人：新格式 {"code": 0}，旧格式 {"StatusCode": 0}
    return data.get("code") == 0 or data.get("StatusCode") == 0


def _retry_after(resp) -> Optional[float]:
    if resp.status_code != 429:
        return None
    value = resp.headers.get("Retry-After")
    try:
        return min(float(value), MAX_BACKOFF) if value is not None else None
    except ValueError:
        return None


def send_feishu_text(
    url: str,
    text: str,
    *,
    max_attempts: int = MAX_ATTEMPTS,
    backoff_base: float = BACKOFF_BASE,
    sleep=time.sleep,
    post=requests.post,
) -> bool:
    """发送飞书文本消息。429 / 5xx / 网络错误按指数退避重试，其它失败不重试。"""
    payload = {"msg_type": "text", "content": {"text": text}}
    for attempt in range(1, max_attempts + 1):
        retry_delay: Optional[float] = None
        try:
            resp = post(url, json=payload, timeout=REQUEST_TIMEOUT)
            if _is_success(resp):
                return True
            if resp.status_code != 429 and resp.status_code < 500:
                # 业务失败 / 4xx（非限频）：重试也没用，直接放弃
                logger.error(
                    "飞书 webhook 返回失败且不可重试: status=%s body=%s",
                    resp.status_code,
                    resp.text[:200],
                )
                return False
            retry_delay = _retry_after(resp)
            logger.warning(
                "飞书 webhook 第 %d/%d 次尝试失败: status=%s",
                attempt,
                max_attempts,
                resp.status_code,
            )
        except requests.RequestException as exc:
            logger.warning(
                "飞书 webhook 第 %d/%d 次尝试异常: %s", attempt, max_attempts, exc
            )
        if attempt == max_attempts:
            break
        delay = min(MAX_BACKOFF, backoff_base * (2 ** (attempt - 1)))
        delay += random.uniform(0, 0.5)  # 抖动，避免和其他机器人同时打飞书
        if retry_delay is not None:
            delay = max(delay, retry_delay)
        sleep(delay)
    logger.error("飞书 webhook 重试 %d 次仍失败，工单保持 webhook_status=failed", max_attempts)
    return False


def deliver_ticket_webhook(ticket_id: str, url: Optional[str] = None) -> None:
    """FastAPI 后台任务：发送工单通知，结果只更新 webhook_status，不动工单本体。"""
    url = url or settings.feishu_webhook
    if not url:
        return
    with Session(engine) as session:
        ticket = session.get(Ticket, ticket_id)
        if ticket is None:
            return
        if ticket.webhook_status != "pending":
            return
        ok = send_feishu_text(url, build_ticket_text(ticket))
        ticket.webhook_status = "sent" if ok else "failed"
        ticket.updated_at = now_utc()
        session.add(ticket)
        session.commit()
    logger.info("工单 %s webhook %s", ticket_id, "已发送" if ok else "失败")
