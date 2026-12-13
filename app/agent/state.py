"""LangGraph 状态定义与流式事件桥接。"""
from __future__ import annotations

import asyncio
from typing import Any, TypedDict


class TravelAgentState(TypedDict, total=False):
    """旅游规划 Agent 的状态（可序列化，便于后续接入 checkpoint 持久化）。

    - messages: 对话历史（role/content）
    - travel_params: 目的地、出行时间、人数、预算、偏好、特殊需求
    - missing_fields / clarification: 信息不全时的追问上下文
    - revision_instruction: 多轮修改指令
    - map_context: 高德地图增强数据
    - plan_markdown / plan: 模型原始输出与结构化方案
    """

    session_id: str
    messages: list[dict[str, str]]
    travel_params: dict[str, Any]
    missing_fields: list[str]
    clarification: str
    reply: str  # 本轮给用户的自然语言回复（追问或方案摘要）
    revision_instruction: str
    map_context: dict[str, Any]
    plan_markdown: str
    plan: dict[str, Any] | None
    profile: dict[str, Any] | None  # 表单提交的完整信息
    param_changes: dict[str, Any]  # 相对上一轮的参数变化，用于反思对比
    mode: str  # chat | form | refine
    reflection: dict[str, Any] | None
    # ReAct 模式的本轮工具轨迹与调用统计（预取模式也会给出同名基线指标）
    tool_trace: list[dict[str, Any]]
    agent_metrics: dict[str, Any]
    status: str
    error: str | None


class NullEmitter:
    """无消费者的空事件发射器，供非流式接口复用同一套节点逻辑。"""

    async def emit(self, event: str, data: Any) -> None:
        return

    async def close(self) -> None:
        return


class StreamEmitter:
    """基于 asyncio.Queue 的 SSE 事件桥接。

    不把它放进 State：队列不可序列化，且 LangGraph 会复制状态。
    节点通过 RunnableConfig 拿到同一个 emitter 实例并发事件。
    """

    def __init__(self) -> None:
        self._queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def emit(self, event: str, data: Any) -> None:
        await self._queue.put({"event": event, "data": data})

    async def close(self) -> None:
        """发送结束哨兵，通知 SSE 生成器停止。"""
        await self._queue.put(None)

    def __aiter__(self) -> StreamEmitter:
        return self

    async def __anext__(self) -> dict[str, Any]:
        item = await self._queue.get()
        if item is None:
            raise StopAsyncIteration
        return item
