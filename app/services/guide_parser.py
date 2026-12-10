"""攻略文档解析：结构化旅游攻略提取与语义切分（GraphRAG 前置处理）。

不依赖第三方 NLP / LLM，使用规则 + 词典即可离线运行；产出可直接
用于前端展示、语义分块检索与知识图谱实体关系抽取。
"""
from __future__ import annotations

import re
from typing import Any

from app.services.region_service import all_cities

_SPOT_RE = re.compile(
    r"[\u4e00-\u9fa5A-Za-z0-9]{2,14}"
    r"(?:景区|公园|博物馆|博物院|古街|巷子|巷|古镇|广场|湖|草原|塔|寺|山|湿地|"
    r"基地|度假区|步行街|乐园|大世界|三塔|宫殿|遗址|海滨|动物园|文化区)"
)
_HOTEL_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z0-9]{2,12}(?:酒店|宾馆|客栈|民宿)")
_SUBWAY_RE = re.compile(r"[\u4e00-\u9fa5]{0,4}(?:地铁|轨道交通|轻轨)\s*\d{1,2}\s*号线")
_TRAIN_RE = re.compile(r"\b(?:G|D|C|Z|K|T)\d{2,5}\b")
_FLIGHT_RE = re.compile(r"\b(?:MU|CA|SC|HU|ZH|HO|CZ|3U)\d{2,5}\b")
_STATION_RE = re.compile(r"[\u4e00-\u9fa5]{2,8}(?:国际机场|机场|高铁站|火车站|站)")
_FOOD_RE = re.compile(
    r"[\u4e00-\u9fa5]{2,10}(?:小吃|美食|特色菜|烤鸭|火锅|豆腐|糕点|餐厅|午餐|晚餐)"
)
_DAY_TITLE_RE = re.compile(
    r"^\s*(?:第\s*[0-9一二三四五六七八九十]+\s*天|Day\s*\d+|DAY\s*\d+|[一二三四五六七八九十]+[、.]|\d+[、.])\s*"
)
_TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "交通": ("地铁", "高铁", "航班", "机场", "车站", "换乘", "打车", "公交", "班次"),
    "住宿": ("酒店", "客栈", "民宿", "入住", "住宿"),
    "景点": ("景区", "公园", "博物馆", "古镇", "游览", "打卡", "门票"),
    "美食": ("美食", "小吃", "餐厅", "午餐", "晚餐", "火锅", "特色菜"),
    "预算": ("预算", "元", "花费", "费用", "价格", "票价"),
    "贴士": ("建议", "注意", "提前", "预留", "提醒", "携带", "预约"),
}


def _unique(items: list[str], limit: int = 12) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        value = item.strip()
        if value and 2 <= len(value) <= 20 and value not in seen:
            seen.add(value)
            result.append(value)
        if len(result) >= limit:
            break
    return result


def _guess_topic(text: str) -> str:
    scores = {
        topic: sum(1 for word in words if word in text)
        for topic, words in _TOPIC_KEYWORDS.items()
    }
    best = max(scores, key=lambda key: scores[key])
    return best if scores[best] > 0 else "概览"


