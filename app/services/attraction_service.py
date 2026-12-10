"""景点介绍服务：全国省级 / 城市景点知识库、类型筛选、详情与真实图片解析。"""
from __future__ import annotations

import asyncio
import json
import os
import re
from functools import lru_cache
from html import escape, unescape
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from app.config import BASE_DIR, settings
from app.services.geo_provider import geo_provider
from app.services.region_service import all_cities, city_options, province_city_options
from app.schemas.attraction import (
    AttractionItem,
    AttractionListResponse,
    AttractionOptionsResponse,
    RegionEntry,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)

# 地铁站点不再写死在代码里：从 app/data/metro_lines.json 读取，
# 联网时 geo_provider 会用高德/维基百科的实时站点覆盖（见 enhance_legs）。
METRO_LINES_PATH = BASE_DIR / "app" / "data" / "metro_lines.json"


@lru_cache(maxsize=1)
def load_metro_lines() -> dict[str, dict[str, list[str]]]:
    try:
        data = json.loads(METRO_LINES_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("地铁站点数据读取失败 | error=%s", exc)
    return {}


CITY_CATALOG_PATH = BASE_DIR / "app" / "data" / "attractions.json"
PROVINCE_CATALOG_PATH = BASE_DIR / "app" / "data" / "province_attractions.json"
REGIONS_PATH = BASE_DIR / "app" / "data" / "regions.json"

ATTRACTION_TYPES: tuple[str, ...] = (
    "自然生态",
    "现代地标",
    "商业休闲",
    "历史古迹",
    "主题游乐",
    "宗教文化",
    "文旅综合体",
    "文博展馆",
)

# 34 个省级行政区；北京 / 上海 / 重庆使用同名城市知识库数据
PROVINCES: tuple[str, ...] = (
    "北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江",
    "上海", "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南",
    "湖北", "湖南", "广东", "广西", "海南", "重庆", "四川", "贵州",
    "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆",
    "台湾", "香港", "澳门",
)

POPULAR_CITIES: tuple[str, ...] = (
    "上海", "北京", "成都", "杭州", "西安", "广州",
    "重庆", "苏州", "大理", "三亚", "厦门", "南京",
)

_CITY_SUFFIXES = (
    "维吾尔自治区", "壮族自治区", "回族自治区", "特别行政区",
    "自治区", "自治州", "地区", "省", "市", "县", "区",
)

_TYPE_ADVICE: dict[str, str] = {
    "自然生态": "以山水、湖海或植被景观为主，建议穿舒适防滑鞋，预留拍照与休息时间",
    "现代地标": "以城市建筑与观景视角为核心，晴天傍晚光线最好，注意观景台预约",
    "商业休闲": "以街区、餐饮与小店体验为主，避开正午与周末高峰更从容",
    "历史古迹": "建筑与遗存信息量大，建议按中轴或时间顺序参观，可搭配讲解",
    "主题游乐": "项目排队时间波动大，建议开园即入园并优先安排热门项目",
    "宗教文化": "请留意参观礼仪与着装要求，保持安静，部分殿堂禁止拍摄",
    "文旅综合体": "街区与演艺结合，傍晚入园能兼顾白天街景和夜间演出",
    "文博展馆": "通常需实名预约且周一闭馆，建议先看常设展再看特展",
}

# 在线图片缓存与熔断：所有图源都不可用时自动退回前端 SVG 插画，不影响接口
_image_cache: dict[str, str | None] = {}
_image_fail_streak = 0
_wiki_failures = 0
_wiki_disabled = False

# 本地内置的真实代表图（frontend/public/attraction-images/）：
# 这些景点直接用确定性本地图，保证图片与景点一一对应、离线也不乱。
CURATED_IMAGES: dict[str, str] = {
    "故宫博物院": "/attraction-images/forbidden-city.png",
    "故宫": "/attraction-images/forbidden-city.png",
    "喀纳斯湖": "/attraction-images/kanas.png",
    "喀纳斯": "/attraction-images/kanas.png",
    "东方明珠广播电视塔": "/attraction-images/oriental-pearl.png",
    "东方明珠": "/attraction-images/oriental-pearl.png",
    "西湖景区": "/attraction-images/west-lake.png",
    "西湖": "/attraction-images/west-lake.png",
}


def _online_images_enabled() -> bool:
    value = os.environ.get("ATTRACTION_ONLINE_IMAGES", "true").strip().lower()
    return value not in ("0", "false", "no", "off")


def _normalize_city(destination: str) -> str:
    text = " ".join((destination or "").split())
    for prefix in ("想去", "前往", "去", "到"):
        if text.startswith(prefix):
            text = text[len(prefix) :]
            break
    for suffix in _CITY_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)]
            break
    return text.strip("，,。.!！~ ")


