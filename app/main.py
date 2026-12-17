import logging
import os

import psutil
from fastapi import FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

from app.api import sku, stats, tickets
from app.core.config import settings
from app.db import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("qinggangshu")

_OPENAPI_TAGS = [
    {"name": "系统", "description": "健康检查"},
    {"name": "商品价签（查询）", "description": "给 Agent 工具 `get_sku_price` 用"},
    {"name": "商品价签（后台）", "description": "运营热更新 SKU（改价、上下架、改名称）"},
    {
        "name": "工单（受理/查询）",
        "description": "给 Agent 工具 `create_ticket` 用；建单、列表、详情查询",
    },
    {
        "name": "工单管理（后台）",
        "description": "工作人员处置工单：转交 / 处理 / 关闭 + 处理结果；重发飞书通知",
    },
    {"name": "运营流水", "description": "对话 / 导引 / 工单 / 安全事件流水上报"},
]

app = FastAPI(
    title=settings.app_name,
    description="青杠树景区机器人导览导购 · 本地服务中台。字段与调用口径详见仓库根目录 `api-contract.md`。",
    version="0.4",
    openapi_tags=_OPENAPI_TAGS,
    docs_url=None,
)
app.include_router(sku.router)
app.include_router(sku.admin_router)
app.include_router(tickets.router)
app.include_router(tickets.admin_router)
app.include_router(stats.router)

# 默认 Swagger UI 界面文案是英文，这里在页面加载后把常见按钮/标签替换成中文
_SWAGGER_ZH_SCRIPT = """<script>
(function () {
  var dict = {
    "Try it out": "试一试", "Cancel": "取消", "Execute": "执行", "Clear": "清空",
    "Parameters": "请求参数", "No parameters": "无参数", "Request body": "请求体",
    "Responses": "响应", "Response body": "响应内容", "Server response": "服务器响应",
    "Schemas": "数据模型", "Schema": "模型", "Example Value": "示例值", "Media type": "媒体类型",
    "Request URL": "请求地址", "Code": "状态码", "Details": "详情", "Description": "说明",
    "Name": "名称", "Authorize": "认证", "Download": "下载", "Links": "链接",
    "Undocumented": "未定义",
    "Available values": "可选值", "Default value": "默认值", "Send empty value": "发送空值",
    "required": "必填"
  };
  var skip = {SCRIPT: 1, STYLE: 1, CODE: 1, PRE: 1, TEXTAREA: 1, INPUT: 1};
  var busy = false;
  function translate(root) {
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    var n;
    while ((n = w.nextNode())) {
      var p = n.parentNode;
      if (!p || skip[p.nodeName]) continue;
      var t = n.nodeValue.trim();
      if (Object.prototype.hasOwnProperty.call(dict, t)) {
        n.nodeValue = n.nodeValue.replace(t, dict[t]);
      }
    }
  }
  function run() {
    if (busy) return;
    busy = true;
    try { translate(document.body); } finally { busy = setTimeout(function () { busy = false; }, 30); }
  }
  window.addEventListener("load", function () {
    run();
    new MutationObserver(run).observe(document.body, {childList: true, subtree: true, characterData: true});
  });
})();
</script>"""


@app.get("/docs", include_in_schema=False)
def swagger_docs_zh():
    html = get_swagger_ui_html(
        openapi_url=app.openapi_url or "/openapi.json",
        title=app.title + " - 接口文档",
    ).body.decode()
    return HTMLResponse(html.replace("</body>", _SWAGGER_ZH_SCRIPT + "</body>"))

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


@app.get("/health", tags=["系统"], summary="健康检查", description="返回服务存活状态与当前进程内存占用（rss_mb）。")
def health():
    return {"ok": True, "app": settings.app_name, "rss_mb": round(_rss_mb(), 1)}
