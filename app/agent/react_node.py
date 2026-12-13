"""ReAct 生成节点：标准 function calling + 工具/对话缓存 + 增量生成。

消息形态（OpenAI 兼容）：
    system(行程规范 + ReAct 规范) + user(PARAMS_JSON)
    → assistant(Thought + tool_calls) → tool(Observation) → ... → chat_stream 生成行程 JSON

缓存决策：
    强制刷新关键词        → 清空工具/对话缓存，走完整 ReAct
    关键信息签名相同      → 命中对话缓存，直接复用上轮结果（0 工具 / 0 模型调用）
    仅预算等非工具字段变化 → 增量生成：复用工具观测，只重新生成方案（0 工具 / 1 次模型）
    工具依赖字段变化      → 完整 ReAct，ToolCache 按 key 只重查失效的工具
    AGENT_CACHE_MODE=full → 关闭两类缓存，每轮全量重跑（测试 demo 的对照基线）
"""
# 刻意不使用 `from __future__ import annotations`：
# LangGraph 会检查节点 config 参数标注是否为 RunnableConfig，字符串化会导致注入失效。
import json
import re
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.agent.cache import (
    RoundRecord,
    conversation_cache,
    is_force_refresh,
    signature,
    tool_signature,
)
from app.agent.nodes import _configurable, _emit_reply_chunks, _emitter, _llm, _parse_json_object
from app.agent.prompts import (
    ITINERARY_SYSTEM_PROMPT,
    REACT_SYSTEM_PROMPT,
    build_observation_summary,
    build_react_prompt,
)
from app.agent.state import TravelAgentState
from app.agent.tools import TOOL_DEFINITIONS, TOOL_LABELS, ToolExecutor, tool_cache
from app.config import settings
from app.exceptions import LLMError
from app.services.admin_store import admin_store
from app.services.amap_service import amap_service
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _system_messages() -> list[dict[str, Any]]:
    messages = [
        {"role": "system", "content": ITINERARY_SYSTEM_PROMPT},
        {"role": "system", "content": REACT_SYSTEM_PROMPT},
    ]
    try:
        custom = admin_store.active_prompt("itinerary")
    except Exception as exc:
        logger.warning("读取自定义 Prompt 模板失败 | error=%s", exc)
        custom = ""
    if custom:
        messages.append({"role": "system", "content": custom})
    return messages


def _map_context(context: dict[str, dict[str, Any]]) -> dict[str, Any]:
    weather = context.get("get_weather") or {}
    pois = context.get("search_pois") or {}
    return {
        "enabled": bool(weather.get("enabled") or pois.get("enabled")),
        "source": "amap",
        "city": weather.get("city", ""),
        "pois": pois.get("pois", []),
        "weather": weather,
    }


