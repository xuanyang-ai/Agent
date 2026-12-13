"""对话缓存：相似提问复用、关键信息签名、强制刷新识别。

工具结果缓存见 tools.py::ToolCache；这里缓存的是**整轮结果**（方案原文 + 工具观测 +
参数签名），让重复 / 相似提问直接从记录生成回复，不再调用工具与模型。

- KEY_FIELDS：决定「要不要重新规划」的关键信息
- TOOL_FIELDS：其中真正影响工具结果的字段；其余字段（预算、人数、天数）变化无需重查
- FORCE_KEYWORDS：用户明确要求重新查询 / 重新生成时，清空缓存并走完整流程
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

KEY_FIELDS = (
    "destination", "start_date", "days", "travelers", "budget",
    "preferences", "special_requirements", "departure_city",
)
TOOL_FIELDS = ("destination", "start_date", "preferences", "departure_city")
FORCE_KEYWORDS = (
    "重新查询", "重新查", "重新生成", "重新规划", "重新来", "重新做", "重新搜索",
    "再查一次", "再查一遍", "刷新", "强制", "不用缓存", "清除缓存",
)


def signature(params: dict[str, Any]) -> dict[str, Any]:
    """关键信息归一成可比较、可哈希友好的字典。"""
    result: dict[str, Any] = {}
    for key in KEY_FIELDS:
        value = params.get(key)
        if isinstance(value, list):
            value = sorted(str(item).strip() for item in value)
        result[key] = str(value or "").strip()
    return result


def tool_signature(sig: dict[str, Any]) -> dict[str, Any]:
    return {key: sig.get(key, "") for key in TOOL_FIELDS}


def is_force_refresh(message: str) -> bool:
    return any(keyword in str(message or "") for keyword in FORCE_KEYWORDS)


@dataclass
class RoundRecord:
    """一轮完整结果，供相似提问直接复用。"""

    signature: dict[str, Any]
    params: dict[str, Any]
    context: dict[str, dict[str, Any]]
    arguments: dict[str, dict[str, Any]]  # 工具名 -> 入参，用于把缓存观测还原成标准 tool_calls 消息
    plan_markdown: str
    map_context: dict[str, Any]


class ConversationCache:
    """会话级记录（进程内单例，跨 HTTP 请求生效）。"""

    def __init__(self) -> None:
        self._records: dict[str, RoundRecord] = {}

    def get(self, session_id: str) -> RoundRecord | None:
        return self._records.get(session_id)

    def save(self, session_id: str, record: RoundRecord) -> None:
        self._records[session_id] = record

    def clear(self, session_id: str | None = None) -> None:
        if session_id is None:
            self._records.clear()
        else:
            self._records.pop(session_id, None)

    @property
    def size(self) -> int:
        return len(self._records)


conversation_cache = ConversationCache()
