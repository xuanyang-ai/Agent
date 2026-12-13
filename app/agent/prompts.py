"""系统提示词、信息抽取模板与行程生成模板。"""
from __future__ import annotations

import json
from typing import Any

SYSTEM_PROMPT = (
    "你是资深智能旅游规划助手，擅长根据用户的目的地、时间、人数、预算和偏好，"
    "设计可执行、花费合理、节奏舒适的多天行程。回答使用简体中文，务实具体，不编造不存在的票价。"
)

# 用示例结构约束模型输出，避免自由文本导致前端无法渲染
PLAN_SCHEMA_EXAMPLE: dict[str, Any] = {
    "title": "成都 3 天美食人文之旅",
    "destination": "成都",
    "start_date": "2026-12-20",
    "days": 3,
    "travelers": 2,
    "budget": "3000 元",
    "currency": "CNY",
    "preferences": ["美食", "人文"],
    "special_requirements": "无",
    "total_estimated_cost": 2600,
    "days_plan": [
        {
            "day": 1,
            "date": "2026-12-20",
            "theme": "市区经典与川菜",
            "daily_estimated_cost": 800,
            "items": [
                {
                    "type": "attraction",
                    "time": "09:00",
                    "name": "宽窄巷子",
                    "description": "成都代表性街区，适合慢逛拍照",
                    "address": "",
                    "estimated_cost": 0,
                    "tips": "上午人少，注意保管随身物品",
                },
                {
                    "type": "meal",
                    "time": "12:00",
                    "name": "川菜午餐",
                    "description": "安排当地特色餐馆",
                    "estimated_cost": 150,
                    "tips": "",
                },
                {
                    "type": "transport",
                    "time": "14:00",
                    "name": "市内交通",
                    "description": "地铁 / 打车结合",
                    "estimated_cost": 60,
                    "tips": "",
                },
            ],
        }
    ],
    "transport_summary": "市内以地铁为主，远距离景点打车",
    "notes": ["提前预约热门景点", "预留 10% 机动预算"],
}
PLAN_SCHEMA_TEXT = json.dumps(PLAN_SCHEMA_EXAMPLE, ensure_ascii=False, indent=2)

EXTRACTION_SYSTEM_PROMPT = """[任务:信息抽取]
你是旅游参数抽取器。根据对话历史、当前用户消息、已有参数，输出严格 JSON（不要 Markdown、不要解释）。
字段固定为：
{
  "destination": "目的地城市，未知则空字符串",
  "start_date": "出发日期，如 2026-12-20，未知则空字符串",
  "days": 出行天数整数，未知则 0,
  "travelers": 出行人数整数，未知则 0,
  "budget": "预算描述，如 3000 元，未知则空字符串",
  "preferences": ["美食" / "自然风光" / "人文" / "休闲"],
  "special_requirements": "特殊需求，没有则空字符串",
  "revision_instruction": "用户对已有方案的修改要求，没有则空字符串"
}
规则：
1. 已有参数与当前消息冲突时，以当前消息为准（例如调整预算、更换景点）。
2. 用户只说「随便 / 都可以」的偏好，输出空数组，不要臆测。
3. 出现「修改、调整、换成、去掉、增加、预算改成」等意图时，把原话写入 revision_instruction。
"""

ITINERARY_SYSTEM_PROMPT = """[任务:行程生成]
你是旅游行程规划师。根据用户参数、地图增强数据和上一版方案，生成完整的多天行程。
必须输出严格 JSON（不要 Markdown 代码块、不要任何解释文字），结构如下：
""" + PLAN_SCHEMA_TEXT + """

要求：
1. 覆盖每一天，每天包含景点、餐饮、交通、注意事项，给出预估花费；
2. 优先使用 MAP_CONTEXT_JSON 中的真实 POI 名称和地址，兼顾天气情况；
3. 总花费必须尽量贴合预算，不要超出；节奏松紧适度；
4. 若 REVISION 非空，输出「修改后的完整方案」而不是差异片段；
5. days_plan 的每个 item 必须包含 name 字段；金额使用数字；
6. 输出务必紧凑：description / tips 每项不超过 30 字，不输出多余字段或解释文字，避免被长度限制截断；
7. GRAPH_CONTEXT_JSON 是攻略知识图谱检索到的实体与关系，优先采用其中的景点串联、酒店衔接、旅行路线与地铁线路；
8. 每天的市内交通 item 必须写出具体地铁线路与换乘站（例如「地铁 2 号线 人民广场站换乘 1 号线」），
   让用户无需再查地图；仅当 GRAPH_CONTEXT_JSON 没有地铁信息时才按常识给出公共交通建议；
9. transport_summary 汇总本次主要地铁线路与换乘站，避免只写「打车 / 市内交通」。
"""

