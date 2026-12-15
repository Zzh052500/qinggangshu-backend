from fastapi import FastAPI
from app.db import init_db
from app.core.config import settings
from app.api import sku


app = FastAPI(title=settings.app_name)
app.include_router(sku.router)


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/health")
def health():
    return {"ok": True, "app": settings.app_name}
