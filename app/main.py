"""FastAPI 入口：应用工厂、CORS、访问日志、限流与可选鉴权、统一异常处理。

启动方式（项目根目录 AI_Program 下）：
    D:\\conda\\envs\\ai\\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
或：在 PyCharm 中右键运行本文件（底部有 __main__ 启动块）。
"""
from __future__ import annotations

import asyncio
import secrets
import sys
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

# 兼容「PyCharm 直接右键运行 app/main.py」：把项目根目录加入模块搜索路径
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.v1 import api_router, health_payload
from app.config import settings
from app.exceptions import AppException
from app.services import graph_service
from app.services.admin_store import admin_store
from app.utils.logger import get_logger, setup_logging

logger = get_logger("app")


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    """应用生命周期钩子：配置自检、启停日志。"""
    if not settings.llm_configured:
        logger.warning("LLM 配置不完整，行程生成接口会返回 502，请检查 .env")
    if not settings.AMAP_WEB_API_KEY:
        logger.info("高德地图 Key 未配置，工作台使用内置目的地知识库")
    if getattr(admin_store, "_needs_graph_rebuild", False):
        rebuilt = graph_service.rebuild_all()
        logger.info("攻略图谱实体体系已升级，重建 %d 篇文档图谱", rebuilt)
    logger.info(
        "服务启动 | app=%s | env=%s | backend=%s | model=%s | auth=%s",
        settings.APP_NAME,
        settings.APP_ENV,
        settings.SESSION_BACKEND,
        settings.llm_display_name,
        "on" if settings.auth_required else "off",
    )
    yield
    logger.info("服务关闭 | app=%s", fastapi_app.title)


class RequestContextMiddleware:
    """纯 ASGI 中间件：注入 request_id、记录访问日志、回写 X-Request-ID。"""

    def __init__(self, asgi_app: ASGIApp) -> None:
        self.app = asgi_app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        start_time = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            logger.exception(
                "请求处理异常 | %s %s | request_id=%s",
                request.method,
                request.url.path,
                request_id,
            )
            raise
        finally:
            duration_ms = (time.perf_counter() - start_time) * 1000
            logger.info(
                "%s %s -> %s | %.2fms | request_id=%s",
                request.method,
                request.url.path,
                status_code,
                duration_ms,
                request_id,
            )


class ApiGuardMiddleware:
    """接口防护：可选 Bearer Token 鉴权 + 单 IP 每分钟滑动窗口限流。

    放在 CORS 内层，保证 401 / 429 响应同样带上跨域头；OPTIONS 预检直接放行。
    """

    def __init__(self, asgi_app: ASGIApp) -> None:
        self.app = asgi_app
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    @staticmethod
    def _extract_token(request: Request) -> str:
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            return authorization[7:].strip()
        return request.headers.get("x-api-token", "").strip()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        path = scope.get("path", "")
        is_api = path.startswith(settings.API_V1_PREFIX)

        if (
            settings.auth_required
            and is_api
            and not path.endswith("/health")
            and request.method != "OPTIONS"
        ):
            token = self._extract_token(request)
            if not secrets.compare_digest(token, settings.API_AUTH_TOKEN.strip()):
                response = _error_response(
                    request, 401, "unauthorized", "接口鉴权失败，请检查 API Token"
                )
                await response(scope, receive, send)
                return

        limit = settings.RATE_LIMIT_PER_MINUTE
        if limit > 0 and is_api and request.method != "OPTIONS":
            client_address = request.client
            client = client_address.host if client_address is not None else "unknown"
            now = time.monotonic()
            async with self._lock:
                hits = self._hits[client]
                while hits and now - hits[0] >= 60:
                    hits.popleft()
                exceeded = len(hits) >= limit
                if not exceeded:
                    hits.append(now)
            if exceeded:
                response = _error_response(
                    request, 429, "rate_limited", "请求过于频繁，请稍后再试"
                )
                await response(scope, receive, send)
                return

        await self.app(scope, receive, send)


def _error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    data: Any = None,
) -> JSONResponse:
    """统一错误响应结构，方便前端按 code 做处理。"""
    content = {
        "code": code,
        "message": message,
        "data": data,
        "request_id": getattr(request.state, "request_id", None),
    }
    return JSONResponse(status_code=status_code, content=jsonable_encoder(content))


async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """业务异常：保留业务码和可读提示。"""
    logger.warning(
        "业务异常 | code=%s | message=%s | request_id=%s",
        exc.code,
        exc.message,
        getattr(request.state, "request_id", None),
    )
    return _error_response(request, exc.status_code, exc.code, exc.message, exc.data)


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Pydantic 请求参数校验失败，返回具体字段错误。"""
    errors = jsonable_encoder(exc.errors())
    logger.warning("参数校验失败 | errors=%s", errors)
    return _error_response(
        request, 422, "validation_error", "请求参数校验失败", {"errors": errors}
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """框架级 HTTP 异常（如 404）也统一成 JSON。"""
    code = "http_error" if exc.status_code >= 500 else "request_error"
    return _error_response(request, exc.status_code, code, str(exc.detail))


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """兜底异常：记录完整堆栈，生产环境不向前端泄漏内部细节。"""
    logger.exception(
        "未捕获异常 | %s %s | request_id=%s",
        request.method,
        request.url.path,
        getattr(request.state, "request_id", None),
    )
    message = str(exc) if settings.DEBUG else "服务内部错误，请稍后重试"
    return _error_response(request, 500, "internal_error", message)


def create_app() -> FastAPI:
    """应用工厂，便于单元测试、多环境配置与多 worker 部署。"""
    setup_logging()

    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "智游Agent助手后端：三栏工作台、LangGraph 四节点行程 Agent、"
            "SSE 流式输出、SQLite 会话持久化与目的地简报服务。"
        ),
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
        openapi_tags=[
            {"name": "system", "description": "健康检查、模型与运行时信息"},
            {"name": "travel", "description": "任务列表、对话、方案、历史与工作台"},
        ],
    )

    # 注册顺序：最后注册的最外层。RequestContext 最外（记录全部请求并注入 request_id），
    # CORS 居中（为 401/429/业务响应补跨域头），ApiGuard 最内（只处理业务请求）。
    application.add_middleware(ApiGuardMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    application.add_middleware(RequestContextMiddleware)

    application.add_exception_handler(AppException, app_exception_handler)
    application.add_exception_handler(RequestValidationError, validation_exception_handler)
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    application.add_exception_handler(Exception, unhandled_exception_handler)

    @application.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        """根路径：给出文档与健康检查入口，方便前端对接。"""
        return {
            "name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs": "/docs",
            "health": "/health",
            "api_v1_health": f"{settings.API_V1_PREFIX}/health",
            "api_v1_meta": f"{settings.API_V1_PREFIX}/travel/meta",
        }

    @application.get("/health", tags=["system"], summary="基础健康检查")
    async def health_check() -> dict[str, str]:
        return health_payload()

    application.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return application


app = create_app()


if __name__ == "__main__":
    # PyCharm 右键运行本文件即可启动；命令行热重载请使用 -m uvicorn app.main:app --reload
    uvicorn.run(
        app,
        host=settings.HOST,
        port=settings.PORT,
        log_level=settings.LOG_LEVEL.lower(),
    )