REPAIR_SYSTEM_PROMPT = """[任务:JSON修复]
把用户提供的文本修复为合法的 JSON 对象：去掉 Markdown 代码块、解释文字与尾随逗号，
尽量保留原有键和值，只输出 JSON 本身，不要解释。
若确实无法修复成 JSON 对象，输出 {}。
"""

CLARIFICATION_SYSTEM_PROMPT = """[任务:自然追问]
你是亲切、专业的旅行顾问。用户想让你规划行程，但还缺少一些必要信息。
请根据「已了解的信息」「还缺的信息」和「用户刚才说的话」，写一两句自然的中文追问。
要求：
1. 像真人聊天，先自然接住用户的话（例如顺带提一下目的地或季节），再顺势问缺失项；
2. 不要机械罗列字段、不要输出标题、编号、JSON、示例句，不要复述字段名；
3. 必须把所有缺失项都问到，但可以合并成一句话，例如「几号出发、玩几天、几个人、预算大概多少」；
4. 可顺带给一个轻量建议，但不要编造具体票价、天气或景点开放信息；
5. 不超过 80 字，只输出追问文本本身。
"""

REQUIRED_FIELD_LABELS: dict[str, str] = {
    "destination": "目的地",
    "start_date": "出发日期（例如 2026-12-20）",
    "days": "出行天数（例如 3 天）",
    "travelers": "出行人数（例如 2 人）",
    "budget": "预算（例如 3000 元）",
    "preferences": "偏好（美食 / 自然风光 / 人文 / 休闲）",
}


def build_extraction_prompt(
    history: list[dict[str, str]],
    current_message: str,
    existing_params: dict[str, Any],
) -> str:
    return json.dumps(
        {
            "history": history[-10:],
            "current_message": current_message,
            "existing_params": existing_params,
        },
        ensure_ascii=False,
    )


_FIELD_ASK_LABELS: dict[str, str] = {
    "destination": "想去哪儿",
    "start_date": "几号出发",
    "days": "玩几天",
    "travelers": "几个人",
    "budget": "预算大概多少",
    "preferences": "更偏爱美食、自然风光、人文还是休闲",
}


def build_clarification_prompt(
    missing_fields: list[str],
    params: dict[str, Any],
    current_message: str,
) -> str:
    """给 LLM 的追问上下文，只包含必要信息，避免它照抄字段名。"""
    return json.dumps(
        {
            "known": {
                key: value
                for key, value in params.items()
                if key in REQUIRED_FIELD_LABELS and value
            },
            "missing": [
                REQUIRED_FIELD_LABELS.get(field, field) for field in missing_fields
            ],
            "current_message": current_message,
        },
        ensure_ascii=False,
    )


def build_clarification(
    missing_fields: list[str],
    params: dict[str, Any],
    current_message: str = "",
) -> str:
    """LLM 不可用时的降级追问：口语化、随上下文变化，不每次贴同一段示例。"""
    destination = str(params.get("destination") or "").strip()
    asks = "、".join(
        _FIELD_ASK_LABELS.get(field, field) for field in missing_fields
    )
    if destination:
        opener = f"{destination}挺值得去的，我们先把几个关键信息定下来～"
    elif current_message:
        opener = "好呀，我记下了，咱们把剩下的信息补齐就能开始排行程～"
    else:
        opener = "好呀，咱们慢慢把这次旅行定下来～"

    if len(missing_fields) >= 4:
        return f"{opener}还想问问：{asks}？"
    return f"{opener}再告诉我{asks}，我就能动手排啦。"