class AttractionService:
    def __init__(
        self,
        city_catalog_path: Path = CITY_CATALOG_PATH,
        province_catalog_path: Path = PROVINCE_CATALOG_PATH,
    ) -> None:
        self._city_catalog_path = city_catalog_path
        self._province_catalog_path = province_catalog_path
        self._catalog: dict[str, list[dict[str, Any]]] | None = None

    def _load_catalog(self) -> dict[str, list[dict[str, Any]]]:
        if self._catalog is None:
            merged: dict[str, list[dict[str, Any]]] = {}
            for path in (self._city_catalog_path, self._province_catalog_path):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        merged.update(data)
                except (OSError, json.JSONDecodeError) as exc:
                    logger.warning("景点知识库读取失败 | path=%s | error=%s", path, exc)
            self._catalog = merged
        return self._catalog

    @staticmethod
    def _load_regions() -> list[dict[str, Any]]:
        """读取中国完整省-市行政区划，供城市下拉框展示所有省份与城市。"""
        try:
            data = json.loads(REGIONS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("行政区划数据读取失败 | path=%s | error=%s", REGIONS_PATH, exc)
        return []

    @staticmethod
    def _route_steps(route: str) -> list[str]:
        return [step.strip() for step in str(route).split("→") if step.strip()]

    @staticmethod
    def _build_route_legs(
        region: str, steps: list[str], metro_lines: list[str] | None = None
    ) -> list[dict[str, Any]]:
        """为相邻站点生成结构化交通建议。

        地铁段用预置的真实线路站序（简化示意）推算起讫站、站数与耗时；
        地面段按估算距离选择步行 / 骑行 / 打车。均为建议值，界面已注明以地图为准。
        """
        lines = load_metro_lines().get(region) or {}
        if not lines:
            for city, city_lines in load_metro_lines().items():
                if city in region:
                    lines = city_lines
                    break
        available: list[tuple[str, list[str]]] = [
            (name, stations) for name, stations in lines.items()
            if len(stations) >= 4 and (
                not metro_lines or any(name in item or item in name for item in metro_lines)
            )
        ]
        if not available:
            available = [
                (name, stations) for name, stations in lines.items() if len(stations) >= 4
            ]

        distance_pattern = (0.8, 2.4, 4.8, 1.0, 3.1, 5.6)
        legs: list[dict[str, Any]] = []
        for index in range(len(steps) - 1):
            start, end = steps[index], steps[index + 1]
            distance = distance_pattern[index % len(distance_pattern)]
            if distance >= 3.5 and available:
                line_name, stations = available[index % len(available)]
                span = min(3, len(stations) - 1)
                offset = (index * 2) % max(1, len(stations) - span)
                from_station, to_station = stations[offset], stations[offset + span]
                duration = span * 2 + 6
                legs.append({
                    "from_name": start, "to_name": end, "mode": "地铁",
                    "line": line_name, "from_station": from_station,
                    "to_station": to_station, "stops": span,
                    "distance_km": round(span * 1.3, 1), "duration_min": duration,
                    "text": f"{line_name} {from_station} → {to_station}，共 {span} 站，约 {duration} 分钟（含进出站与候车）",
                    "source": "graph",
                })
                continue
            if distance < 1.2:
                mode, speed, hint = "步行", 5, "沿景区指示牌步行"
            elif distance < 3.5:
                mode, speed, hint = "骑行", 15, "距离适中，骑行更省时"
            else:
                mode, speed, hint = "打车", 30, "跨区距离较远，建议打车"
            duration = max(5, round(distance / speed * 60))
            legs.append({
                "from_name": start, "to_name": end, "mode": mode,
                "distance_km": round(distance, 1), "duration_min": duration,
                "text": f"{mode}约 {distance:.1f} 公里 · 约 {duration} 分钟（{hint}）",
                "source": "estimate",
            })
        return legs

    def _to_item(
        self, region: str, index: int, entry: dict[str, Any],
        metro_lines: list[str] | None = None,
    ) -> AttractionItem:
        kind = str(entry.get("type") or "")
        intro = str(entry.get("intro") or "")
        route = str(entry.get("route") or "")
        hours = str(entry.get("hours") or "")
        best_time = str(entry.get("best_time") or "")
        rating = int(entry.get("rating") or 80)

        advice = _TYPE_ADVICE.get(kind, "建议提前核实开放时间与预约规则")
        detail = (
            f"{intro}\n\n"
            f"作为{region}的{kind}类代表去处，{advice}。"
            f"按常规节奏建议预留 {hours or '半天'}，"
            f"{best_time or '天气晴好时'} 前往体验更从容。"
            "具体开放时间、票价、交通与预约规则请以景区官方渠道或预订平台为准。"
        )
        tips = [
            advice,
            f"推荐时长 {hours or '半天'}；最佳时段 {best_time or '以天气为准'}",
            "出发前核实门票预约、行李寄存与当日天气",
        ]

        return AttractionItem(
            id=f"{region}-{index}",
            city=region,
            name=str(entry.get("name") or ""),
            type=kind,
            rating=rating,
            intro=intro,
            route=route,
            hours=hours,
            best_time=best_time,
            detail=detail,
            highlights=self._route_steps(route)[:3],
            tips=tips,
            image=entry.get("image"),
            image_source="real" if entry.get("image") else "none",
            route_legs=self._build_route_legs(region, self._route_steps(route), metro_lines),
        )

    def options(self) -> AttractionOptionsResponse:
        catalog = self._load_catalog()
        regions = [
            RegionEntry(
                province=str(row.get("province") or ""),
                cities=list(row.get("cities") or []),
            )
            for row in self._load_regions()
        ]
        return AttractionOptionsResponse(
            cities=all_cities(),
            provinces=list(PROVINCES),
            regions=regions,
            types=list(ATTRACTION_TYPES),
            popular_cities=list(POPULAR_CITIES),
            city_options=city_options(),
            province_options=province_city_options(),
            total=sum(len(rows) for rows in catalog.values()),
        )

    _TYPE_KEYWORDS: tuple[tuple[str, str], ...] = (
        ("公园|山|湖|海|森林|草原|湿地|峡谷|自然|风景区|滩", "自然生态"),
        ("塔|广场|大厦|观光|地标|中心|矿坑", "现代地标"),
        ("街|商圈|步行街|购物|夜市|商业", "商业休闲"),
        ("寺|庙|古城|古镇|村落|遗址|博物|纪念|历史|宫|陵|村", "历史古迹"),
        ("乐园|游乐|主题|滑雪|水上|度假区", "主题游乐"),
        ("教堂|清真|佛|道观", "宗教文化"),
        ("小镇|园区|综合体|营地", "文旅综合体"),
        ("展览|馆|艺术|科技|文化中心", "文博展馆"),
    )

    @classmethod
    def _map_type(cls, text: str) -> str:
        for pattern, kind in cls._TYPE_KEYWORDS:
            if re.search(pattern, text):
                return kind
        return "自然生态"

    def build_online_items(
        self, city: str, pois: list[dict[str, Any]], source: str, kind: str = ""
    ) -> tuple[list[AttractionItem], str]:
        """把联网检索到的真实 POI 转成景点卡片，替代「暂未收录」通用模板。"""
        names = [str(poi.get("name") or "").strip() for poi in pois if poi.get("name")]
        route = " → ".join(names[:5]) or f"{city}核心景区 → 周边餐饮 → 返程"
        items: list[AttractionItem] = []
        for index, poi in enumerate(pois[:12]):
            name = str(poi.get("name") or "").strip()
            if not name:
                continue
            intro = str(poi.get("intro") or "")[:180].strip()
            kind_guess = self._map_type(f"{name} {intro}")
            entry = {
                "name": name,
                "type": kind_guess,
                "rating": 78,
                "intro": intro or f"{city}的{name}，出发前请核实开放时间与预约规则。",
                "route": route,
                "hours": "半天",
                "best_time": "出发前查看当地天气",
                "image": poi.get("image") or None,
            }
            items.append(self._to_item(city, index, entry))
        if kind:
            items = [item for item in items if item.type == kind]
        return items, source

    async def enhance_legs(
        self, items: list[AttractionItem], city: str,
        pois: list[dict[str, Any]] | None = None,
    ) -> None:
        """有外部数据时用真实地铁站点 / 高德路径规划替换估算段；失败保留估算。"""
        if not items or not geo_provider.online_enabled():
            return
        coords = {
            str(poi.get("name") or ""): str(poi.get("location") or "")
            for poi in (pois or []) if poi.get("location")
        }
        station_cache: dict[str, tuple[list[str], str]] = {}
        for item in items:
            steps = self._route_steps(item.route)
            for index, leg in enumerate(item.route_legs[:4]):
                if leg.mode == "地铁" and leg.line and (
                    leg.line in station_cache or len(station_cache) < 2
                ):
                    if leg.line not in station_cache:
                        station_cache[leg.line] = await geo_provider.metro_stations(city, leg.line)
                    stations, source = station_cache[leg.line]
                    if len(stations) >= 4:
                        span = min(3, len(stations) - 1)
                        offset = (index * 2) % max(1, len(stations) - span)
                        start, end = stations[offset], stations[offset + span]
                        duration = span * 2 + 6
                        label = "高德地图" if source == "amap" else "维基百科"
                        leg.from_station = start
                        leg.to_station = end
                        leg.stops = span
                        leg.duration_min = duration
                        leg.source = source
                        leg.text = (
                            f"{leg.line} {start} → {end}，共 {span} 站，约 {duration} 分钟"
                            f"（含进出站与候车 · 站点来自{label}）"
                        )
                elif coords and settings.AMAP_WEB_API_KEY.strip():
                    origin = coords.get(steps[index] if index < len(steps) else "", "")
                    destination = coords.get(steps[index + 1] if index + 1 < len(steps) else "", "")
                    if not origin or not destination:
                        continue
                    mode_map = {"步行": "walking", "骑行": "riding", "打车": "driving"}
                    plan = await geo_provider.route_plan(
                        origin, destination, mode_map.get(leg.mode, "walking"), city
                    )
                    if plan.get("duration_min"):
                        leg.distance_km = plan["distance_km"]
                        leg.duration_min = plan["duration_min"]
                        leg.source = "amap"
                        leg.text = (
                            f"{leg.mode}约 {plan['distance_km']:.1f} 公里 · "
                            f"约 {plan['duration_min']} 分钟（高德路径规划）"
                        )

    def _generic_items(self, city: str) -> list[AttractionItem]:
        """未收录地区：按 8 个类型给出明确标注的通用建议。"""
        items = []
        for index, kind in enumerate(ATTRACTION_TYPES):
            items.append(
                AttractionItem(
                    id=f"{city}-generic-{index}",
                    city=city,
                    name=f"{city} · {kind}代表性去处",
                    type=kind,
                    rating=70,
                    intro=(
                        f"暂未收录 {city} 的「{kind}」详细资料，"
                        "建议以当地文旅官方渠道核实具体名称、开放时间与票价后再安排。"
                    ),
                    route="城市官方文旅推荐线路 → 核心景区 → 周边餐饮与休息点 → 返程",
                    hours="半天",
                    best_time="出发前查看当地天气",
                    detail=(
                        f"目前知识库暂未收录 {city} 的「{kind}」具体景点。"
                        f"{_TYPE_ADVICE.get(kind, '')}。"
                        "建议查询当地文旅局公布的 A 级景区名录，或切换到所属省份查看代表景点。"
                    ),
                    highlights=["官方推荐线路", "核心景区", "周边餐饮与休息"],
                    route_legs=self._build_route_legs(
                        city, self._route_steps("城市官方文旅推荐线路 → 核心景区 → 周边餐饮与休息点 → 返程")
                    ),
                    tips=[
                        _TYPE_ADVICE.get(kind, ""),
                        "通用建议，具体名称与票价以官方信息为准",
                    ],
                )
            )
        return items

    def search(self, city: str, attraction_type: str = "") -> AttractionListResponse:
        normalized = _normalize_city(city)
        catalog = self._load_catalog()
        key = normalized if normalized in catalog else ""
        if not key:
            for candidate in catalog:
                if candidate in normalized or normalized in candidate:
                    key = candidate
                    break

        if key:
            metro_lines: list[str] = []
            try:
                from app.services import graph_service
                metro_lines = graph_service.travel_context(normalized).get("subway_lines") or []
            except Exception:
                metro_lines = []
            items = [
                self._to_item(key, index, entry, metro_lines)
                for index, entry in enumerate(catalog.get(key) or [])
            ]
            matched = True
            source = "内置景点知识库"
        else:
            items = self._generic_items(normalized or city)
            matched = False
            source = "通用建议（暂未收录该地区，可输入所属省份查询）"

        if attraction_type:
            items = [item for item in items if item.type == attraction_type]
        items.sort(key=lambda item: -item.rating)

        return AttractionListResponse(
            city=normalized or city,
            matched=matched,
            type=attraction_type,
            total=len(items),
            items=items,
            source=source,
        )

    @staticmethod
    async def _custom_image_api(name: str, city: str = "") -> str | None:
        """图源零：用户配置的授权图搜 API（如企业图片库 / 搜索服务）。"""
        template = settings.ATTRACTION_IMAGE_API_URL.strip()
        if not template:
            return None
        query = quote(f"{city} {name}" if city and city != name else name)
        url = template.replace("{query}", query)
        headers = {"Accept": "application/json"}
        if settings.ATTRACTION_IMAGE_API_KEY.strip():
            headers["Authorization"] = f"Bearer {settings.ATTRACTION_IMAGE_API_KEY.strip()}"
        try:
            async with httpx.AsyncClient(timeout=2.0, follow_redirects=True) as client:
                response = await client.get(url, headers=headers)
                if response.status_code != 200:
                    return None
                data = response.json()
                if isinstance(data, str):
                    return data if data.startswith("http") else None
                if isinstance(data, dict):
                    candidate = (
                        data.get("url")
                        or (data.get("data") or {}).get("url")
                        or ((data.get("items") or [{}])[0].get("url") if isinstance(data.get("items"), list) and data["items"] else None)
                    )
                    if isinstance(candidate, str) and candidate.startswith("http"):
                        return candidate
        except Exception:
            return None
        return None

    @staticmethod
    async def _commons_thumbnail(name: str, city: str = "") -> str | None:
        """图源一：Wikimedia Commons 按「城市 + 景点」逐条检索，结果随景点变化。"""
        query = f"{city} {name}" if city and city != name else name
        try:
            async with httpx.AsyncClient(timeout=1.5, follow_redirects=True) as client:
                response = await client.get(
                    "https://commons.wikimedia.org/w/api.php",
                    params={
                        "action": "query", "generator": "search",
                        "gsrsearch": query, "gsrnamespace": 6, "gsrlimit": 3,
                        "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 640,
                        "format": "json",
                    },
                    headers={"User-Agent": "ZhiyouAgent/0.4 (travel assistant)"},
                )
                if response.status_code != 200:
                    return None
                pages = (response.json().get("query") or {}).get("pages") or {}
                for page in pages.values():
                    info = (page.get("imageinfo") or [{}])[0]
                    url = info.get("thumburl") or info.get("url")
                    if isinstance(url, str) and url.startswith("https://"):
                        return url
        except Exception:
            return None
        return None

    @staticmethod
    async def _wiki_thumbnail(name: str) -> str | None:
        """图源一：维基百科摘要接口（海外网络可用时优先）。"""
        global _wiki_failures, _wiki_disabled
        try:
            async with httpx.AsyncClient(timeout=0.8, follow_redirects=True) as client:
                response = await client.get(
                    f"https://zh.wikipedia.org/api/rest_v1/page/summary/{quote(name)}",
                    headers={"User-Agent": "ZhiyouAgent/0.3 (travel assistant)"},
                )
                if response.status_code == 200:
                    data = response.json()
                    url = (
                        (data.get("thumbnail") or {}).get("source")
                        or (data.get("originalimage") or {}).get("source")
                    )
                    if url:
                        return url
        except Exception:
            pass
        _wiki_failures += 1
        if _wiki_failures >= 3:
            _wiki_disabled = True
        return None

    @staticmethod
    async def _bing_thumbnail(name: str, city: str = "") -> str | None:
        """图源二：必应图片搜索页，提取真实景点缩略图（国内网络可达）。

        拼接「城市 + 景点」作为关键词，避免跨城市同名景点图片混淆。
        """
        query = f"{city} {name}" if city and city != name else name
        try:
            async with httpx.AsyncClient(timeout=1.5, follow_redirects=True) as client:
                response = await client.get(
                    "https://cn.bing.com/images/search",
                    params={"q": f"{query} 景点"},
                    headers={
                        "User-Agent": (
                            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 Chrome/120 Safari/537.36"
                        )
                    },
                )
                if response.status_code != 200:
                    return None
                # 解析每张图片卡片 m="{...}" 里的 murl，避免取到页面头部通用图
                for match in re.finditer(r'\bm="([^"]+)"', response.text):
                    raw = unescape(match.group(1)).replace("&quot;", '"')
                    try:
                        data = json.loads(raw)
                    except (json.JSONDecodeError, TypeError):
                        continue
                    url = data.get("murl") or data.get("turl")
                    if isinstance(url, str) and url.startswith(("https://", "http://")):
                        return url
                for match in re.finditer(r'"murl"\s*:\s*"(https?://[^"]+)"', response.text):
                    return match.group(1).replace("\\/", "/")
        except Exception:
            return None
        return None

    @staticmethod
    async def _amap_photo(name: str, city: str = "") -> str | None:
        """图源：高德 POI 实景照片（配置 Key 时最精准，图片与景点一一对应）。"""
        if not settings.AMAP_WEB_API_KEY.strip():
            return None
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                response = await client.get(
                    f"{settings.AMAP_WEB_API_BASE_URL.rstrip('/')}/v3/place/text",
                    params={
                        "key": settings.AMAP_WEB_API_KEY.strip(),
                        "keywords": name, "city": city or "", "offset": 3,
                        "page": 1, "extensions": "all", "output": "json",
                    },
                )
                if response.status_code != 200:
                    return None
                pois = (response.json().get("pois") or [])
                for poi in pois:
                    photos = (poi or {}).get("photos") or []
                    if photos and isinstance(photos[0], dict):
                        url = str(photos[0].get("url") or "")
                        if url.startswith("http"):
                            return url
        except Exception:
            return None
        return None

    @classmethod
    async def _resolve_image(cls, name: str, city: str = "") -> str | None:
        """并发检索多个真实图源，按「精确维基词条 → 高德 POI 照片 → Commons → 必应」取首个命中。

        精确词条 / POI 照片与景点一一对应、准确率最高，放在最前；必应关键词
        搜索最易张冠李戴，仅作兜底。并发后单景点耗时约等于最慢图源。
        """
        provider = settings.ATTRACTION_IMAGE_PROVIDER.strip().lower()
        if provider == "off":
            return None
        custom = await cls._custom_image_api(name, city)
        if custom:
            return custom
        tasks = []
        if provider in ("auto", "wikipedia") and not _wiki_disabled:
            tasks.append(cls._wiki_thumbnail(name))
        if provider in ("auto", "amap"):
            tasks.append(cls._amap_photo(name, city))
        if provider in ("auto", "commons"):
            tasks.append(cls._commons_thumbnail(name, city))
        if provider in ("auto", "bing"):
            tasks.append(cls._bing_thumbnail(name, city))
        if not tasks:
            return None
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, str) and result:
                return result
        return None

    async def resolve_image(self, name: str, city: str = "") -> str | None:
        """对外暴露的真实图检索入口，供美食 / 酒店等模块复用同一套图源。"""
        return await self._resolve_image(name, city)

    @staticmethod
    def _image_cache_key(item: AttractionItem) -> str:
        return f"{item.city or ''}|{item.name}"

    @staticmethod
    def _generated_image(item: AttractionItem) -> str:
        """按景点名生成几何/配色都不同的专属代表图（内联 SVG，离线可用）。"""
        seed = sum(ord(char) for char in item.name) % 360
        hue = seed
        top = f"hsl({hue}, 52%, 90%)"
        bottom = f"hsl({(hue + 38) % 360}, 56%, 64%)"
        silhouette = f"hsl({(hue + 185) % 360}, 36%, 30%)"
        peaks = [140 + ((seed * (i + 3) * 17) % 110) for i in range(7)]
        ridge = " ".join(
            f"L{int(i * 107)} {peaks[i]}" for i in range(7)
        )
        buildings = "".join(
            f'<rect x="{70 + i * 92}" y="{190 + (seed * (i + 5) * 13) % 70}" '
            f'width="{34 + (seed + i * 7) % 30}" height="{100 - (seed * (i + 5) * 13) % 70}"/>'
            for i in range(5)
        )
        name = escape(item.name[:16])
        kind = escape(item.type or "景点")
        city = escape(item.city[:10])
        initial = escape(item.name[:1])
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360">'
            f'<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0%" stop-color="{top}"/><stop offset="100%" stop-color="{bottom}"/>'
            '</linearGradient></defs>'
            '<rect width="640" height="360" fill="url(#sky)"/>'
            f'<circle cx="{360 + seed % 220}" cy="{50 + seed % 45}" r="{28 + seed % 22}" fill="#fff6d8" opacity="0.85"/>'
            f'<path d="M0 250 {ridge} L640 250 L640 360 L0 360 Z" fill="{silhouette}" opacity="0.32"/>'
            f'<path d="M0 300 Q160 {250 + seed % 40} 320 290 T640 286 L640 360 L0 360 Z" fill="{silhouette}" opacity="0.5"/>'
            f'<g fill="{silhouette}" opacity="0.82">{buildings}</g>'
            f'<circle cx="576" cy="62" r="26" fill="{silhouette}" opacity="0.5"/>'
            f'<text x="576" y="70" text-anchor="middle" font-size="24" font-weight="700" fill="#fff" font-family="sans-serif">{initial}</text>'
            '<rect x="0" y="292" width="640" height="68" fill="#ffffff" opacity="0.86"/>'
            f'<text x="28" y="326" font-size="27" font-weight="700" fill="#2b2723" font-family="sans-serif">{name}</text>'
            f'<text x="28" y="348" font-size="14" fill="#6b6258" font-family="sans-serif">{city} · {kind} 专属代表图</text>'
            '<rect x="512" y="16" width="106" height="26" rx="13" fill="#ffffff" opacity="0.84"/>'
            '<text x="524" y="34" font-size="12" fill="#e15f27" font-family="sans-serif">专属代表图</text>'
            '</svg>'
        )
        return "data:image/svg+xml;charset=utf-8," + quote(svg, safe="")

    def city_attraction_names(self, city: str) -> list[str]:
        """返回某城市在景点知识库中的景点名列表（与景点卡册一致），供酒店筛选。"""
        normalized = _normalize_city(city)
        catalog = self._load_catalog()
        key = normalized if normalized in catalog else ""
        if not key:
            for candidate in catalog:
                if candidate in normalized or normalized in candidate:
                    key = candidate
                    break
        if not key:
            return []
        return [
            str(entry.get("name") or "").strip()
            for entry in (catalog.get(key) or [])
            if entry.get("name")
        ]

    def _fill_generated(self, items: list[AttractionItem]) -> list[AttractionItem]:
        for item in items:
            if item.image:
                if item.image_source == "none":
                    item.image_source = "real"
            elif settings.ATTRACTION_GENERATED_IMAGE:
                item.image = self._generated_image(item)
                item.image_source = "generated"
        return items

    async def attach_images(self, items: list[AttractionItem]) -> list[AttractionItem]:
        """优先取在线真实图；取不到时生成专属代表图，保证卡片永不空白。"""
        global _image_fail_streak
        if not items:
            return items
        # 内置本地图的景点直接一一对应，无需联网
        for item in items:
            if not item.image and item.name in CURATED_IMAGES:
                item.image = CURATED_IMAGES[item.name]
                item.image_source = "real"
        if not _online_images_enabled() or _image_fail_streak >= 3:
            return self._fill_generated(items)

        pending = [
            item for item in items
            if not item.image and self._image_cache_key(item) not in _image_cache
        ][:20]
        if pending:
            try:
                results = await asyncio.wait_for(
                    asyncio.gather(
                        *[self._resolve_image(item.name, item.city) for item in pending],
                    ),
                    timeout=3.6,
                )
            except Exception:
                results = [None] * len(pending)
            success = 0
            for item, url in zip(pending, results):
                _image_cache[self._image_cache_key(item)] = url
                if url:
                    item.image = url
                    item.image_source = "real"
                    success += 1
            _image_fail_streak = 0 if success else _image_fail_streak + 1

        for item in items:
            key = self._image_cache_key(item)
            if not item.image and _image_cache.get(key):
                item.image = _image_cache[key]
                item.image_source = "real"

        # 关键：图源偶尔会对不同景点返回同一张通用图，同批次去重后其余走专属代表图
        seen_urls: set[str] = set()
        for item in items:
            if not item.image:
                continue
            if item.image.startswith("data:"):
                item.image_source = "generated"
                continue
            if item.image in seen_urls:
                item.image = None
                item.image_source = "none"
            else:
                seen_urls.add(item.image)
                item.image_source = "real"
        return self._fill_generated(items)


attraction_service = AttractionService()