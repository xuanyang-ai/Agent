"""目的地工作台数据服务。

数据来源优先级：内置知识库（离线可用） → 高德 POI / 天气（配置 Key 时增强）
→ 通用建议 / 可选大模型简报（知识库未收录的城市）。
任何外部调用失败都不会阻断工作台展示。
"""
from __future__ import annotations

import asyncio
import copy
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import BASE_DIR, settings
from app.schemas.travel import DestinationWorkspace
from app.services.amap_service import AmapService, amap_service
from app.services.llm_service import LLMService, llm_service
from app.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_CATALOG_PATH = BASE_DIR / "app" / "data" / "destinations.json"

_CITY_SUFFIXES = (
    "特别行政区",
    "自治州",
    "地区",
    "省",
    "市",
    "县",
    "区",
)
_DISCLAIMER = "以上为行程规划参考信息，开放时间、票价、实时房态与天气请以官方渠道或预订平台为准。"

_WORKSPACE_LLM_PROMPT = """[任务:目的地简报]
你是旅游目的地资料整理员。请为城市「{city}」输出一份严格 JSON 对象（不要 Markdown、不要解释），
结构必须为：
{{
  "tagline": "一句话定位",
  "summary": "100 字以内的目的地概况",
  "best_season": "适宜季节",
  "climate": "气候与穿着提醒",
  "highlights": [{{"name":"景点或街区名","category":"类别","description":"30 字以内介绍","area":"所在区域","tips":"一句提示"}}],
  "hotels": [{{"area":"推荐住宿区域","type":"酒店类型","price_level":"经济/中端/中高端","tips":"一句提示"}}],
  "transport": {{"arrival":"到达方式","local":"市内交通","tips":["提示"]}},
  "food": ["当地饮食"],
  "notes": ["出行提醒"]
}}
要求：只写常识性、可核验的信息，不要编造具体票价、酒店名称或开放时间；
highlights 给 4 条、hotels 给 3 条、notes 给 2 条；用户偏好：{preferences}。
"""


def _normalize_city(destination: str) -> str:
    """把「去大理玩」「成都市」「大理白族自治州」归一到知识库键。"""
    text = re.sub(r"\s+", "", destination or "")
    text = re.sub(r"^(想去|前往|去|到)", "", text)
    for suffix in _CITY_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)]
            break
    return text.strip("，,。.!！~")


def _extract_json(text: str) -> dict[str, Any]:
    """从可能带 Markdown / 解释文字的模型输出中提取 JSON 对象。"""
    if not text:
        return {}
    cleaned = re.sub(r"^```(?:json)?\s*", "", text.strip())
    start = cleaned.find("{")
    if start < 0:
        return {}
    candidate = re.sub(r",\s*([}\]])", r"\1", cleaned[start:])
    try:
        value, _ = json.JSONDecoder().raw_decode(candidate)
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        return {}


def _str_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