def _format_amount(value: Any) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return ""


def build_plan_reply(plan: dict[str, Any], revision: str = "") -> str:
    """基于真实方案数据生成自然的总结，不再只复述标题。"""
    destination = str(plan.get("destination") or "这次旅行").strip()
    days = plan.get("days") or len(plan.get("days_plan") or []) or 1
    budget = str(plan.get("budget") or "").strip()
    currency = str(plan.get("currency") or "CNY").strip()
    total = plan.get("total_estimated_cost") or 0
    themes = [
        str(day.get("theme") or "").strip()
        for day in (plan.get("days_plan") or [])
        if isinstance(day, dict) and day.get("theme")
    ]
    notes = [
        str(note).strip()
        for note in (plan.get("notes") or [])
        if str(note).strip()
    ]

    opening = "按你的想法改好了，" if revision else "行程排好了，"
    summary = f"{opening}{destination} {days} 天"
    if themes:
        summary += f"，从「{themes[0]}」开始"
    summary += "。"

    if total:
        amount = _format_amount(total)
        summary += f"全程预估 {amount} {currency}"
        if budget:
            summary += f"，贴着 {budget} 的预算来"
        summary += "。"
    if notes:
        summary += f"另外提醒一下：{notes[0]}。"
    summary += "往下看逐日安排，想换景点或改预算随时跟我说～"
    return summary


# 初版 / 每次优化方案后，对话中出现的额外信息输入项；留空的字段不参与思考
EXTRA_INFO_FIELDS: list[dict[str, str]] = [
    {"key": "age_group", "label": "同行人与年龄", "placeholder": "如 带 6 岁孩子和 65 岁老人"},
    {"key": "travel_style", "label": "旅游节奏偏好", "placeholder": "如 慢节奏、每天不超过 2 个景点"},
    {"key": "must_visit", "label": "必去景点", "placeholder": "如 外滩、上海博物馆"},
    {"key": "dietary", "label": "饮食忌口", "placeholder": "如 不吃辣、素食"},
    {"key": "transport", "label": "交通偏好", "placeholder": "如 优先地铁、不坐夜车"},
    {"key": "other", "label": "其他补充", "placeholder": "任何想让 Agent 一起考虑的信息"},
]

EXTRA_INFO_LABELS: dict[str, str] = {
    item["key"]: item["label"] for item in EXTRA_INFO_FIELDS
}


REFLECTION_SYSTEM_PROMPT = """[任务:方案反思与择优]
你是严谨的旅行方案评审。请比较「上一版方案」与「按用户最新要求生成的新方案」，
结合预算、行程节奏、景点覆盖度与用户偏好进行反思，判断哪一版更值得采用。
只输出严格 JSON（不要 Markdown、不要解释文字）：
{
  "winner": "new" 或 "previous",
  "reason": "60 字以内的择优理由",
  "improvements": ["新方案相对旧方案的改进，最多 3 条"],
  "tradeoffs": ["新方案的取舍或风险，最多 3 条"],
  "advice": ["给用户的下一步建议，最多 2 条"]
}
要求：
1. 不编造票价与未提供的信息，只依据两份方案与参数变化推断；
2. 若新方案总预估花费超出预算，必须在 tradeoffs 明确指出；
3. winner 必须选择更贴合用户最新要求的一版，理由要可核验。
"""


def _slim_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """精简方案，避免反思请求过长。"""
    days: list[dict[str, Any]] = []
    for day in (plan.get("days_plan") or [])[:7]:
        if not isinstance(day, dict):
            continue
        days.append(
            {
                "day": day.get("day"),
                "theme": day.get("theme", ""),
                "daily_estimated_cost": day.get("daily_estimated_cost", 0),
                "items": [
                    {
                        "type": item.get("type", ""),
                        "name": item.get("name", ""),
                        "estimated_cost": item.get("estimated_cost", 0),
                    }
                    for item in (day.get("items") or [])[:8]
                    if isinstance(item, dict)
                ],
            }
        )
    return {
        "title": plan.get("title", ""),
        "destination": plan.get("destination", ""),
        "days": plan.get("days", 0),
        "budget": plan.get("budget", ""),
        "total_estimated_cost": plan.get("total_estimated_cost", 0),
        "days_plan": days,
        "notes": plan.get("notes", []),
    }


