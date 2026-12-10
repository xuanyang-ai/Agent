"""酒店Link服务：按城市 + 景点推荐附近酒店（名称 / 图片 / 星级 / 指数 / 距离 / 交通）。

酒店池来自 app/data/hotels.json（离线可用）；可筛选景点与景点卡册保持一致
（attraction_service.city_attraction_names）。距离与推荐交通按「景点+酒店」
确定性推算并标注为参考值；配置高德 Key 时可进一步用 POI 实景照片补图。
携程 / 美团等平台没有面向个人开发者的免授权公开接口，本项目不抓取，
酒店图片走自有图源（维基 / 高德 / Commons / 必应）或前端代表图兜底。
"""
from __future__ import annotations

import asyncio
import json
from functools import lru_cache
from typing import Any

from app.config import BASE_DIR
from app.schemas.life import HotelItem, HotelListResponse, HotelOptionsResponse
from app.services.attraction_service import attraction_service
from app.services.geo_provider import geo_provider
from app.services.region_service import all_cities, province_city_options
from app.utils.logger import get_logger

logger = get_logger(__name__)

HOTELS_PATH = BASE_DIR / "app" / "data" / "hotels.json"

POPULAR_HOTEL_CITIES: tuple[str, ...] = (
    "上海", "北京", "成都", "杭州", "西安", "广州",
    "重庆", "苏州", "大理", "三亚", "厦门", "南京",
)

_CITY_SUFFIXES = (
    "维吾尔自治区", "壮族自治区", "回族自治区", "特别行政区",
    "自治区", "自治州", "地区", "省", "市", "县", "区",
)


@lru_cache(maxsize=1)
def load_hotels() -> dict[str, list[dict[str, Any]]]:
    try:
        data = json.loads(HOTELS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("酒店知识库读取失败 | error=%s", exc)
        return {}


def _normalize_city(city: str) -> str:
    text = " ".join((city or "").split())
    for prefix in ("想去", "前往", "去", "到"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    for suffix in _CITY_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)]
            break
    return text.strip("，,。.!！~ ")


def _seed(*parts: str) -> int:
    return sum(ord(char) for char in "|".join(parts))


def _distance_and_transport(attraction: str, hotel: str) -> tuple[float, str, str]:
    """按「景点+酒店」确定性推算参考距离与推荐交通（界面已标注为参考值）。"""
    seed = _seed(attraction, hotel)
    distance = round(0.3 + (seed % 47) / 10, 1)
    if distance < 1.0:
        mode = "步行"
        minutes = max(5, round(distance / 5 * 60))
        detail = f"步行约 {distance:.1f} 公里 · 约 {minutes} 分钟"
    elif distance < 2.5:
        mode = "骑行"
        minutes = max(6, round(distance / 12 * 60))
        detail = f"骑行约 {distance:.1f} 公里 · 约 {minutes} 分钟"
    elif distance < 4.0:
        mode = "地铁"
        minutes = 12 + seed % 10
        detail = f"地铁约 {minutes} 分钟（含进出站与候车）"
    else:
        mode = "打车"
        minutes = max(10, round(distance / 30 * 60))
        detail = f"打车约 {distance:.1f} 公里 · 约 {minutes} 分钟"
    return distance, mode, detail


class HotelService:
    def options(self, city: str = "") -> HotelOptionsResponse:
        catalog = load_hotels()
        attractions = (
            attraction_service.city_attraction_names(_normalize_city(city))
            if city.strip()
            else []
        )
        return HotelOptionsResponse(
            cities=all_cities(),
            popular_cities=list(POPULAR_HOTEL_CITIES),
            attractions=attractions,
            province_options=province_city_options(),
            total=sum(len(rows) for rows in catalog.values()),
        )

    def search(self, city: str, attraction: str = "") -> HotelListResponse:
        normalized = _normalize_city(city)
        catalog = load_hotels()
        key = normalized if normalized in catalog else ""
        if not key:
            for candidate in catalog:
                if candidate in normalized or normalized in candidate:
                    key = candidate
                    break

        attractions = attraction_service.city_attraction_names(key or normalized)
        target_attraction = attraction.strip()
        if not target_attraction and attractions:
            target_attraction = attractions[0]

        if key:
            pool = catalog.get(key) or []
            items: list[HotelItem] = []
            for index, row in enumerate(pool):
                name = str(row.get("name") or "")
                if not name:
                    continue
                distance, mode, detail = _distance_and_transport(
                    target_attraction, name
                )
                items.append(
                    HotelItem(
                        id=f"{key}-{index}",
                        city=key,
                        attraction=target_attraction,
                        name=name,
                        star=int(row.get("star") or 3),
                        rating=int(row.get("rating") or 80),
                        price_level=str(row.get("price_level") or ""),
                        intro=str(row.get("intro") or ""),
                        distance_km=distance,
                        transport=mode,
                        transport_detail=detail,
                    )
                )
            items.sort(key=lambda item: item.distance_km)
            matched = True
            source = "内置酒店知识库（距离 / 交通为参考值）"
        else:
            items = []
            matched = False
            source = "暂未收录该城市酒店，可切换热门城市查看"

        return HotelListResponse(
            city=normalized or city,
            attraction=target_attraction,
            matched=matched,
            total=len(items),
            items=items,
            source=source,
        )

    async def attach_images(self, items: list[HotelItem]) -> list[HotelItem]:
        """联网时为酒店补真实图；离线保持 image=None 由前端生成代表图。"""
        if not geo_provider.online_enabled():
            return items
        pending = [item for item in items if not item.image][:12]
        if not pending:
            return items
        try:
            results = await asyncio.wait_for(
                asyncio.gather(
                    *[
                        attraction_service.resolve_image(item.name, item.city)
                        for item in pending
                    ],
                ),
                timeout=3.0,
            )
        except Exception:
            return items
        for item, url in zip(pending, results):
            if isinstance(url, str) and url:
                item.image = url
                item.image_source = "real"
        return items


hotel_service = HotelService()
