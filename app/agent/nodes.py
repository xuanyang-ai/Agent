"""LangGraph 四个流程节点：收集信息 → 校验补全 → 行程生成 → 方案整理输出。"""
import asyncio
import json
import re
from typing import Any

from langchain_core.runnables import RunnableConfig
from pydantic import ValidationError

from app.agent.prompts import (
    CLARIFICATION_SYSTEM_PROMPT,
    EXTRA_INFO_FIELDS,
    EXTRA_INFO_LABELS,
    EXTRACTION_SYSTEM_PROMPT,
    ITINERARY_SYSTEM_PROMPT,
    REFLECTION_SYSTEM_PROMPT,
    REPAIR_SYSTEM_PROMPT,
    REQUIRED_FIELD_LABELS,
    build_clarification,
    build_clarification_prompt,
    build_extraction_prompt,
    build_itinerary_prompt,
    build_plan_reply,
    build_reflection_prompt,
)
from app.agent.state import NullEmitter, TravelAgentState
from app.config import settings
from app.exceptions import LLMError
from app.schemas.travel import TravelPlan
from app.services import graph_service
from app.services.admin_store import admin_store
from app.services.amap_service import AmapService, amap_service
from app.services.llm_service import LLMService, llm_service
from app.services.transport_tool import transport_tool
from app.utils.logger import get_logger

logger = get_logger(__name__)

_EMPTY_VALUES = (None, "", [], {}, 0, "0", "未知")
_REVISION_KEYWORDS = ("修改", "调整", "换成", "换", "去掉", "增加", "改成")


def _configurable(config: RunnableConfig | None) -> dict[str, Any]:
    if not config:
        return {}
    return dict(config.get("configurable") or {})


def _emitter(config: RunnableConfig | None):
    return _configurable(config).get("emitter") or NullEmitter()


def _llm(config: RunnableConfig | None) -> LLMService:
    return _configurable(config).get("llm") or llm_service


def _amap(config: RunnableConfig | None) -> AmapService:
    return _configurable(config).get("amap") or amap_service


def _to_number(value: Any, default: float = 0) -> float:
    """从 3 / "3 天" / "约 300 元" 等真实 LLM 输出中提取数值。"""
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"\d+(?:\.\d+)?", str(value or ""))
    return float(match.group(0)) if match else default


def _to_int(value: Any, default: int = 0) -> int:
    return int(_to_number(value, default))


def _to_float(value: Any, default: float = 0) -> float:
    return _to_number(value, default)


def _as_str(value: Any, default: str = "") -> str:
    return str(value).strip() if value is not None else default


def _to_str_list(value: Any) -> list[str]:
    """兼容模型返回数组、逗号分隔字符串或单个值。"""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [
            part.strip() for part in re.split(r"[、,，/|;；]+", value) if part.strip()
        ]
    return [str(value).strip()]