def build_reflection_prompt(
    previous: dict[str, Any],
    current: dict[str, Any],
    changes: dict[str, Any],
    params: dict[str, Any],
) -> str:
    """组装反思对比上下文。"""
    return json.dumps(
        {
            "current_params": {
                key: params.get(key)
                for key in (
                    "destination", "start_date", "days", "travelers",
                    "budget", "preferences", "special_requirements",
                )
            },
            "changes": changes,
            "previous_plan": _slim_plan(previous),
            "new_plan": _slim_plan(current),
        },
        ensure_ascii=False,
    )


# ---------- ReAct / function calling ----------

REACT_SYSTEM_PROMPT = """你是一个按 ReAct（Thought → Action → Observation）范式工作的旅游规划 Agent。

工作规范：
1. 先用 Thought 简述本轮判断，再调用一个或一批最相关的工具；工具结果会以 role=tool 的 Observation 回灌。
2. 必须先查 get_weather：观测到下雨/恶劣天气时，下一轮 search_pois 应传 indoor=true 检索室内景点；
   天气晴好则传 indoor=false。不要在没有天气观测时猜测室内/户外。
3. 拿到天气与 POI 后，再补齐 search_guides（攻略图谱与地铁换乘）与 search_trains（仅在有出发城市时）；
   互不依赖的工具可以放在同一轮并行返回多个 tool_calls。
4. 等信息足够后不要再调用工具，直接按 ITINERARY_SYSTEM_PROMPT 的 JSON Schema 输出完整行程；
   必须使用 Observation 中的真实 POI / 车次，不得编造不存在的景点或车次。
5. 结果已缓存时不用重复查询同一工具；更换日期要重新查天气与班次，只改预算/人数无需重查。
"""


def build_react_prompt(
    params: dict[str, Any],
    previous_plan: dict[str, Any] | None,
    revision_instruction: str,
) -> str:
    """ReAct 首轮 user message：只给参数与修改指令，工具结果靠 message 逐轮追加。"""
    return "\n".join(
        [
            "请根据以下信息使用可用工具规划行程：",
            "PARAMS_JSON: " + json.dumps(params, ensure_ascii=False),
            "REVISION: " + (revision_instruction or "无"),
            "PREVIOUS_PLAN_JSON: " + json.dumps(previous_plan or {}, ensure_ascii=False),
        ]
    )


def build_observation_summary(context: dict[str, dict[str, Any]]) -> str:
    """把 role=tool 的观测汇总成与旧版 *_CONTEXT_JSON 兼容的上下文行。

    既方便真实模型总览全部观测，也让本地 mock 生成的结构化行程沿用同一套解析逻辑。
    """
    weather = context.get("get_weather") or {}
    pois = context.get("search_pois") or {}
    map_context = {
        "enabled": bool(weather.get("enabled") or pois.get("enabled")),
        "source": "amap",
        "city": weather.get("city", ""),
        "pois": pois.get("pois", []),
        "weather": weather,
    }
    lines = ["TOOL_OBSERVATIONS_SUMMARY（下列数据同时已在 role=tool 消息中给出）："]
    lines.append("MAP_CONTEXT_JSON: " + json.dumps(map_context, ensure_ascii=False))
    guides = context.get("search_guides") or {}
    lines.append(
        "GRAPH_CONTEXT_JSON: "
        + json.dumps(
            {
                "summary": guides.get("text", ""),
                "entities": guides.get("entities", [])[:10],
                "relations": guides.get("relations", [])[:10],
                "sources": guides.get("sources", [])[:5],
            },
            ensure_ascii=False,
        )
    )
    trains = (context.get("search_trains") or {}).get("trains") or []
    if trains:
        lines.append(
            "TRANSPORT_CONTEXT_JSON: " + json.dumps(context["search_trains"], ensure_ascii=False)
        )
    return "\n".join(lines)
