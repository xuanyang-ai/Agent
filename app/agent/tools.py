"""标准 function calling 的工具定义、执行器与跨轮缓存。

工具名 / 参数与项目已有服务一一对应（见 README 13.1 的契约说明）：
    get_weather   -> AmapService.weather          (/v3/geocode/geo + /v3/weather/weatherInfo)
    search_pois   -> AmapService.search_pois      (/v3/place/text)
    search_guides -> graph_service.travel_context (本地 SQLite 攻略图谱)
    search_trains -> transport_tool.query         (授权交通接口，name=search_trains)

缓存是进程级单例，因而跨 HTTP 请求 / 跨会话轮次生效；key 只取该工具真正依赖的字段，
budget / travelers / days 不进入任何 key —— 改预算不该触发工具重查。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from app.config import settings
from app.services import graph_service
from app.services.amap_service import amap_service
from app.services.transport_tool import transport_tool

# OpenAI 兼容协议的 tools 参数（function calling 标准 JSON Schema）
TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询目的地实况天气。规划前应先调用，天气结果决定后续安排室内还是户外。",
            "parameters": {
                "type": "object",
                "properties": {
                    "destination": {"type": "string", "description": "目的地城市"},
                    "start_date": {"type": "string", "description": "出行日期 YYYY-MM-DD，用于标记与缓存"},
                },
                "required": ["destination"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_pois",
            "description": "按偏好检索真实 POI；indoor=true 时检索室内博物馆/展馆，用于雨天方案。",
            "parameters": {
                "type": "object",
                "properties": {
                    "destination": {"type": "string", "description": "目的地城市"},
                    "preferences": {"type": "array", "items": {"type": "string"}, "description": "偏好列表"},
                    "indoor": {"type": "boolean", "description": "是否只检索室内景点，应由天气观测决定"},
                },
                "required": ["destination"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_guides",
            "description": "从攻略知识图谱检索景点实体、关系与地铁换乘，用于串联行程。",
            "parameters": {
                "type": "object",
                "properties": {
                    "destination": {"type": "string", "description": "目的地城市"},
                    "preferences": {"type": "array", "items": {"type": "string"}, "description": "偏好列表"},
                },
                "required": ["destination"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_trains",
            "description": "查询授权交通接口的真实班次；未授权时返回 enabled=false，绝不虚构车次。",
            "parameters": {
                "type": "object",
                "properties": {
                    "departure_city": {"type": "string", "description": "出发城市"},
                    "destination": {"type": "string", "description": "到达城市"},
                    "start_date": {"type": "string", "description": "出行日期 YYYY-MM-DD"},
                },
                "required": ["departure_city", "destination", "start_date"],
            },
        },
    },
]

TOOL_LABELS: dict[str, str] = {
    "get_weather": "实况天气",
    "search_pois": "POI 检索",
    "search_guides": "攻略图谱",
    "search_trains": "真实班次",
}

# 缓存 key 的作用域：只放真正影响该工具结果的字段
TOOL_DEPENDENCIES: dict[str, tuple[str, ...]] = {
    "get_weather": ("destination", "start_date"),
    "search_pois": ("destination", "preferences", "indoor"),
    "search_guides": ("destination", "preferences"),
    "search_trains": ("departure_city", "destination", "start_date"),
}

_BASE_TTL = max(settings.AGENT_TOOL_CACHE_TTL, 1)
TOOL_TTLS: dict[str, float] = {
    "get_weather": float(_BASE_TTL),          # 实况天气：默认 30 分钟
    "search_pois": 86400.0,                   # POI 相对稳定
    "search_guides": 86400.0,                 # 本地攻略库按内容更新
    "search_trains": float(max(_BASE_TTL // 3, 60)),  # 班次/余票变化快
}


class ToolCache:
    """跨轮 TTL 缓存：单进程 dict，asyncio 单线程下无需加锁。"""

    def __init__(
        self,
        *,
        enabled: bool | None = None,
        ttl: dict[str, float] | None = None,
        clock=None,
    ) -> None:
        self.enabled = True if enabled is None else enabled
        self.ttl = dict(ttl or TOOL_TTLS)
        self._clock = clock or time.time
        self._entries: dict[str, tuple[float, dict[str, Any]]] = {}

    @staticmethod
    def key(name: str, arguments: dict[str, Any]) -> str:
        scope = {
            field_name: arguments.get(field_name, "")
            for field_name in TOOL_DEPENDENCIES.get(name, ())
        }
        return name + "|" + json.dumps(scope, ensure_ascii=False, sort_keys=True, default=str)

    @property
    def active(self) -> bool:
        """AGENT_CACHE_MODE=full 时关闭工具缓存（对照基线）。"""
        return self.enabled and settings.AGENT_CACHE_MODE.strip().lower() != "full"

    def get(self, name: str, arguments: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        if not self.active:
            return None, "miss"
        entry = self._entries.get(self.key(name, arguments))
        if entry is None:
            return None, "miss"
        created_at, payload = entry
        ttl = self.ttl.get(name, 0)
        if ttl > 0 and self._clock() - created_at > ttl:
            return None, "stale"
        return payload, "hit"

    def put(self, name: str, arguments: dict[str, Any], payload: dict[str, Any]) -> None:
        if self.active:
            self._entries[self.key(name, arguments)] = (self._clock(), dict(payload))

    def invalidate(self, name: str | None = None) -> int:
        """让某工具（或全部）的缓存立即失效，用于数据过期 / 强制刷新。"""
        if name is None:
            count = len(self._entries)
            self._entries.clear()
            return count
        keys = [key for key in self._entries if key.startswith(name + "|")]
        for key in keys:
            del self._entries[key]
        return len(keys)

    @property
    def size(self) -> int:
        return len(self._entries)


tool_cache = ToolCache()


@dataclass
class ToolResult:
    name: str
    arguments: dict[str, Any]
    payload: dict[str, Any]
    cache: str  # miss | hit | stale
    summary: str


@dataclass
class ToolExecutor:
    """执行标准 tool_calls；统计本轮真实调用 / 命中 / 过期，并留一份给前端的轨迹。"""

    amap: Any = None
    cache: ToolCache | None = None
    graph: Any = None
    transport: Any = None
    calls: int = 0
    hits: int = 0
    stale: int = 0
    trace: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.amap = self.amap or amap_service
        self.cache = self.cache or tool_cache
        self.graph = self.graph or graph_service
        self.transport = self.transport or transport_tool

    async def _invoke(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "get_weather":
            return await self.amap.weather(str(arguments.get("destination") or ""))
        if name == "search_pois":
            return await self.amap.search_pois(
                str(arguments.get("destination") or ""),
                arguments.get("preferences") or [],
                bool(arguments.get("indoor")),
            )
        if name == "search_guides":
            if not settings.GRAPH_RAG_ENABLED:
                return {"enabled": False, "reason": "GRAPH_RAG_ENABLED=false"}
            destination = str(arguments.get("destination") or "")
            return self.graph.travel_context(
                destination,
                {"destination": destination, "preferences": arguments.get("preferences") or []},
            )
        if name == "search_trains":
            return await self.transport.query(
                str(arguments.get("departure_city") or ""),
                str(arguments.get("destination") or ""),
                str(arguments.get("start_date") or ""),
            )
        return {"enabled": False, "reason": f"未知工具：{name}"}

    @staticmethod
    def summarize(name: str, payload: dict[str, Any]) -> str:
        if name == "get_weather":
            weather = payload.get("weather") or payload.get("reason") or "暂无实况天气"
            return f"{payload.get('city', '')} {weather}"
        if name == "search_pois":
            pois = payload.get("pois") or []
            names = "、".join(str(item.get("name", "")) for item in pois[:2] if isinstance(item, dict))
            kind = "室内" if payload.get("indoor") else "常规"
            return f"{kind} POI {len(pois)} 个" + (f"：{names}" if names else "")
        if name == "search_guides":
            return f"{payload.get('entity_count', 0)} 实体 / {payload.get('relation_count', 0)} 关系"
        if name == "search_trains":
            trains = payload.get("trains") or []
            return f"真实班次 {len(trains)} 条" if trains else str(payload.get("reason") or "无可用班次")
        return str(payload.get("reason") or "已执行")

    async def execute(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        cache = self.cache or tool_cache
        payload, status = cache.get(name, arguments)
        if status == "hit":
            self.hits += 1
        else:
            if status == "stale":
                self.stale += 1
            try:
                payload = await self._invoke(name, arguments)
            except Exception as exc:  # 外部接口失败时降级，不打断 ReAct 循环
                payload = {"enabled": False, "reason": f"工具调用失败：{exc}"}
            cache.put(name, arguments, payload)
            self.calls += 1
        result = ToolResult(
            name=name,
            arguments=dict(arguments),
            payload=payload or {},
            cache=status,
            summary=self.summarize(name, payload or {}),
        )
        self.trace.append({
            "name": name,
            "label": TOOL_LABELS.get(name, name),
            "arguments": result.arguments,
            "cache": status,
            "summary": result.summary,
        })
        return result
