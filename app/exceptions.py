"""自定义业务异常：由 app/main.py 的统一异常处理器转换为 JSON 响应。"""
from __future__ import annotations

from typing import Any


class AppException(Exception):
    """所有业务异常的基类。"""

    status_code: int = 500
    code: str = "internal_error"
    message: str = "服务内部错误"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        status_code: int | None = None,
        data: Any = None,
    ) -> None:
        self.message = message or self.message
        self.code = code or self.code
        self.status_code = status_code or self.status_code
        self.data = data
        super().__init__(self.message)


class BadRequestError(AppException):
    status_code = 400
    code = "bad_request"
    message = "请求参数错误"


class NotFoundError(AppException):
    status_code = 404
    code = "not_found"
    message = "资源不存在"


class BusinessValidationError(AppException):
    """业务校验失败（例如旅行信息不全），区别于 Pydantic 参数校验。"""

    status_code = 422
    code = "business_validation_failed"
    message = "业务信息不完整"


class LLMError(AppException):
    """LLM 调用失败，由 LangGraph Agent 抛出。"""

    status_code = 502
    code = "llm_error"
    message = "大模型服务调用失败"


class StorageError(AppException):
    """会话存储（SQLite / 内存）异常。"""

    status_code = 500
    code = "storage_error"
    message = "会话存储异常"
