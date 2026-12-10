"""统一日志配置：控制台输出，日志级别来自 .env 的 LOG_LEVEL。"""
from __future__ import annotations

import logging
from logging.config import dictConfig

from app.config import settings

_VALID_LEVELS = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"}
_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_state = {"configured": False}


def setup_logging(level: str | None = None) -> None:
    """初始化根日志器；可重复调用，但只会真正配置一次。"""
    if _state["configured"]:
        return

    resolved_level = (level or settings.LOG_LEVEL).upper()
    if resolved_level not in _VALID_LEVELS:
        resolved_level = "INFO"

    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "default": {"format": _LOG_FORMAT, "datefmt": _DATE_FORMAT},
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "default",
                    "stream": "ext://sys.stdout",
                },
            },
            "root": {"handlers": ["console"], "level": resolved_level},
            # 第三方库的 DEBUG/INFO 日志较嘈杂，仅保留 WARNING 及以上
            "loggers": {
                "httpx": {"level": "WARNING", "propagate": True},
                "httpx2": {"level": "WARNING", "propagate": True},
            },
        }
    )
    _state["configured"] = True


def get_logger(name: str) -> logging.Logger:
    """按模块名获取 logger。"""
    return logging.getLogger(name)