def _metrics(
    mode: str, executor: ToolExecutor, rounds: int, context_messages: int,
    context: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    reused = sorted((context or {}).keys()) if mode in ("incremental", "conversation_hit") else []
    return {
        "strategy": "react",
        "mode": mode,
        "tool_calls": executor.calls,
        "cache_hits": len(context or {}) if mode == "incremental" else executor.hits,
        "stale": executor.stale,
        "react_rounds": rounds,
        "llm_rounds": 0 if mode == "conversation_hit" else rounds + 1,
        "context_messages": context_messages,
        "tools": sorted((context or {}).keys()),
        "reused_tools": reused,
        "cache_enabled": settings.AGENT_CACHE_MODE.strip().lower() != "full",
    }


async def _react_loop(
    llm, emitter, executor: ToolExecutor, messages: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], int]:
    """Thought → Action → Observation 循环；返回观测上下文与实际轮次。"""
    context: dict[str, dict[str, Any]] = {}
    rounds = 0
    for round_index in range(1, max(1, settings.AGENT_MAX_TOOL_ROUNDS) + 1):
        rounds = round_index
        decision = await llm.chat_with_tools(messages, TOOL_DEFINITIONS, tool_choice="auto")
        thought = str(decision.get("content") or "")
        tool_calls = list(decision.get("tool_calls") or [])
        if thought:
            await emitter.emit("react_thought", {"round": round_index, "text": thought})
        if not tool_calls:
            break
        messages.append({
            "role": "assistant", "content": thought, "tool_calls": tool_calls,
            "reasoning_content": str(decision.get("reasoning_content") or ""),
        })
        await emitter.emit("status", {"message": f"第 {round_index} 轮思考：调用 {len(tool_calls)} 个工具"})
        for call in tool_calls:
            call_id = str(call.get("id") or f"call_{round_index}")
            function = call.get("function") or {}
            name = str(function.get("name") or "")
            raw = function.get("arguments") or "{}"
            try:
                arguments = json.loads(raw) if isinstance(raw, str) else dict(raw)
            except (json.JSONDecodeError, TypeError, ValueError):
                arguments = {}
            await emitter.emit("tool_call", {
                "round": round_index, "id": call_id, "name": name,
                "label": TOOL_LABELS.get(name, name), "arguments": arguments, "thought": thought,
            })
            result = await executor.execute(name, arguments)
            context[name] = result.payload
            messages.append({"role": "tool", "tool_call_id": call_id,
                             "content": json.dumps(result.payload, ensure_ascii=False, default=str)})
            await emitter.emit("tool_result", {
                "round": round_index, "id": call_id, "name": name,
                "label": TOOL_LABELS.get(name, name), "cache": result.cache, "summary": result.summary,
            })
            if name == "search_guides" and result.payload.get("entity_count"):
                guides = result.payload
                await emitter.emit("graph_context", {
                    "destination": guides.get("destination", ""),
                    "entity_count": guides.get("entity_count", 0),
                    "relation_count": guides.get("relation_count", 0),
                    "entities": guides.get("entities", [])[:6],
                    "relations": guides.get("relations", [])[:6],
                    "subway_lines": guides.get("subway_lines", [])[:6],
                    "sources": guides.get("sources", [])[:3],
                })
    else:
        await emitter.emit("status", {"message": "达到工具轮次上限，基于已有观测生成方案"})
    return context, rounds


async def _stream_plan(
    llm, emitter, messages: list[dict[str, Any]], params: dict[str, Any],
    fallback_markdown: str = "",
) -> str:
    """最后一次 LLM 调用：流式输出行程 JSON，同时推送原有 token / reply_delta 事件。

    真实模型偶尔对"只有汇总、没有观测消息"的上下文返回空内容；
    有上一轮记录时退回缓存方案，保证 SSE 仍能正常收尾。
    """
    destination = str(params.get("destination") or "目的地").strip()
    days = params.get("days") or 1
    await _emit_reply_chunks(
        emitter,
        f"好的，我正在为你编排 {destination} {days} 天的行程，逐日安排会陆续写在这里：\n",
        chunk_size=4,
    )
    chunks: list[str] = []
    seen: set[str] = set()
    async for delta in llm.chat_stream(messages):
        chunks.append(str(delta))
        await emitter.emit("token", {"delta": delta})
        for name in re.findall(r'"name"\s*:\s*"([^"]{1,40})"', "".join(chunks)):
            if name in seen or len(seen) >= 12:
                continue
            seen.add(name)
            await emitter.emit("reply_delta", {"delta": f"· {name}\n"})
    raw_text = "".join(chunks).strip()
    if not _parse_json_object(raw_text):
        # thinking 模型可能只输出推理内容，或流式 JSON 被截断；
        # 在生成节点就用一次非流式补生成 / 缓存方案兜住，避免 format_output 再付一次 LLM 修复。
        try:
            repaired = await llm.chat([
                *messages,
                {"role": "system", "content": "请直接输出完整行程 JSON，不要展开思考过程、不要再调用工具。"},
            ])
        except Exception as exc:
            logger.warning("流式行程 JSON 不完整，补生成失败 | error=%s", exc)
            repaired = ""
        candidate = str(repaired or "").strip()
        if _parse_json_object(candidate):
            raw_text = candidate
            await emitter.emit("token", {"delta": raw_text})
        elif _parse_json_object(fallback_markdown):
            await emitter.emit("status", {"message": "模型本次未返回完整方案，复用缓存中的上一版方案"})
            return fallback_markdown
    if not raw_text:
        raise LLMError("模型未返回任何行程内容")
    return raw_text


