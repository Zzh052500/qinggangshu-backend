import logging
import os

import psutil
from fastapi import FastAPI, Request

from app.api import sku, stats, tickets
from app.core.config import settings
from app.db import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("qinggangshu")

app = FastAPI(title=settings.app_name)
app.include_router(sku.router)
app.include_router(sku.admin_router)
app.include_router(tickets.router)
app.include_router(tickets.admin_router)
app.include_router(stats.router)

_PROCESS = psutil.Process(os.getpid())


def _rss_mb() -> float:
    return _PROCESS.memory_info().rss / (1024 * 1024)


@app.on_event("startup")
def on_startup():
    init_db()


@app.middleware("http")
async def rss_guard(request: Request, call_next):
    """单个请求让进程 RSS 涨超过阈值（默认 5MB）就记 warning。"""
    before = _rss_mb()
    response = await call_next(request)
    delta = _rss_mb() - before
    if delta > settings.rss_warn_delta_mb:
        logger.warning(
            "RSS 单请求增长 %.2f MB: %s %s",
            delta,
            request.method,
            request.url.path,
        )
    return response


@app.get("/health")
def health():
    return {"ok": True, "app": settings.app_name, "rss_mb": round(_rss_mb(), 1)}
