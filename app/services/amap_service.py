"""高德地图 Web 服务封装：POI 搜索 + 天气查询，为行程生成提供真实数据。

未配置 AMAP_WEB_API_KEY 或调用失败时自动降级，不阻断 LLM 生成方案。
"""
from __future__ import annotations

from typing import Any

import httpx

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

_PREFERENCE_KEYWORDS: dict[str, str] = {
    "美食": "特色餐厅|小吃",
    "自然风光": "风景区|公园",
    "人文": "博物馆|历史古迹",
    "休闲": "咖啡馆|温泉",
}


class AmapService:
    """高德 Web 服务客户端（全部调用失败时返回空上下文）。"""

    def __init__(self, *, api_key: str, base_url: str, timeout: int) -> None:
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.enabled = bool(self.api_key)

    def _build_keywords(self, preferences: Any) -> str:
        prefs = preferences if isinstance(preferences, list) else [preferences]
        keywords = [
            _PREFERENCE_KEYWORDS[str(pref)]
            for pref in prefs
            if str(pref) in _PREFERENCE_KEYWORDS
        ]
        return "|".join(keywords[:3]) or "景点|餐厅"

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        """发起一次高德 API 请求；日志中不输出 key。"""
        if not self.enabled:
            return {}
        query = {**params, "key": self.api_key, "output": "json"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(f"{self.base_url}{path}", params=query)
                response.raise_for_status()
                data: dict[str, Any] = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("高德接口调用失败 | path=%s | error=%s", path, exc)
            return {}
        if str(data.get("status")) != "1":
            logger.warning(
                "高德接口返回异常 | path=%s | info=%s", path, data.get("info")
            )
            return {}
        return data

    async def _weather(self, city: str) -> dict[str, Any]:
        """先地理编码取 adcode，再查实况天气。"""
        geo = await self._get("/v3/geocode/geo", {"address": city})
        geocodes = geo.get("geocodes") or []
        adcode = geocodes[0].get("adcode") if geocodes else ""
        if not adcode:
            return {}
        weather = await self._get(
            "/v3/weather/weatherInfo", {"city": adcode, "extensions": "base"}
        )
        lives = weather.get("lives") or []
        if not lives:
            return {}
        live = lives[0]
        return {
            "weather": live.get("weather", ""),
            "temperature": live.get("temperature", ""),
            "winddirection": live.get("winddirection", ""),
            "windpower": live.get("windpower", ""),
            "reporttime": live.get("reporttime", ""),
        }

    async def weather(self, city: str) -> dict[str, Any]:
        """单个 Agent 工具：查询实况天气（enrich 的天气部分，供 function calling 独立调用）。"""
        if not self.enabled or not city.strip():
            return {"enabled": False, "reason": "未配置 AMAP_WEB_API_KEY，已跳过天气查询"}
        live = await self._weather(city)
        return {
            "enabled": True,
            "source": "amap",
            "city": city,
            **live,
            "reason": "" if live else "实况天气暂不可用",
        }

    async def search_pois(
        self, city: str, preferences: Any = None, indoor: bool = False
    ) -> dict[str, Any]:
        """单个 Agent 工具：检索 POI；``indoor`` 由模型看过天气观测后决定。"""
        if not self.enabled or not city.strip():
            return {"enabled": False, "reason": "未配置 AMAP_WEB_API_KEY，已跳过 POI 检索", "pois": []}
        keywords = "博物馆|室内展馆|文化场馆" if indoor else self._build_keywords(preferences)
        poi_data = await self._get(
            "/v3/place/text",
            {"keywords": keywords, "city": city, "offset": 8, "page": 1, "extensions": "base"},
        )
        pois = [
            {
                "name": poi.get("name", ""),
                "address": poi.get("address", ""),
                "type": poi.get("type", ""),
                "location": poi.get("location", ""),
            }
            for poi in (poi_data.get("pois") or [])[:8]
            if isinstance(poi, dict)
        ]
        return {
            "enabled": True,
            "source": "amap",
            "city": city,
            "indoor": bool(indoor),
            "keywords": keywords,
            "pois": pois,
        }


amap_service = AmapService(
    api_key=settings.AMAP_WEB_API_KEY,
    base_url=settings.AMAP_WEB_API_BASE_URL,
    timeout=settings.AMAP_TIMEOUT,
)
