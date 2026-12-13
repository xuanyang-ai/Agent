"""Agent 交通工具：把「授权的铁路 / 航班查询接口」封装成行程规划可调用的工具。

合规前提：12306、高铁管家等平台没有面向个人开发者的免授权公开 API，
本项目不抓取、不逆向官方接口；只能接入服务商授权的开放接口，或引导用户到官方渠道查询。

默认关闭（TRANSPORT_TOOL_ENABLED=false）。未启用/未配置时返回明确的 disabled 状态，
绝不生成虚构车次；启用后由 ReAct 节点在模型决定调用 search_trains 时执行，
结果以 role=tool 的 Observation 回灌上下文，并在 SSE 的 tool_result 事件中展示。
"""
from __future__ import annotations

from datetime import date
from typing import Any

import httpx

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class TransportTool:
    """授权交通查询工具；接口契约与 /transport/sync 使用同一套 BASE_URL/KEY。"""

    name = "search_trains"

    @staticmethod
    def configured() -> bool:
        return settings.TRANSPORT_TOOL_ENABLED and bool(settings.TRANSPORT_API_BASE_URL.strip())

    @staticmethod
    def contract() -> dict[str, Any]:
        return {
            "name": TransportTool.name,
            "method": "GET",
            "url": "{TRANSPORT_API_BASE_URL}/schedules",
            "query": ["date=YYYY-MM-DD", "from=出发城市", "to=到达城市"],
            "response": "数组或 {items|data|schedules: [...]}，每行含 schedule_no/mode/时间/站点/价格",
            "auth": "Authorization: Bearer <TRANSPORT_API_KEY>（可选）",
        }

    async def query(self, departure: str, arrival: str, travel_date: str = "") -> dict[str, Any]:
        if not self.configured():
            return {
                "enabled": False,
                "reason": "未启用 TRANSPORT_TOOL_ENABLED 或未配置 TRANSPORT_API_BASE_URL",
                "trains": [],
            }
        if not departure.strip() or not arrival.strip():
            return {"enabled": True, "reason": "缺少出发地或目的地", "trains": []}
        base = settings.TRANSPORT_API_BASE_URL.strip().rstrip("/")
        day = travel_date.strip() or date.today().isoformat()
        headers = {"Accept": "application/json"}
        if settings.TRANSPORT_API_KEY.strip():
            headers["Authorization"] = f"Bearer {settings.TRANSPORT_API_KEY.strip()}"
        try:
            async with httpx.AsyncClient(
                timeout=max(settings.TRANSPORT_SYNC_TIMEOUT, 1)
            ) as client:
                response = await client.get(
                    f"{base}/schedules",
                    params={"date": day, "from": departure, "to": arrival},
                    headers=headers,
                )
                response.raise_for_status()
                raw = response.json()
        except Exception as exc:
            logger.warning("Agent 交通查询失败 | error=%s", exc)
            return {"enabled": True, "reason": "授权接口暂不可用", "trains": []}

        rows = raw if isinstance(raw, list) else (
            raw.get("items") or raw.get("data") or raw.get("schedules") or []
        )
        trains: list[dict[str, Any]] = []
        for row in rows[:8]:
            if not isinstance(row, dict):
                continue
            trains.append({
                "schedule_no": str(row.get("schedule_no") or ""),
                "mode": str(row.get("mode") or ""),
                "departure_station": str(row.get("departure_station") or ""),
                "arrival_station": str(row.get("arrival_station") or ""),
                "departure_time": str(row.get("departure_time") or ""),
                "arrival_time": str(row.get("arrival_time") or ""),
                "duration_minutes": row.get("duration_minutes") or 0,
                "price": row.get("price") or 0,
            })
        return {
            "enabled": True,
            "source": settings.TRANSPORT_PROVIDER.strip() or "custom",
            "date": day,
            "reason": "" if trains else "该日期暂无可用班次",
            "trains": trains,
        }


transport_tool = TransportTool()
