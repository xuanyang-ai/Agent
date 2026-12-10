"""美食攻略服务：按城市推荐当地美食（名称 / 介绍 / 推荐指数 / 做法 / 图片）。

知识库来自 app/data/foods.json（离线可用）；图片优先复用景点模块的真实图
源（精确维基词条 / 高德 POI / Commons / 必应），离线时由前端生成代表图兜底。
"""
from __future__ import annotations

import asyncio
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import BASE_DIR
from app.schemas.life import FoodItem, FoodListResponse, FoodOptionsResponse
from app.services.attraction_service import attraction_service
from app.services.geo_provider import geo_provider
from app.services.region_service import all_cities, province_city_options
from app.utils.logger import get_logger

logger = get_logger(__name__)

FOODS_PATH = BASE_DIR / "app" / "data" / "foods.json"

POPULAR_FOOD_CITIES: tuple[str, ...] = (
    "上海", "北京", "成都", "杭州", "西安", "广州",
    "重庆", "苏州", "大理", "三亚", "厦门", "南京",
)

_CITY_SUFFIXES = (
    "维吾尔自治区", "壮族自治区", "回族自治区", "特别行政区",
    "自治区", "自治州", "地区", "省", "市", "县", "区",
)


@lru_cache(maxsize=1)
def load_foods() -> dict[str, list[dict[str, Any]]]:
    try:
        data = json.loads(FOODS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("美食知识库读取失败 | error=%s", exc)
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


class FoodService:
    def options(self) -> FoodOptionsResponse:
        catalog = load_foods()
        categories: list[str] = []
        for rows in catalog.values():
            for row in rows:
                kind = str(row.get("category") or "")
                if kind and kind not in categories:
                    categories.append(kind)
        return FoodOptionsResponse(
            cities=all_cities(),
            popular_cities=list(POPULAR_FOOD_CITIES),
            categories=categories,
            province_options=province_city_options(),
            total=sum(len(rows) for rows in catalog.values()),
        )

    def search(self, city: str) -> FoodListResponse:
        normalized = _normalize_city(city)
        catalog = load_foods()
        key = normalized if normalized in catalog else ""
        if not key:
            for candidate in catalog:
                if candidate in normalized or normalized in candidate:
                    key = candidate
                    break

        if key:
            items = [
                FoodItem(
                    id=f"{key}-{index}",
                    city=key,
                    name=str(row.get("name") or ""),
                    category=str(row.get("category") or "特色小吃"),
                    rating=int(row.get("rating") or 80),
                    intro=str(row.get("intro") or ""),
                    recipe=str(row.get("recipe") or ""),
                    tips=[str(t) for t in (row.get("tips") or [])],
                )
                for index, row in enumerate(catalog.get(key) or [])
                if row.get("name")
            ]
            matched = True
            source = "内置美食知识库"
        else:
            items = []
            matched = False
            source = "暂未收录该城市美食，可切换热门城市查看"

        items.sort(key=lambda item: -item.rating)
        return FoodListResponse(
            city=normalized or city,
            matched=matched,
            total=len(items),
            items=items,
            source=source,
        )

    async def attach_images(self, items: list[FoodItem]) -> list[FoodItem]:
        """联网时为美食补真实图；离线保持 image=None 由前端生成代表图。"""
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


food_service = FoodService()