async def react_generate_itinerary(
    state: TravelAgentState, config: RunnableConfig | None = None
) -> dict[str, Any]:
    """节点 3：按缓存决策选择复用 / 增量生成 / 完整 ReAct。"""
    emitter = _emitter(config)
    llm = _llm(config)
    params = state.get("travel_params") or {}
    session_id = str(state.get("session_id") or "")
    executor: ToolExecutor = _configurable(config).get("tool_executor") or ToolExecutor(amap=amap_service)
    caching = settings.AGENT_CACHE_MODE.strip().lower() != "full"
    message = next(
        (str(item.get("content", "")) for item in reversed(state.get("messages") or [])
         if item.get("role") == "user"),
        "",
    )
    force = is_force_refresh(message)
    if caching and force:
        tool_cache.invalidate()
        conversation_cache.clear(session_id)
        await emitter.emit("status", {"message": "已按你的要求重新查询，缓存已清空"})

    record = conversation_cache.get(session_id) if caching and not force else None
    sig = signature(params)
    messages: list[dict[str, Any]] = [
        *_system_messages(),
        {"role": "user", "content": build_react_prompt(
            params, state.get("plan"), state.get("revision_instruction") or ""
        )},
    ]

    # 重复 / 相似提问：直接从缓存和记录生成回复，不调用工具与模型
    if record and sig == record.signature:
        metrics = _metrics("conversation_hit", executor, 0, len(messages), record.context)
        for name, payload in record.context.items():
            await emitter.emit("tool_result", {
                "round": 0, "id": f"cache_{name}", "name": name,
                "label": TOOL_LABELS.get(name, name), "cache": "hit",
                "summary": ToolExecutor.summarize(name, payload),
            })
        await emitter.emit("agent_metrics", metrics)
        await emitter.emit("status", {"message": "关键信息未变化，直接复用上一轮结果"})
        return {
            "plan_markdown": record.plan_markdown,
            "map_context": record.map_context,
            "status": "generating",
            "agent_metrics": metrics,
            "tool_trace": [],
        }

    fallback = ""
    cached_arguments: dict[str, dict[str, Any]] = {}
    if record and tool_signature(sig) == tool_signature(record.signature):
        # 只改了预算/人数/天数等不影响工具结果的字段：复用观测，仅重新生成方案
        context = dict(record.context)
        cached_arguments = dict(record.arguments)
        mode, rounds = "incremental", 0
        # 关键：把缓存观测还原成标准 function calling 消息，模型才知道工具已执行完、
        # 现在应输出行程 JSON，而不是继续请求工具或返回空内容
        messages.append({
            "role": "assistant", "content": "复用已缓存的工具观测",
            "reasoning_content": "",
            "tool_calls": [
                {"id": f"cache_{name}", "type": "function",
                 "function": {"name": name, "arguments": json.dumps(
                     cached_arguments.get(name, {}), ensure_ascii=False)}}
                for name in context
            ],
        })
        for name, payload in context.items():
            messages.append({
                "role": "tool", "tool_call_id": f"cache_{name}",
                "content": json.dumps(payload, ensure_ascii=False, default=str),
            })
            await emitter.emit("tool_result", {
                "round": 0, "id": f"cache_{name}", "name": name,
                "label": TOOL_LABELS.get(name, name), "cache": "hit",
                "summary": ToolExecutor.summarize(name, payload),
            })
        fallback = record.plan_markdown
        await emitter.emit("status", {"message": "仅关键信息变化，复用工具结果增量生成"})
    else:
        mode = "cache" if caching else "full"
        context, rounds = await _react_loop(llm, emitter, executor, messages)
        cached_arguments = {item["name"]: item["arguments"] for item in executor.trace}

    messages.append({"role": "system", "content": build_observation_summary(context)})
    raw_text = await _stream_plan(llm, emitter, messages, params, fallback)
    metrics = _metrics(mode, executor, rounds, len(messages), context)
    await emitter.emit("agent_metrics", metrics)
    map_context = _map_context(context)
    if caching:
        conversation_cache.save(session_id, RoundRecord(
            signature=sig, params=dict(params), context=context,
            arguments=cached_arguments, plan_markdown=raw_text, map_context=map_context,
        ))
    return {
        "plan_markdown": raw_text,
        "map_context": map_context,
        "status": "generating",
        "agent_metrics": metrics,
        "tool_trace": executor.trace,
    }