def parse_structured_guide(text: str, title: str = "") -> dict[str, Any]:
    """从攻略正文提取目的地、天数、每日安排、景点/酒店/交通/美食/预算/贴士。"""
    body = (text or "").strip()
    cities = sorted(all_cities(), key=len, reverse=True)
    destination = next((name for name in cities if name in title), "")
    if not destination:
        destination = next((name for name in cities if name in body[:200]), "")

    day_numbers: list[int] = []
    for first, second in re.findall(
        r"第\s*(\d+)\s*天|Day\s*(\d+)", body, re.IGNORECASE
    ):
        raw = first or second
        if raw.isdigit():
            day_numbers.append(int(raw))
    planned_days = [int(value) for value in re.findall(r"(\d+)\s*天", body)]
    days = max([*day_numbers, *planned_days], default=0)

    travelers_match = re.search(r"(\d+)\s*人", body)
    budget_match = re.search(r"(?:预算|花费|总费用)[^\d]{0,6}(\d+)\s*元?|(\d+)\s*元", body)
    budget = ""
    if budget_match:
        budget = f"{budget_match.group(1) or budget_match.group(2)} 元"

    preferences = [
        word for word in ("美食", "人文", "自然风光", "休闲", "亲子", "摄影", "自驾", "研学")
        if word in body
    ]
    attractions = _unique(_SPOT_RE.findall(body))
    hotels = _unique(_HOTEL_RE.findall(body), 8)
    subway = _unique(_SUBWAY_RE.findall(body), 8)
    trains = _unique(_TRAIN_RE.findall(body), 8)
    flights = _unique(_FLIGHT_RE.findall(body), 8)
    stations = _unique(_STATION_RE.findall(body), 8)
    food = _unique(_FOOD_RE.findall(body), 8)
    transport = _unique([*subway, *trains, *flights, *stations], 14)
    tips = _unique([
        sentence.strip() for sentence in re.split(r"[。！？\n]", body)
        if any(word in sentence for word in ("建议", "注意", "提前", "预留", "提醒", "预约"))
    ], 8)

    sentences = [part.strip() for part in re.split(r"[。！？\n]", body) if part.strip()]
    daily_plans: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for sentence in sentences:
        if _DAY_TITLE_RE.match(sentence):
            label_match = re.match(r"^\s*(第\s*[0-9一二三四五六七八九十]+\s*天|Day\s*\d+|DAY\s*\d+)", sentence, re.IGNORECASE)
            current = {
                "day": len(daily_plans) + 1,
                "title": label_match.group(1) if label_match else f"第 {len(daily_plans) + 1} 天",
                "items": [],
                "attractions": [],
                "transport": [],
            }
            daily_plans.append(current)
            sentence = _DAY_TITLE_RE.sub("", sentence).strip()
        if not current:
            current = {"day": 1, "title": "行程要点", "items": [], "attractions": [], "transport": []}
            daily_plans.append(current)
        if sentence:
            current["items"].append(sentence[:120])
            current["attractions"] = _unique(
                [*current["attractions"], *_SPOT_RE.findall(sentence)], 6
            )
            current["transport"] = _unique(
                [*current["transport"], *_SUBWAY_RE.findall(sentence), *_TRAIN_RE.findall(sentence)], 4
            )
    if not daily_plans:
        daily_plans = [{"day": 1, "title": "行程要点", "items": [], "attractions": attractions[:4], "transport": transport[:3]}]

    summary_parts = []
    if destination:
        summary_parts.append(f"目的地：{destination}")
    if days:
        summary_parts.append(f"建议 {days} 天")
    if travelers_match:
        summary_parts.append(f"{travelers_match.group(1)} 人出行")
    if budget:
        summary_parts.append(f"预算 {budget}")
    if attractions:
        summary_parts.append("核心景点：" + "、".join(attractions[:4]))
    if subway:
        summary_parts.append("轨道交通：" + "、".join(subway[:2]))

    return {
        "title": title,
        "destination": destination,
        "days": days,
        "travelers": int(travelers_match.group(1)) if travelers_match else 0,
        "budget": budget,
        "preferences": preferences,
        "summary": "；".join(summary_parts) or "未提取到结构化信息，建议查看原文。",
        "daily_plans": daily_plans[:10],
        "attractions": attractions,
        "hotels": hotels,
        "transport": transport,
        "subway_lines": subway,
        "food": food,
        "tips": tips,
        "entity_count": len({*attractions, *hotels, *transport, *food}),
    }


_DAY_MARKER_RE = re.compile(
    r"(?:第\s*[0-9一二三四五六七八九十]+\s*天|Day\s*\d+|DAY\s*\d+)"
)


def _split_by_day_markers(text: str) -> list[str]:
    """按「第N天」标记切分，兼容整段无换行的攻略。"""
    matches = list(_DAY_MARKER_RE.finditer(text))
    if not matches:
        return [text]
    parts: list[str] = []
    prefix = text[: matches[0].start()].strip()
    if prefix:
        parts.append(prefix)
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        segment = text[match.start(): end].strip()
        if segment:
            parts.append(segment)
    return parts


def segment_document(text: str, max_chars: int = 220) -> list[dict[str, Any]]:
    """语义切分：先按行程标题分段，再按句子聚合成大小适中的语义块。"""
    body = (text or "").strip()
    if not body:
        return []
    raw_lines = [line.strip() for line in body.split("\n") if line.strip()]
    blocks: list[str] = []
    for line in raw_lines:
        # 一行里也可能包含多个「第N天」，继续拆成独立语义段
        for part in _split_by_day_markers(line):
            sentences = [
                sentence.strip() for sentence in re.split(r"(?<=[。！？])", part)
                if sentence.strip()
            ]
            buffer = ""
            for sentence in sentences:
                if buffer and len(buffer) + len(sentence) > max_chars:
                    blocks.append(buffer)
                    buffer = ""
                buffer = f"{buffer}{sentence}"
                while len(buffer) > max_chars * 1.6:
                    blocks.append(buffer[:max_chars])
                    buffer = buffer[max_chars:]
            if buffer:
                blocks.append(buffer)

    chunks: list[dict[str, Any]] = []
    for index, block in enumerate(blocks, start=1):
        title_match = re.match(
            r"^\s*(第\s*[0-9一二三四五六七八九十]+\s*天|Day\s*\d+|【[^】]+】|[^，。：:]{2,12})",
            block,
        )
        title = title_match.group(1).strip() if title_match else f"片段 {index}"
        topic = _guess_topic(block)
        chunks.append({
            "index": index,
            "title": title[:30],
            "topic": topic,
            "content": block[:600],
            "char_count": len(block),
            "entities": _unique([
                *_SPOT_RE.findall(block), *_HOTEL_RE.findall(block),
                *_SUBWAY_RE.findall(block), *_STATION_RE.findall(block),
            ], 8),
        })
    return chunks
