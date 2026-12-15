# 青杠树服务中台镜像（PC2 ARM64 用 podman/docker build 均可）
#   podman build -t localhost/qinggangshu-backend:latest .
#   podman save localhost/qinggangshu-backend:latest -o qinggangshu-backend.tar   # 封板前离线留存
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 装 uv，只按 lock 文件装依赖（不装项目本身）
RUN pip install uv
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-install-project --no-dev

COPY app ./app
COPY scripts ./scripts

ENV PATH="/app/.venv/bin:${PATH}"
ENV DB_PATH=/app/data/qinggangshu.db

VOLUME ["/app/data"]
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