def _latest_user_message(messages: list[dict[str, str]]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            return str(message.get("content", ""))
    return ""


async def _emit_reply_chunks(
    emitter, text: str, chunk_size: int = 3, *, reset: bool = False
) -> None:
    """把一段文本拆成小片段推送，让前端可以逐字流式渲染回复。

    reset=True 用于最终回复：前端先清掉生成过程中的草稿，再逐字显示正式答复。
    """
    for index in range(0, len(text), chunk_size):
        payload: dict[str, Any] = {"delta": text[index : index + chunk_size]}
        if reset and index == 0:
            payload["reset"] = True
        await emitter.emit("reply_delta", payload)
        # 节奏由 SSE 层统一节流；这里只让出事件循环，避免独占
        await asyncio.sleep(0)


def _parse_json_object(text: str) -> dict[str, Any]:
    """容忍 Markdown 代码块、解释文字、尾随逗号与输出截断，提取 JSON 对象。"""
    if not text:
        return {}
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    if start < 0:
        return {}
    candidate = re.sub(r",\s*([}\]])", r"\1", cleaned[start:])

    # 1) raw_decode 从第一个 { 解析完整对象，忽略其后可能附带的解释文字
    try:
        value, _ = json.JSONDecoder().raw_decode(candidate)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass

    # 2) 截到最后一个 } 再整体解析，兼容 JSON 后面有多余文本
    end = candidate.rfind("}")
    if end > 0:
        try:
            value = json.loads(candidate[: end + 1])
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass

    # 3) 输出被 max_tokens 截断时括号未闭合，补齐后尽力解析
    open_braces = candidate.count("{") - candidate.count("}")
    open_brackets = candidate.count("[") - candidate.count("]")
    if open_braces > 0 or open_brackets > 0:
        patched = (
            candidate
            + "]" * max(open_brackets, 0)
            + "}" * max(open_braces, 0)
        )
        patched = re.sub(r",\s*([}\]])", r"\1", patched)
        try:
            value = json.loads(patched)
            if isinstance(value, dict):
                logger.warning("行程 JSON 曾被截断，已补齐括号后解析")
                return value
        except json.JSONDecodeError:
            pass
    return {}


def _normalize_params(params: dict[str, Any]) -> dict[str, Any]:
    """统一旅行参数类型，避免 LLM 返回「3 天」这类文本导致必填项误判。"""
    result = dict(params)
    result["days"] = _to_int(result.get("days"))
    result["travelers"] = _to_int(result.get("travelers"))
    result["preferences"] = _to_str_list(result.get("preferences"))
    for key in ("destination", "start_date", "budget", "special_requirements"):
        result[key] = _as_str(result.get(key))
    return result


_ITEM_TYPE_ALIASES: dict[str, str] = {
    "景点": "attraction",
    "景区": "attraction",
    "餐饮": "meal",
    "餐厅": "meal",
    "美食": "meal",
    "交通": "transport",
    "出行": "transport",
    "注意": "note",
    "注意事项": "note",
    "备注": "note",
}
_VALID_ITEM_TYPES = {"attraction", "meal", "transport", "note"}
_ALLOWED_PARAM_KEYS = set(REQUIRED_FIELD_LABELS) | {
    "special_requirements",
    "revision_instruction",
}


def _coerce_plan_data(
    data: dict[str, Any], params: dict[str, Any], map_context: dict[str, Any]
) -> dict[str, Any]:
    """把真实 LLM 的自由格式输出清洗成严格符合 TravelPlan 的结构。"""
    result = dict(data)
    if isinstance(result.get("days"), list):
        result["days_plan"] = result.pop("days")

    for key in (
        "title",
        "destination",
        "start_date",
        "budget",
        "currency",
        "special_requirements",
        "transport_summary",
    ):
        result[key] = _as_str(result.get(key))
    for key in ("destination", "start_date", "budget", "special_requirements"):
        if not result[key]:
            result[key] = _as_str(params.get(key))
    if not result["title"]:
        result["title"] = f"{result['destination'] or '目的地'}行程"
    if not result["currency"]:
        result["currency"] = "CNY"

    result["travelers"] = _to_int(
        result.get("travelers"), _to_int(params.get("travelers"), 1)
    )
    result["preferences"] = _to_str_list(
        result.get("preferences") or params.get("preferences")
    )
    result["notes"] = _to_str_list(result.get("notes"))
    if not isinstance(result.get("map_context"), dict):
        result["map_context"] = map_context if isinstance(map_context, dict) else {}

    raw_days_plan = result.get("days_plan")
    if isinstance(raw_days_plan, dict):
        raw_days_plan = list(raw_days_plan.values())
    if not isinstance(raw_days_plan, list):
        raw_days_plan = []

    days_plan: list[dict[str, Any]] = []
    daily_total = 0.0
    for index, raw_day in enumerate(raw_days_plan, start=1):
        if not isinstance(raw_day, dict):
            continue
        raw_items = raw_day.get("items") or []
        if isinstance(raw_items, dict):
            raw_items = list(raw_items.values())
        if not isinstance(raw_items, list):
            raw_items = []

        items: list[dict[str, Any]] = []
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            raw_type = _as_str(raw_item.get("type"), "attraction")
            item_type = _ITEM_TYPE_ALIASES.get(raw_type, raw_type.lower())
            if item_type not in _VALID_ITEM_TYPES:
                item_type = "attraction"
            items.append(
                {
                    "type": item_type,
                    "time": _as_str(raw_item.get("time")),
                    "name": _as_str(raw_item.get("name"), "待定") or "待定",
                    "description": _as_str(raw_item.get("description")),
                    "address": _as_str(raw_item.get("address")),
                    "estimated_cost": _to_float(raw_item.get("estimated_cost")),
                    "tips": _as_str(raw_item.get("tips")),
                }
            )

        daily_cost = _to_float(raw_day.get("daily_estimated_cost"))
        if daily_cost == 0:
            daily_cost = sum(item["estimated_cost"] for item in items)
        daily_total += daily_cost
        days_plan.append(
            {
                "day": _to_int(raw_day.get("day"), index),
                "date": _as_str(raw_day.get("date")),
                "theme": _as_str(raw_day.get("theme")),
                "items": items,
                "daily_estimated_cost": daily_cost,
            }
        )

    result["days_plan"] = days_plan
    result["days"] = len(days_plan) or max(
        _to_int(result.get("days"), _to_int(params.get("days"), 1)), 1
    )
    result["total_estimated_cost"] = (
        _to_float(result.get("total_estimated_cost")) or daily_total
    )
    return result


_SHORT_FIELD_LABELS = {
    "destination": "目的地",
    "start_date": "出发日期",
    "days": "出行天数",
    "travelers": "出行人数",
    "budget": "预算",
    "preferences": "偏好",
    "extra_info": "补充信息",
}


def _describe_changes(changes: dict[str, Any], extra_notes: str = "") -> str:
    """把参数差异转成自然语言修改指令，注入行程生成提示词。"""
    labels = _SHORT_FIELD_LABELS
    parts = []
    for key, item in (changes or {}).items():
        if not isinstance(item, dict):
            continue
        parts.append(
            f"{labels.get(key, key)}由 {item.get('from', '未填')} 改为 {item.get('to', '未填')}"
        )
    if extra_notes.strip():
        parts.append(f"额外补充：{extra_notes.strip()}")
    return "；".join(parts)


def _plan_brief(plan: dict[str, Any]) -> dict[str, Any]:
    """方案摘要，用于前端对比卡与反思上下文。"""
    items = [
        item
        for day in (plan.get("days_plan") or [])
        if isinstance(day, dict)
        for item in (day.get("items") or [])
        if isinstance(item, dict)
    ]
    return {
        "title": str(plan.get("title") or "旅行行程"),
        "days": len(plan.get("days_plan") or []) or int(plan.get("days") or 0),
        "total_estimated_cost": _to_float(plan.get("total_estimated_cost")),
        "currency": str(plan.get("currency") or "CNY"),
        "item_count": len(items),
        "highlights": [
            str(item.get("name"))
            for item in items[:3]
            if str(item.get("name") or "").strip()
        ],
    }


async def _reflect_on_plans(
    config: RunnableConfig | None,
    previous: dict[str, Any],
    current: dict[str, Any],
    changes: dict[str, Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    """反思旧版与新版方案：LLM 评审 + 预算规则兜底，得到最优方案结论。"""
    fallback_reason = "已按最新信息重新规划，预算与逐日安排重新核算。"
    winner = "new"
    reason = fallback_reason
    improvements: list[str] = []
    tradeoffs: list[str] = []
    advice: list[str] = []
    try:
        raw = await _llm(config).chat(
            [
                {"role": "system", "content": REFLECTION_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": build_reflection_prompt(
                        previous, current, changes, params
                    ),
                },
            ]
        )
        data = _parse_json_object(raw)
        if data:
            candidate = str(data.get("winner") or "new").lower()
            if candidate in ("new", "previous"):
                winner = candidate
            reason = _as_str(data.get("reason"))[:120] or fallback_reason
            improvements = _to_str_list(data.get("improvements"))[:3]
            tradeoffs = _to_str_list(data.get("tradeoffs"))[:3]
            advice = _to_str_list(data.get("advice"))[:2]
    except Exception as exc:
        logger.warning("方案反思评审失败，使用规则择优 | error=%s", exc)

    described = _describe_changes(changes)
    if not improvements and described:
        improvements = [described]
    if not improvements:
        improvements = ["按最新信息重新核算了逐日安排"]

    budget = _to_number(params.get("budget"))
    old_total = _to_float(previous.get("total_estimated_cost"))
    new_total = _to_float(current.get("total_estimated_cost"))
    if budget > 0:
        if new_total > budget and old_total <= budget:
            winner = "previous"
            reason = f"新方案预估 {new_total:g} 超出预算 {budget:g}，保留上一版更稳妥。"
            tradeoffs = [f"新方案预估花费 {new_total:g} 已超出预算"] + tradeoffs[:2]
        elif new_total <= budget < old_total:
            winner = "new"
            reason = f"新方案预估 {new_total:g} 已回到预算 {budget:g} 内，采用新版。"

    return {
        "winner": winner,
        "reason": reason,
        "improvements": improvements,
        "tradeoffs": tradeoffs,
        "advice": advice,
        "changes": [
            {
                "field": _SHORT_FIELD_LABELS.get(key, key),
                "from": str(item.get("from", "")),
                "to": str(item.get("to", "")),
            }
            for key, item in (changes or {}).items()
            if isinstance(item, dict)
        ],
        "previous": _plan_brief(previous),
        "current": _plan_brief(current),
        "budget": _as_str(params.get("budget")),
        "previous_total": old_total,
        "current_total": new_total,
    }


async def collect_info(
    state: TravelAgentState, config: RunnableConfig | None = None
) -> dict[str, Any]:
    """节点 1：从对话中抽取 / 更新旅行参数，识别多轮修改意图。"""
    emitter = _emitter(config)
    messages = list(state.get("messages") or [])
    current_message = _latest_user_message(messages)
    params = _normalize_params(state.get("travel_params") or {})

    profile = state.get("profile")
    if isinstance(profile, dict) and profile:
        # 表单提交：直接使用用户逐项填写的信息，不再让模型二次猜测
        incoming = {
            key: value
            for key, value in profile.items()
            if key in _ALLOWED_PARAM_KEYS and value not in _EMPTY_VALUES
        }
        merged = dict(params)
        merged.update(incoming)
        params = _normalize_params(merged)
        # 只有用户真正填写的额外信息才纳入思考，空字段直接忽略
        extra_parts: list[str] = []
        notes = str(profile.get("extra_notes") or "").strip()
        if notes:
            extra_parts.append(notes)
        for key, label in EXTRA_INFO_LABELS.items():
            value = str((profile.get("extra_info") or {}).get(key) or "").strip()
            if value:
                extra_parts.append(f"{label}：{value}")
        extra = "；".join(extra_parts)
        if extra:
            params["special_requirements"] = extra
        revision = _describe_changes(state.get("param_changes") or {}, extra)
        if state.get("mode") == "refine" and not revision:
            revision = "用户更新了行程信息，请重新规划并与上一版对比择优"
    else:
        prompt = build_extraction_prompt(messages[:-1], current_message, params)
        raw = await _llm(config).chat(
            [
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ]
        )
        extracted = _parse_json_object(raw)
        if not extracted:
            logger.warning("参数抽取结果不是合法 JSON，尝试修复 | raw=%s", raw[:120])
            repaired = await _llm(config).chat(
                [
                    {"role": "system", "content": REPAIR_SYSTEM_PROMPT},
                    {"role": "user", "content": raw},
                ]
            )
            extracted = _parse_json_object(repaired)
        for key, value in extracted.items():
            if key not in _ALLOWED_PARAM_KEYS or value in _EMPTY_VALUES:
                continue
            params[key] = value
        params = _normalize_params(params)

        revision = str(params.pop("revision_instruction", "") or "").strip()
        if state.get("plan") and not revision and any(
            keyword in current_message for keyword in _REVISION_KEYWORDS
        ):
            revision = current_message

    await emitter.emit("status", {"node": "collect_info", "message": "已解析本轮旅行信息"})

    # 目的地一旦确定，通知前端加载右侧 Agent 工作台
    destination = str(params.get("destination") or "").strip()
    if destination:
        await emitter.emit(
            "destination",
            {"destination": destination, "travel_params": params},
        )

    return {
        "travel_params": params,
        "revision_instruction": revision,
        "status": "collecting",
    }


def _clean_clarification(raw: str) -> str:
    """清洗 LLM 追问输出：去掉引号、前缀、换行，异常内容返回空串以降级。"""
    text = (raw or "").strip().strip('"').strip("'").strip()
    text = re.sub(r"^(追问|回复|助手|AI)[:：]\s*", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text or len(text) > 120:
        return ""
    if "{" in text and "}" in text:
        return ""
    return text


async def _build_natural_clarification(
    config: RunnableConfig | None,
    missing_fields: list[str],
    params: dict[str, Any],
    current_message: str,
) -> str:
    """用 LLM 生成口语化追问；失败或输出异常时退回本地模板。"""
    fallback = build_clarification(missing_fields, params, current_message)
    try:
        raw = await _llm(config).chat(
            [
                {"role": "system", "content": CLARIFICATION_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": build_clarification_prompt(
                        missing_fields, params, current_message
                    ),
                },
            ]
        )
        text = _clean_clarification(raw)
        if text:
            return text
    except Exception as exc:
        logger.warning("自然追问生成失败，使用降级模板 | error=%s", exc)
    return fallback


async def validate_and_complete(
    state: TravelAgentState, config: RunnableConfig | None = None
) -> dict[str, Any]:
    """节点 2：信息不全时主动追问并结束本轮，不生成方案。"""
    emitter = _emitter(config)
    params = state.get("travel_params") or {}
    missing_fields = [field for field in REQUIRED_FIELD_LABELS if not params.get(field)]

    if missing_fields:
        current_message = _latest_user_message(state.get("messages") or [])
        clarification = await _build_natural_clarification(
            config, missing_fields, params, current_message
        )
        await _emit_reply_chunks(emitter, clarification)
        await emitter.emit(
            "clarification",
            {"message": clarification, "missing_fields": missing_fields},
        )
        await emitter.emit(
            "status",
            {"node": "validate_and_complete", "message": "信息不全，等待用户补充"},
        )
        logger.info("信息不全，主动追问 | missing=%s", missing_fields)
        return {
            "missing_fields": missing_fields,
            "clarification": clarification,
            "reply": clarification,
            "status": "clarifying",
        }

    await emitter.emit(
        "status",
        {"node": "validate_and_complete", "message": "信息完整，开始生成行程"},
    )
    return {"missing_fields": [], "clarification": "", "status": "validated"}


async def generate_itinerary(
    state: TravelAgentState, config: RunnableConfig | None = None
) -> dict[str, Any]:
    """节点 3：先取高德地图上下文，再流式调用 LLM 生成多天行程。"""
    emitter = _emitter(config)
    params = state.get("travel_params") or {}

    await emitter.emit(
        "status", {"node": "generate_itinerary", "message": "正在查询高德地图数据"}
    )
    map_context = await _amap(config).enrich(params)
    await emitter.emit(
        "status",
        {
            "node": "generate_itinerary",
            "message": (
                "地图数据已就绪，开始生成行程"
                if map_context.get("enabled")
                else "未启用高德地图增强，直接生成行程"
            ),
            "amap_enabled": bool(map_context.get("enabled")),
        },
    )

    # GraphRAG：规划前先检索攻略知识图谱中的实体关系（含地铁换乘），再交给模型
    graph_ctx: dict[str, Any] = (
        graph_service.travel_context(str(params.get("destination") or ""), params)
        if settings.GRAPH_RAG_ENABLED
        else {}
    )
    if graph_ctx.get("entity_count"):
        await emitter.emit(
            "status",
            {
                "node": "generate_itinerary",
                "message": (
                    f"已检索攻略知识图谱：{graph_ctx['entity_count']} 个实体 / "
                    f"{graph_ctx['relation_count']} 条关系，用于景点串联与地铁换乘"
                ),
            },
        )
        await emitter.emit(
            "graph_context",
            {
                "destination": graph_ctx.get("destination", ""),
                "entity_count": graph_ctx.get("entity_count", 0),
                "relation_count": graph_ctx.get("relation_count", 0),
                "entities": graph_ctx.get("entities", [])[:6],
                "relations": graph_ctx.get("relations", [])[:6],
                "subway_lines": graph_ctx.get("subway_lines", [])[:6],
                "sources": graph_ctx.get("sources", [])[:3],
            },
        )

    # 模型管理里用户编写并启用的 Prompt 模板，作为额外 system 指令传给 Agent
    try:
        custom_prompt = admin_store.active_prompt("itinerary")
    except Exception as exc:
        logger.warning("读取自定义 Prompt 模板失败 | error=%s", exc)
        custom_prompt = ""
    system_messages = [{"role": "system", "content": ITINERARY_SYSTEM_PROMPT}]
    if custom_prompt:
        system_messages.append({"role": "system", "content": custom_prompt})
        await emitter.emit(
            "status",
            {"node": "generate_itinerary", "message": "已应用自定义 Prompt 模板"},
        )

    # Agent 交通工具：仅在启用并配置授权接口时查询真实班次，绝不生成虚构车次
    transport_ctx: dict[str, Any] = {"enabled": False, "trains": []}
    if transport_tool.configured():
        transport_ctx = await transport_tool.query(
            str(params.get("departure_city") or params.get("origin") or ""),
            str(params.get("destination") or ""),
            str(params.get("start_date") or ""),
        )
        if transport_ctx.get("trains"):
            await emitter.emit(
                "status",
                {
                    "node": "generate_itinerary",
                    "message": (
                        f"已从授权交通接口查询到 {len(transport_ctx['trains'])} 条真实班次"
                    ),
                },
            )

    messages = [
        *system_messages,
        {
            "role": "user",
            "content": build_itinerary_prompt(
                params,
                map_context,
                state.get("plan"),
                state.get("revision_instruction") or "",
                graph_ctx,
                transport_ctx,
            ),
        },
    ]

    destination = str(params.get("destination") or "目的地").strip()
    days = params.get("days") or 1
    await _emit_reply_chunks(
        emitter,
        f"好的，我正在为你编排 {destination} {days} 天的行程，逐日安排会陆续写在这里：\n",
        chunk_size=4,
    )

    chunks: list[str] = []
    seen_names: set[str] = set()
    async for delta in _llm(config).chat_stream(messages):
        chunks.append(str(delta))
        await emitter.emit("token", {"delta": delta})
        # 行程 JSON 里的 name 一旦写完整，就实时推送成可读的回复增量
        streamed = "".join(chunks)
        for name in re.findall(r'"name"\s*:\s*"([^"]{1,40})"', streamed):
            if name in seen_names or len(seen_names) >= 12:
                continue
            seen_names.add(name)
            await emitter.emit("reply_delta", {"delta": f"· {name}\n"})

    raw_text = "".join(chunks).strip()
    if not raw_text:
        raise LLMError("模型未返回任何行程内容")
    return {
        "plan_markdown": raw_text,
        "map_context": map_context,
        "status": "generating",
    }


async def format_output(
    state: TravelAgentState, config: RunnableConfig | None = None
) -> dict[str, Any]:
    """节点 4：把模型输出整理成结构化 JSON，供前端渲染。"""
    emitter = _emitter(config)
    raw_text = state.get("plan_markdown") or ""
    data = _parse_json_object(raw_text)

    if not data:
        logger.warning("行程输出不是合法 JSON，尝试修复 | raw=%s", raw_text[:120])
        repaired = await _llm(config).chat(
            [
                {"role": "system", "content": REPAIR_SYSTEM_PROMPT},
                {"role": "user", "content": raw_text},
            ]
        )
        data = _parse_json_object(repaired)
    if not data:
        raise LLMError("模型输出无法解析为结构化行程 JSON")

    data = _coerce_plan_data(
        data, state.get("travel_params") or {}, state.get("map_context") or {}
    )
    try:
        plan = TravelPlan.model_validate(data)
    except ValidationError as exc:
        raise LLMError(f"模型输出不符合行程结构：{exc}") from exc
    plan_dict = plan.model_dump(mode="json")
    previous_plan = state.get("plan")
    has_revision = bool(state.get("revision_instruction"))
    reflection: dict[str, Any] | None = None
    reply = build_plan_reply(plan_dict, state.get("revision_instruction") or "")

    # 已有方案且本轮是信息修改时，先反思对比两版，再决定最终采用的最优方案
    if isinstance(previous_plan, dict) and previous_plan and (
        state.get("mode") in ("form", "refine") or has_revision
    ):
        reflection = await _reflect_on_plans(
            config,
            previous_plan,
            plan_dict,
            state.get("param_changes") or {},
            state.get("travel_params") or {},
        )
        await emitter.emit("reflection", reflection)
        if reflection.get("winner") == "previous":
            plan_dict = previous_plan
            reply = (
                f"我对比了前后两版，决定保留上一版：{reflection.get('reason', '原方案更贴合预算与偏好')}"
                "想继续调整信息，我会再帮你评估一版～"
            )
        else:
            reply = (
                f"我按新信息重排了一版，并和原方案对比后采用了新版："
                f"{reflection.get('reason', '新版更贴合当前要求')}"
                "往下看逐日安排，想改哪项直接改表单就行～"
            )
        await emitter.emit(
            "status", {"node": "format_output", "message": "已完成新旧方案反思对比"}
        )

    # 每次出方案后都在对话里给出可修改的基础信息与额外信息输入项，
    # 用户改一次 / 补一次都会触发下一轮反思优化
    current_params = state.get("travel_params") or {}
    await emitter.emit(
        "extra_prompt",
        {
            "message": (
                "初版方案好了～下面可以修改基础信息，或补充同行人年龄、旅游偏好、必去景点等；"
                "没填的不会纳入考虑。提交后我会再优化一版，并与当前方案对比择优。"
                if reflection is None
                else "方案已按你的信息更新～还可以继续改基础信息或补充细节，我会再对比出一版更合适的。"
            ),
            "fields": EXTRA_INFO_FIELDS,
            "profile": {
                "destination": current_params.get("destination", ""),
                "start_date": current_params.get("start_date", ""),
                "days": current_params.get("days", 0),
                "travelers": current_params.get("travelers", 0),
                "budget": current_params.get("budget", ""),
                "preferences": current_params.get("preferences", []),
                "special_requirements": current_params.get("special_requirements", ""),
            },
        },
    )

    # 清掉生成过程中的草稿，再逐字输出正式回复，最后用 plan 事件收尾
    await _emit_reply_chunks(emitter, reply, reset=True)
    await emitter.emit("plan", {"plan": plan_dict, "reply": reply})
    await emitter.emit(
        "status", {"node": "format_output", "message": "行程方案整理完成"}
    )
    return {
        "plan": plan_dict,
        "reply": reply,
        "reflection": reflection,
        "status": "done",
        "error": None,
    }
