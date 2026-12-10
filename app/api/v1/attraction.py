"""景点介绍接口：筛选项与城市景点列表。"""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Query

from app.exceptions import BadRequestError
from app.schemas.attraction import AttractionListResponse, AttractionOptionsResponse
from app.services.attraction_service import ATTRACTION_TYPES, attraction_service
from app.services.geo_provider import geo_provider

router = APIRouter(prefix="/attractions", tags=["attraction"])


@router.get(
    "/options",
    response_model=AttractionOptionsResponse,
    summary="景点介绍筛选项（城市、类型）",
)
async def get_attraction_options() -> AttractionOptionsResponse:
    return attraction_service.options()


@router.get(
    "",
    response_model=AttractionListResponse,
    summary="按城市与景点类型查询推荐景点",
)
async def list_attractions(
    city: str = Query(..., min_length=1, max_length=30),
    attraction_type: str | None = Query(default=None, alias="type"),
) -> AttractionListResponse:
    kind = (attraction_type or "").strip()
    if kind and kind not in ATTRACTION_TYPES:
        raise BadRequestError("不支持的景点类型")
    result = attraction_service.search(city, kind)
    online_pois: list[dict[str, Any]] = []
    # 内置知识库未收录时联网检索真实景点（高德 POI 优先，维基百科兜底）
    if not result.matched:
        pois, online_source = await geo_provider.search_attractions(result.city)
        if pois:
            items, source = attraction_service.build_online_items(
                result.city, pois, online_source, kind
            )
            if items:
                result.items = items
                result.matched = True
                result.source = source
                result.total = len(items)
                online_pois = pois
    # 已收录城市同样尝试在线获取地铁站点 / 高德路径，限时避免拖慢响应
    try:
        await asyncio.wait_for(
            attraction_service.enhance_legs(result.items, result.city, online_pois),
            timeout=2.5,
        )
    except Exception:
        pass
    await attraction_service.attach_images(result.items)
    return result
