"""一周交通信息同步：可插拔数据源 + 本地排班展开 + 失败降级。

- `TRANSPORT_PROVIDER=local`（默认，离线可跑）：把班次表的开行星期展开成
  「今天起 7 天」的具体运行日期，来源明确标注为本地演示排班。
- `TRANSPORT_PROVIDER=ctrip|gt12306|custom` 且配置 `TRANSPORT_API_BASE_URL`：
  调用第三方开放接口（携程 / 高铁管家等服务商提供的授权 API），解析为标准班次；
  接口不可用或超时自动降级为本地排班，并在前端标注 fallback。
- 不内置任何绕过授权的爬取逻辑：真实数据需要服务商授权的接口地址与密钥。
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

import httpx

from app.config import settings
from app.services.transport_store import transport_store
from app.utils.logger import get_logger

logger = get_logger(__name__)

PROVIDER_LABELS = {
    "local": "本地排班",
    "ctrip": "携程开放接口",
    "gt12306": "高铁管家开放接口",
    "custom": "自定义交通接口",
}


@dataclass
class SyncState:
    provider: str = "local"
    source: str = "本地演示排班（按开行星期展开到未来 7 天）"
    synced_at: str = ""
    fallback: bool = False
    message: str = ""
    rows: list[dict[str, Any]] = field(default_factory=list)
    dates: list[str] = field(default_factory=list)


_state = SyncState()
_lock = asyncio.Lock()


def week_dates() -> list[date]:
    today = date.today()
    return [today + timedelta(days=offset) for offset in range(7)]


def current_state() -> SyncState:
    return _state


def _remote_payload(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        raw = raw.get("items") or raw.get("data") or raw.get("schedules") or []
    if not isinstance(raw, list):
        return []
    return [row for row in raw if isinstance(row, dict)]


async def _fetch_remote() -> list[dict[str, Any]]:
    """调用授权的交通数据接口；返回空列表表示需要降级。"""
    base = settings.TRANSPORT_API_BASE_URL.strip().rstrip("/")
    if not base:
        return []
    headers = {"Accept": "application/json"}
    if settings.TRANSPORT_API_KEY.strip():
        headers["Authorization"] = f"Bearer {settings.TRANSPORT_API_KEY.strip()}"
    timeout = max(settings.TRANSPORT_SYNC_TIMEOUT, 1)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            rows: list[dict[str, Any]] = []
            for day in week_dates():
                response = await client.get(
                    f"{base}/schedules",
                    params={"date": day.isoformat(), "days": 7},
                    headers=headers,
                )
                response.raise_for_status()
                for row in _remote_payload(response.json()):
                    rows.append({**row, "travel_date": str(row.get("travel_date") or day.isoformat())})
            return rows
    except Exception as exc:
        logger.warning("第三方交通接口同步失败，降级本地排班 | error=%s", exc)
        return []


def _standardize(row: dict[str, Any], index: int, day: date) -> dict[str, Any]:
    mode = str(row.get("mode") or "高铁")
    if mode not in ("飞机", "高铁", "动车", "大巴", "地铁"):
        mode = "高铁"
    depart = str(row.get("departure_time") or "08:00")[:5]
    arrive = str(row.get("arrival_time") or "12:00")[:5]
    weekday = day.isoweekday()
    return {
        "id": 100000 + index,
        "schedule_no": str(row.get("schedule_no") or f"TR{index:05d}"),
        "mode": mode,
        "departure_city": str(row.get("departure_city") or ""),
        "arrival_city": str(row.get("arrival_city") or ""),
        "departure_station": str(row.get("departure_station") or ""),
        "arrival_station": str(row.get("arrival_station") or ""),
        "departure_time": depart,
        "arrival_time": arrive,
        "cross_day": bool(row.get("cross_day") or False),
        "duration_minutes": int(row.get("duration_minutes") or 0),
        "price": float(row.get("price") or 0),
        "weekdays": [weekday],
        "created_at": datetime.combine(day, datetime.min.time()),
        "updated_at": datetime.combine(day, datetime.min.time()),
        "travel_date": str(row.get("travel_date") or day.isoformat()),
    }


async def _local_rows() -> list[dict[str, Any]]:
    """把本地周班期按开行星期展开成未来 7 天的具体班次。"""
    base_rows, _ = await transport_store.list(
        departure_city="", arrival_city="", mode="", schedule_no="",
        weekday=0, page=1, page_size=1000,
    )
    result: list[dict[str, Any]] = []
    for day in week_dates():
        weekday = day.isoweekday()
        for row in base_rows:
            if weekday not in row.get("weekdays", []):
                continue
            result.append(_standardize(
                {**row, "travel_date": day.isoformat()}, len(result) + 1, day
            ))
    return result


async def sync_week() -> SyncState:
    global _state
    async with _lock:
        configured = settings.TRANSPORT_PROVIDER.strip().lower() or "local"
        provider = configured if configured in PROVIDER_LABELS else "custom"
        remote: list[dict[str, Any]] = []
        if provider != "local":
            remote = await _fetch_remote()
        fallback = provider != "local" and not remote
        if remote:
            rows = [
                _standardize(row, index + 1, date.fromisoformat(str(row.get("travel_date"))))
                if _is_date(row.get("travel_date")) else _standardize(row, index + 1, date.today())
                for index, row in enumerate(remote)
            ]
            source = f"{PROVIDER_LABELS.get(provider, provider)} · 实时一周班次"
            message = "已从授权接口同步未来 7 天班次"
        else:
            rows = await _local_rows()
            source = "本地演示排班（非 12306 / 高铁管家实时数据，车次号仅为示例）"
            message = (
                "未配置授权交通接口，当前为本地演示排班；真实车次请到 12306 官方渠道查询，"
                "或配置 TRANSPORT_API_BASE_URL / TRANSPORT_API_KEY 接入授权实时数据"
                if fallback else "已按开行星期生成本地演示排班（非实时数据）"
            )
        dates = [day.isoformat() for day in week_dates()]
        _state = SyncState(
            provider=provider, source=source,
            synced_at=datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S"),
            fallback=fallback, message=message, rows=rows, dates=dates,
        )
        logger.info("交通一周排班同步完成 | provider=%s | rows=%d | fallback=%s",
                    provider, len(rows), fallback)
        return _state


def _is_date(value: Any) -> bool:
    try:
        date.fromisoformat(str(value))
        return True
    except (ValueError, TypeError):
        return False


async def ensure_synced() -> SyncState:
    if not _state.rows or _state.dates != [day.isoformat() for day in week_dates()]:
        return await sync_week()
    return _state


def list_live(
    *, departure_city: str = "", arrival_city: str = "", mode: str = "",
    schedule_no: str = "", travel_date: str = "", page: int = 1, page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """按筛选条件从已同步的一周班次中分页返回。"""
    keyword = schedule_no.strip().lower()
    matched = []
    for row in _state.rows:
        if departure_city and row["departure_city"] != departure_city:
            continue
        if arrival_city and row["arrival_city"] != arrival_city:
            continue
        if mode and row["mode"] != mode:
            continue
        if travel_date and row["travel_date"] != travel_date:
            continue
        if keyword and keyword not in row["schedule_no"].lower():
            continue
        matched.append(row)
    start = (page - 1) * page_size
    return matched[start: start + page_size], len(matched)
