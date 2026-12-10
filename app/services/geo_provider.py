"""外部地理数据提供者：高德 Web 服务（有 Key）+ 维基百科公开 API（无 Key）。

用途：
1. 未收录城市动态检索真实景点（不再只给 8 条通用模板）；
2. 地铁线路站点在线获取，替换内置写死的简化站序；
3. 景点间路径规划（步行 / 骑行 / 驾车 / 公交换乘）得到真实距离与耗时。

所有请求都有超时、缓存与异常降级；失败时返回空，由上层回退内置数据。
测试与离线环境用 ATTRACTION_ONLINE_IMAGES=false 统一关闭外部请求。
"""
from __future__ import annotations

import asyncio
import os
import re
import time
from typing import Any

import httpx

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

_CACHE: dict[str, tuple[float, Any]] = {}
_WIKI_API = (
    settings.GEO_WIKI_API_BASE.strip().rstrip("/")
    or "https://zh.wikipedia.org/w/api.php"
)


def _cache_get(key: str) -> Any | None:
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < max(settings.GEO_CACHE_TTL, 60):
        return hit[1]
    return None


def _cache_set(key: str, value: Any) -> None:
    _CACHE[key] = (time.time(), value)


def online_enabled() -> bool:
    """联网总开关；ATTRACTION_ONLINE_IMAGES=false 会同时关闭景点联网检索。"""
    return (
        settings.GEO_ONLINE_ENABLED
        and os.environ.get("ATTRACTION_ONLINE_IMAGES", "true").strip().lower() == "true"
    )