class DestinationService:
    """构建右侧工作台展示的目的地简报。"""

    def __init__(
        self,
        *,
        catalog_path: Path = DEFAULT_CATALOG_PATH,
        amap: AmapService | None = None,
        llm: LLMService | None = None,
        use_llm: bool = False,
        cache_ttl: int = 300,
    ) -> None:
        self._catalog_path = catalog_path
        self._amap = amap or amap_service
        self._llm = llm
        self._use_llm = use_llm
        self._cache_ttl = max(cache_ttl, 0)
        self._cache: dict[str, tuple[float, DestinationWorkspace]] = {}
        self._catalog: dict[str, dict[str, Any]] | None = None

    def _load_catalog(self) -> dict[str, dict[str, Any]]:
        if self._catalog is None:
            try:
                data = json.loads(self._catalog_path.read_text(encoding="utf-8"))
                self._catalog = data if isinstance(data, dict) else {}
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("目的地知识库读取失败，使用通用模板 | error=%s", exc)
                self._catalog = {}
        return self._catalog

    def _lookup(self, city: str) -> tuple[str, dict[str, Any]] | None:
        catalog = self._load_catalog()
        if city in catalog:
            return city, catalog[city]
        for key, value in catalog.items():
            if key in city or city in key:
                return key, value
        return None

    @staticmethod
    def _preferences(params: dict[str, Any] | None) -> list[str]:
        raw = (params or {}).get("preferences") or []
        if isinstance(raw, str):
            return [part.strip() for part in re.split(r"[、,，/|;；]+", raw) if part.strip()]
        if isinstance(raw, list):
            return [str(item).strip() for item in raw if str(item).strip()]
        return []

    def _generic_workspace(self, city: str, prefs: list[str]) -> dict[str, Any]:
        """知识库未收录时给出明确标注的通用建议，不编造具体地点与价格。"""
        pref_text = "、".join(prefs) if prefs else "常规观光"
        return {
            "tagline": f"{city} · 行程参考简报",
            "summary": (
                f"暂未收录 {city} 的本地资料，先按「{pref_text}」偏好给出通用安排建议；"
                "补充天数、预算与偏好后，Agent 会在中间栏生成逐日行程。"
            ),
            "best_season": "建议查询当地旅游官方渠道确认适宜季节",
            "climate": "出发前 3 天查看当地天气预报，按温差准备衣物",
            "highlights": [
                {
                    "name": f"{city} 代表性景区",
                    "category": "景点",
                    "description": f"按「{pref_text}」主题筛选当地核心景区",
                    "area": city,
                    "tips": "开放时间与预约规则以官方渠道为准",
                },
                {
                    "name": f"{city} 历史街区 / 博物馆",
                    "category": "人文",
                    "description": "适合安排半天，了解城市历史与地方文化",
                    "area": "市区",
                    "tips": "多数博物馆周一闭馆，提前核实",
                },
                {
                    "name": f"{city} 自然风光 / 滨水区域",
                    "category": "自然",
                    "description": "用于平衡节奏，安排在行程中段",
                    "area": "市郊",
                    "tips": "关注天气与往返交通时间",
                },
            ],
            "hotels": [
                {
                    "area": "市中心 / 交通枢纽附近",
                    "type": "中端连锁酒店",
                    "price_level": "中端",
                    "tips": "通勤便利，适合首次到访",
                },
                {
                    "area": "核心景区步行范围",
                    "type": "特色民宿 / 精品酒店",
                    "price_level": "中高端",
                    "tips": "节省路上时间，旺季价格波动大",
                },
                {
                    "area": "地铁 / 公交干线沿线",
                    "type": "经济型连锁",
                    "price_level": "经济",
                    "tips": "按实际班次选房，以预订平台实时报价为准",
                },
            ],
            "transport": {
                "arrival": "按出发地选择高铁 / 航班，抵达后换乘轨道交通或机场大巴",
                "local": "市区优先公共交通 + 步行，跨区景点可打车或包车",
                "tips": [
                    "把跨区景点合并到同一天，减少折返",
                    "节假日预留排队与堵车时间",
                ],
            },
            "food": ["当地特色正餐", "本地小吃与夜市", "清淡备选餐食"],
            "notes": ["本简报为通用建议，具体名称与价格以官方信息为准", "行程节奏建议每天 2-3 个主要点位"],
        }

    async def _llm_workspace(self, city: str, prefs: list[str]) -> dict[str, Any]:
        """可选：知识库未收录时调用大模型生成简报，失败自动降级。"""
        if not self._use_llm or self._llm is None:
            return {}
        try:
            raw = await asyncio.wait_for(
                self._llm.chat(
                    [
                        {
                            "role": "user",
                            "content": _WORKSPACE_LLM_PROMPT.format(
                                city=city, preferences="、".join(prefs) or "常规观光"
                            ),
                        }
                    ]
                ),
                timeout=settings.LLM_TIMEOUT,
            )
            data = _extract_json(raw)
            if not data:
                return {}
            result: dict[str, Any] = {}
            for key in ("tagline", "summary", "best_season", "climate"):
                if isinstance(data.get(key), str):
                    result[key] = data[key]
            if isinstance(data.get("highlights"), list):
                result["highlights"] = [
                    {
                        "name": str(item.get("name", "")),
                        "category": str(item.get("category", "景点")),
                        "description": str(item.get("description", "")),
                        "area": str(item.get("area", "")),
                        "tips": str(item.get("tips", "")),
                    }
                    for item in data["highlights"][:6]
                    if isinstance(item, dict) and item.get("name")
                ]
            if isinstance(data.get("hotels"), list):
                result["hotels"] = [
                    {
                        "area": str(item.get("area", "")),
                        "type": str(item.get("type", "")),
                        "price_level": str(item.get("price_level", "")),
                        "tips": str(item.get("tips", "")),
                    }
                    for item in data["hotels"][:4]
                    if isinstance(item, dict) and item.get("area")
                ]
            transport = data.get("transport")
            if isinstance(transport, dict):
                result["transport"] = {
                    "arrival": str(transport.get("arrival", "")),
                    "local": str(transport.get("local", "")),
                    "tips": _str_list(transport.get("tips")),
                }
            for key in ("food", "notes"):
                result[key] = _str_list(data.get(key))[:5]
            return result
        except Exception as exc:
            logger.warning("大模型目的地简报生成失败，使用通用模板 | error=%s", exc)
            return {}

    async def _amap_context(self, city: str, prefs: list[str]) -> dict[str, Any]:
        """配置高德 Key 时取真实 POI / 天气；任何失败都静默降级。"""
        if not self._amap.enabled:
            return {}
        try:
            return await asyncio.wait_for(
                self._amap.enrich({"destination": city, "preferences": prefs}),
                timeout=self._amap.timeout + 2,
            )
        except Exception as exc:
            logger.warning("工作台高德增强失败 | city=%s | error=%s", city, exc)
            return {}

    async def build_workspace(
        self, destination: str, travel_params: dict[str, Any] | None = None
    ) -> DestinationWorkspace:
        """返回可直接渲染的工作台数据。"""
        city = _normalize_city(destination)
        prefs = self._preferences(travel_params)
        cache_key = f"{city}|{','.join(prefs)}"
        cached = self._cache.get(cache_key)
        if cached and (time.monotonic() - cached[0]) < self._cache_ttl:
            return cached[1]

        matched_entry = self._lookup(city)
        if matched_entry:
            _, entry = matched_entry
            payload = copy.deepcopy(entry)
            display_city = city
            matched = True
            source = "内置目的地知识库"
        else:
            payload = self._generic_workspace(city, prefs)
            generated = await self._llm_workspace(city, prefs)
            if generated.get("highlights"):
                payload.update(generated)
                source = "大模型生成简报"
            else:
                source = "通用建议（未收录该城市）"
            display_city = city
            matched = False

        map_context = await self._amap_context(city, prefs)
        sources = [source]
        if map_context.get("enabled"):
            existing_names = {
                str(item.get("name", "")) for item in payload.get("highlights", [])
            }
            extra_highlights = []
            for poi in (map_context.get("pois") or [])[:4]:
                name = str(poi.get("name", "")).strip()
                if not name or name in existing_names:
                    continue
                existing_names.add(name)
                extra_highlights.append(
                    {
                        "name": name,
                        "category": str(poi.get("type", "")) or "地图 POI",
                        "description": "来自高德地图 POI 数据",
                        "area": str(poi.get("address", "")),
                        "tips": "出行前核实营业信息",
                    }
                )
            payload["highlights"] = (payload.get("highlights") or []) + extra_highlights
            if map_context.get("weather"):
                payload["weather"] = map_context["weather"]
            sources.append("高德地图 POI/天气")

        payload.update(
            {
                "destination": display_city or destination,
                "matched": matched,
                "source": " + ".join(sources),
                "disclaimer": _DISCLAIMER,
                "updated_at": datetime.now(timezone.utc),
            }
        )
        workspace = DestinationWorkspace.model_validate(payload)
        self._cache[cache_key] = (time.monotonic(), workspace)
        return workspace


destination_service = DestinationService(
    amap=amap_service,
    llm=llm_service,
    use_llm=settings.DESTINATION_USE_LLM,
    cache_ttl=settings.DESTINATION_CACHE_TTL,
)