class GeoProvider:
    @staticmethod
    def online_enabled() -> bool:
        """联网总开关的便捷入口（与模块级函数一致）。"""
        return online_enabled()

    # ---------------- 通用请求 ----------------
    async def _amap(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        key = settings.AMAP_WEB_API_KEY.strip()
        if not key:
            return {}
        query = {**params, "key": key, "output": "json"}
        try:
            async with httpx.AsyncClient(timeout=settings.AMAP_TIMEOUT) as client:
                response = await client.get(
                    f"{settings.AMAP_WEB_API_BASE_URL.rstrip('/')}{path}", params=query
                )
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            logger.warning("高德接口失败 | path=%s | error=%s", path, exc)
            return {}
        if str(data.get("status")) != "1":
            return {}
        return data

    async def _wiki(self, params: dict[str, Any]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                timeout=settings.GEO_TIMEOUT, follow_redirects=True
            ) as client:
                response = await client.get(_WIKI_API, params={**params, "format": "json"})
                response.raise_for_status()
                return response.json()
        except Exception as exc:
            logger.warning("维基百科接口失败 | error=%s", exc)
            return {}

    # ---------------- 1. 未收录城市：检索真实景点 ----------------
    async def search_attractions(self, city: str) -> tuple[list[dict[str, Any]], str]:
        """返回 (景点列表, 数据来源)。有高德 Key 用 POI，否则用维基百科公开检索。"""
        if not online_enabled() or not city.strip():
            return [], ""
        cache_key = f"poi:{city}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        pois: list[dict[str, Any]] = []
        source = ""
        if settings.AMAP_WEB_API_KEY.strip():
            data = await self._amap("/v3/place/text", {
                "keywords": "风景名胜|旅游景点|公园|博物馆|古镇",
                "city": city, "offset": 20, "page": 1, "extensions": "all",
            })
            for poi in data.get("pois") or []:
                if not isinstance(poi, dict):
                    continue
                name = str(poi.get("name") or "").strip()
                if not name:
                    continue
                photos = poi.get("photos") or []
                image = str(photos[0].get("url") or "") if photos and isinstance(photos[0], dict) else ""
                pois.append({
                    "name": name,
                    "intro": str(poi.get("intro") or "")
                    or f"{city}的{str(poi.get('type') or '代表性去处')}，地址：{str(poi.get('address') or '以地图为准')}。",
                    "address": str(poi.get("address") or ""),
                    "location": str(poi.get("location") or ""),
                    "image": image,
                })
            if pois:
                source = "高德地图实时检索"

        if not pois:
            data = await self._wiki({
                "action": "query", "generator": "search",
                "gsrsearch": f"{city} 景点 旅游", "gsrlimit": 12,
                "prop": "extracts|pageimages", "exintro": 1,
                "explaintext": 1, "piprop": "thumbnail", "pithumbsize": 640,
            })
            pages = ((data.get("query") or {}).get("pages") or {})
            for page in pages.values():
                if not isinstance(page, dict):
                    continue
                title = str(page.get("title") or "").strip()
                if not title:
                    continue
                pois.append({
                    "name": title,
                    "intro": (str(page.get("extract") or "")[:220]
                              or f"{city}相关景点：{title}。"),
                    "address": "", "location": "",
                    "image": str(((page.get("thumbnail") or {}).get("source")) or ""),
                })
            if pois:
                source = "维基百科公开数据"

        result = (pois[:12], source)
        _cache_set(cache_key, result)
        return result

    # ---------------- 2. 地铁线路站点：在线获取，不再写死 ----------------
    async def metro_stations(self, city: str, line: str) -> tuple[list[str], str]:
        """返回 (站点顺序, 来源)；高德公交线路优先，维基百科条目兜底。"""
        if not online_enabled():
            return [], ""
        cache_key = f"metro:{city}:{line}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        stations: list[str] = []
        source = ""
        if settings.AMAP_WEB_API_KEY.strip():
            data = await self._amap("/v3/bus/linename", {
                "keywords": line, "city": city, "offset": 5, "page": 1,
            })
            for bus in data.get("buslines") or []:
                if not isinstance(bus, dict):
                    continue
                stops = bus.get("busstops") or []
                names = [
                    str(stop.get("name") or "").strip()
                    for stop in stops if isinstance(stop, dict) and str(stop.get("name") or "").strip()
                ]
                if len(names) >= 4:
                    stations = names
                    source = "amap"
                    break
        if not stations:
            number = re.sub(r"[^0-9]", "", line) or line
            candidates = [
                f"{city}轨道交通{number}号线",
                f"{city}地铁{number}号线",
            ]
            pages = await asyncio.gather(
                *[
                    self._wiki({"action": "parse", "page": page, "prop": "wikitext"})
                    for page in candidates
                ],
                return_exceptions=True,
            )
            for data in pages:
                if not isinstance(data, dict):
                    continue
                text = str(((data.get("parse") or {}).get("wikitext") or {}).get("*") or "")
                found = re.findall(r"[\u4e00-\u9fa5A-Za-z0-9]{1,10}站", text)
                unique = list(dict.fromkeys(found))
                if len(unique) >= 4:
                    stations = unique[:30]
                    source = "wikipedia"
                    break
        result = (stations, source)
        _cache_set(cache_key, result)
        return result

    # ---------------- 3. 路径规划：真实距离 / 耗时 / 换乘站 ----------------
    async def route_plan(
        self, origin: str, destination: str, mode: str = "walking", city: str = ""
    ) -> dict[str, Any]:
        """高德路径规划；无 Key 或无坐标返回空。mode: walking/riding/driving/transit。"""
        if not settings.AMAP_WEB_API_KEY.strip() or not origin or not destination:
            return {}
        paths = {
            "walking": "/v3/direction/walking",
            "riding": "/v3/direction/riding",
            "driving": "/v3/direction/driving",
            "transit": "/v3/direction/transit/integrated",
        }
        path = paths.get(mode)
        if not path:
            return {}
        params: dict[str, Any] = {"origin": origin, "destination": destination}
        if mode == "transit" and city:
            params["city"] = city
        data = await self._amap(path, params)
        if mode == "transit":
            transits = ((data.get("route") or {}).get("transits") or [])
            if not transits:
                return {}
            first = transits[0]
            segments: list[dict[str, str]] = []
            for bus in (first.get("segments") or []):
                if not isinstance(bus, dict) or not bus.get("bus"):
                    continue
                buslines = (bus.get("bus") or {}).get("buslines") or []
                if not buslines:
                    continue
                item = buslines[0]
                segments.append({
                    "line": str(item.get("name") or ""),
                    "from_station": str((item.get("departure_stop") or {}).get("name") or ""),
                    "to_station": str((item.get("arrival_stop") or {}).get("name") or ""),
                    "stops": str(item.get("via_num") or ""),
                })
            return {
                "duration_min": round(int(first.get("duration") or 0) / 60),
                "distance_km": round(int(first.get("distance") or 0) / 1000, 1),
                "segments": segments,
                "source": "amap",
            }
        routes = (data.get("route") or {}).get("paths") or []
        if not routes:
            return {}
        first = routes[0]
        return {
            "duration_min": max(1, round(int(first.get("duration") or 0) / 60)),
            "distance_km": round(int(first.get("distance") or 0) / 1000, 1),
            "segments": [],
            "source": "amap",
        }


geo_provider = GeoProvider()
