"""交通班次存储：默认 SQLite 持久化，另提供内存实现用于测试。

首次启动时自动写入演示班次（含参考界面的前 10 行），保证新界面开箱有数据。
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from app.config import settings
from app.schemas.transport import TRANSPORT_MODES
from app.utils.logger import get_logger

logger = get_logger(__name__)

TABLE_NAME = "transport_schedules"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _minutes(value: str) -> int:
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def _finalize(payload: dict[str, Any]) -> dict[str, Any]:
    """补齐 / 纠正派生字段：跨天、总时长、开行星期。"""
    data = dict(payload)
    start = _minutes(data["departure_time"])
    end = _minutes(data["arrival_time"])
    if data.get("cross_day") is None:
        data["cross_day"] = end <= start
    duration = end - start + (1440 if data["cross_day"] else 0)
    if duration <= 0:
        duration += 1440
        data["cross_day"] = True
    if data.get("duration_minutes") is None:
        data["duration_minutes"] = duration
    days = sorted({int(day) for day in (data.get("weekdays") or []) if 1 <= int(day) <= 7})
    data["weekdays"] = days or [1, 2, 3, 4, 5, 6, 7]
    data["cross_day"] = bool(data["cross_day"])
    data["duration_minutes"] = int(data["duration_minutes"])
    data["price"] = float(data["price"])
    return data


# 参考界面第一页的 10 行数据
_SEED_ROWS: list[dict[str, Any]] = [
    {"schedule_no": "D5124", "mode": "动车", "departure_city": "北京", "arrival_city": "上海", "departure_station": "北京南站", "arrival_station": "上海虹桥站", "departure_time": "06:37", "arrival_time": "12:44", "price": 330.00, "weekdays": [4, 5]},
    {"schedule_no": "G8243", "mode": "高铁", "departure_city": "北京", "arrival_city": "上海", "departure_station": "北京南站", "arrival_station": "上海虹桥站", "departure_time": "06:49", "arrival_time": "11:00", "price": 445.00, "weekdays": [1, 2, 3, 4, 5, 6, 7]},
    {"schedule_no": "SC4427", "mode": "飞机", "departure_city": "北京", "arrival_city": "上海", "departure_station": "首都国际机场T3", "arrival_station": "上海虹桥国际机场T2", "departure_time": "10:37", "arrival_time": "12:41", "price": 740.00, "weekdays": [7, 1, 2]},
    {"schedule_no": "D1011", "mode": "动车", "departure_city": "北京", "arrival_city": "上海", "departure_station": "北京南站", "arrival_station": "上海虹桥站", "departure_time": "10:59", "arrival_time": "17:06", "price": 330.00, "weekdays": [1, 2]},
    {"schedule_no": "ZH4295", "mode": "飞机", "departure_city": "北京", "arrival_city": "上海", "departure_station": "首都国际机场T3", "arrival_station": "上海虹桥国际机场T2", "departure_time": "14:22", "arrival_time": "16:26", "price": 740.00, "weekdays": [1, 2, 3, 4, 5, 6, 7]},
    {"schedule_no": "G7538", "mode": "高铁", "departure_city": "北京", "arrival_city": "上海", "departure_station": "北京南站", "arrival_station": "上海虹桥站", "departure_time": "19:18", "arrival_time": "23:29", "price": 445.00, "weekdays": [1, 2, 3, 4, 5, 6, 7]},
    {"schedule_no": "G3834", "mode": "高铁", "departure_city": "北京", "arrival_city": "广州", "departure_station": "北京南站", "arrival_station": "广州南站", "departure_time": "06:40", "arrival_time": "14:45", "price": 860.00, "weekdays": [1, 2, 3, 4, 5, 6, 7]},
    {"schedule_no": "HO1484", "mode": "飞机", "departure_city": "北京", "arrival_city": "广州", "departure_station": "首都国际机场T3", "arrival_station": "广州白云国际机场T2", "departure_time": "07:05", "arrival_time": "10:18", "price": 1110.00, "weekdays": [1, 2, 3, 4, 5, 6, 7]},
    {"schedule_no": "G2891", "mode": "高铁", "departure_city": "北京", "arrival_city": "广州", "departure_station": "北京南站", "arrival_station": "广州南站", "departure_time": "09:43", "arrival_time": "17:48", "price": 860.00, "weekdays": [1, 2, 3, 4, 5, 6, 7]},
    {"schedule_no": "D5970", "mode": "动车", "departure_city": "北京", "arrival_city": "广州", "departure_station": "北京南站", "arrival_station": "广州南站", "departure_time": "11:32", "arrival_time": "23:21", "price": 635.00, "weekdays": [1, 2, 3, 4, 5, 6, 7]},
]

_ROUTES = [
    ("北京", "上海"), ("北京", "广州"), ("上海", "成都"), ("成都", "西安"),
    ("杭州", "南京"), ("广州", "深圳"), ("武汉", "重庆"), ("上海", "北京"),
]
# 追加的常见城市对（演示排班，非实时车次）：保持 _ROUTES 不变以免影响既有种子顺序
_EXTRA_ROUTES = [
    ("安庆", "上海"), ("安庆", "合肥"), ("合肥", "上海"),
    ("上海", "杭州"), ("北京", "西安"), ("成都", "重庆"),
    ("南京", "上海"), ("武汉", "上海"),
]
_TIME_PAIRS = [
    ("05:50", "10:28"), ("07:15", "13:42"), ("08:20", "12:06"),
    ("09:05", "16:33"), ("11:40", "18:12"), ("13:25", "19:47"),
    ("16:10", "21:35"), ("20:45", "06:18"), ("22:10", "07:36"),
]
_WEEKDAY_PATTERNS = [
    [1, 2, 3, 4, 5, 6, 7], [1, 3, 5], [2, 4, 6], [6, 7],
    [1, 2, 3, 4, 5], [3, 5, 7], [1, 2], [4, 5],
]
_MODE_PREFIX = {"飞机": "SC", "高铁": "G", "动车": "D", "大巴": "BK", "地铁": "M"}
_MODE_BASE_PRICE = {"飞机": 740.0, "高铁": 445.0, "动车": 330.0, "大巴": 180.0, "地铁": 4.0}
_LONG_DISTANCE_MODES = ("飞机", "高铁", "动车", "大巴")

# 城市内地铁样例：出发 / 到达城市相同，站点为真实地铁换乘 / 景点站
_SUBWAY_SEEDS = [
    ("上海", "人民广场站", "陆家嘴站", "06:10", "06:26", 4.0),
    ("上海", "南京东路站", "豫园站", "08:05", "08:17", 3.0),
    ("北京", "天安门东站", "颐和园北宫门站", "07:20", "08:02", 5.0),
    ("北京", "前门站", "奥林匹克公园站", "09:10", "09:48", 5.0),
    ("成都", "春熙路站", "宽窄巷子站", "08:30", "08:44", 3.0),
    ("杭州", "龙翔桥站", "定安路站", "09:00", "09:12", 3.0),
    ("广州", "公园前站", "广州塔站", "10:15", "10:33", 4.0),
    ("西安", "钟楼站", "大雁塔站", "11:00", "11:24", 4.0),
]


def _station(city: str, mode: str, departure: bool) -> str:
    if mode == "飞机":
        name = "首都国际机场" if city == "北京" else f"{city}国际机场"
        return f"{name}T{'3' if departure else '2'}"
    if mode == "大巴":
        return f"{city}长途客运站"
    if mode == "地铁":
        return f"{city}地铁站"
    return f"{city}{'南' if city in ('北京', '上海', '广州', '杭州', '南京') else ''}站"


def _subway_rows() -> list[dict[str, Any]]:
    """城市内地铁样例（未 finalize），可单独补齐到已有数据库。"""
    rows: list[dict[str, Any]] = []
    for index, (city, from_station, to_station, depart, arrive, price) in enumerate(_SUBWAY_SEEDS):
        rows.append(
            {
                "schedule_no": f"{city}地铁{index % 8 + 1}号线",
                "mode": "地铁",
                "departure_city": city,
                "arrival_city": city,
                "departure_station": from_station,
                "arrival_station": to_station,
                "departure_time": depart,
                "arrival_time": arrive,
                "price": price,
                "weekdays": [1, 2, 3, 4, 5, 6, 7],
            }
        )
    return rows


def _extra_rows() -> list[dict[str, Any]]:
    """常见城市对的演示班次，便于任意城市组合都能查到示例数据（车次号为示例）。"""
    rows: list[dict[str, Any]] = []
    for index, (dep, arr) in enumerate(_EXTRA_ROUTES):
        for offset, mode in enumerate(("高铁", "动车")):
            depart, arrive = _TIME_PAIRS[(index + offset) % len(_TIME_PAIRS)]
            rows.append({
                "schedule_no": f"{_MODE_PREFIX[mode]}{9000 + index * 2 + offset}",
                "mode": mode,
                "departure_city": dep,
                "arrival_city": arr,
                "departure_station": _station(dep, mode, True),
                "arrival_station": _station(arr, mode, False),
                "departure_time": depart,
                "arrival_time": arrive,
                "price": _MODE_BASE_PRICE[mode] + index * 20,
                "weekdays": [1, 2, 3, 4, 5, 6, 7],
            })
    return [_finalize(row) for row in rows]


def _seed_data() -> list[dict[str, Any]]:
    rows = [dict(row) for row in _SEED_ROWS]
    for index in range(58):
        departure_city, arrival_city = _ROUTES[index % len(_ROUTES)]
        mode = _LONG_DISTANCE_MODES[index % len(_LONG_DISTANCE_MODES)]
        departure_time, arrival_time = _TIME_PAIRS[index % len(_TIME_PAIRS)]
        rows.append(
            {
                "schedule_no": f"{_MODE_PREFIX[mode]}{1000 + index * 7}",
                "mode": mode,
                "departure_city": departure_city,
                "arrival_city": arrival_city,
                "departure_station": _station(departure_city, mode, True),
                "arrival_station": _station(arrival_city, mode, False),
                "departure_time": departure_time,
                "arrival_time": arrival_time,
                "price": _MODE_BASE_PRICE[mode] + (index % 5) * 35 - 40,
                "weekdays": _WEEKDAY_PATTERNS[index % len(_WEEKDAY_PATTERNS)],
            }
        )
    rows.extend(_subway_rows())
    rows.extend(_extra_rows())
    return [_finalize(row) for row in rows]


def _filter_rows(
    rows: list[dict[str, Any]],
    *,
    departure_city: str = "",
    arrival_city: str = "",
    mode: str = "",
    schedule_no: str = "",
    weekday: int = 0,
) -> list[dict[str, Any]]:
    keyword = schedule_no.strip().lower()
    result: list[dict[str, Any]] = []
    for row in rows:
        if departure_city and row["departure_city"] != departure_city:
            continue
        if arrival_city and row["arrival_city"] != arrival_city:
            continue
        if mode and row["mode"] != mode:
            continue
        if keyword and keyword not in str(row["schedule_no"]).lower():
            continue
        if weekday and weekday not in row["weekdays"]:
            continue
        result.append(row)
    return result


class TransportStore(Protocol):
    """交通班次存储契约，内存与 SQLite 行为一致。"""

    async def list(
        self,
        *,
        departure_city: str,
        arrival_city: str,
        mode: str,
        schedule_no: str,
        weekday: int,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]: ...

    async def distinct_cities(self) -> tuple[list[str], list[str]]: ...

    async def create(self, payload: dict[str, Any]) -> dict[str, Any]: ...

    async def update(self, schedule_id: int, payload: dict[str, Any]) -> dict[str, Any] | None: ...

    async def delete(self, schedule_id: int) -> bool: ...


class InMemoryTransportStore:
    def __init__(self) -> None:
        self._rows: list[dict[str, Any]] = []
        self._next_id = 1
        self._lock = asyncio.Lock()
        now = _utc_now()
        for row in _seed_data():
            self._rows.append({**row, "id": self._next_id, "created_at": now, "updated_at": now})
            self._next_id += 1

    async def list(
        self,
        *,
        departure_city: str,
        arrival_city: str,
        mode: str,
        schedule_no: str,
        weekday: int,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        async with self._lock:
            matched = _filter_rows(
                self._rows,
                departure_city=departure_city,
                arrival_city=arrival_city,
                mode=mode,
                schedule_no=schedule_no,
                weekday=weekday,
            )
            start = (page - 1) * page_size
            return [dict(row) for row in matched[start : start + page_size]], len(matched)

    async def distinct_cities(self) -> tuple[list[str], list[str]]:
        async with self._lock:
            departures = sorted({row["departure_city"] for row in self._rows})
            arrivals = sorted({row["arrival_city"] for row in self._rows})
            return departures, arrivals

    async def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            now = _utc_now()
            row = {
                **_finalize(payload),
                "id": self._next_id,
                "created_at": now,
                "updated_at": now,
            }
            self._next_id += 1
            self._rows.append(row)
            return dict(row)

    async def update(self, schedule_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
        async with self._lock:
            for index, row in enumerate(self._rows):
                if row["id"] != schedule_id:
                    continue
                updated = {
                    **_finalize(payload),
                    "id": schedule_id,
                    "created_at": row["created_at"],
                    "updated_at": _utc_now(),
                }
                self._rows[index] = updated
                return dict(updated)
            return None

    async def delete(self, schedule_id: int) -> bool:
        async with self._lock:
            for index, row in enumerate(self._rows):
                if row["id"] == schedule_id:
                    self._rows.pop(index)
                    return True
            return False


class SqliteTransportStore:
    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self._db_path), timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _init_db(self) -> None:
        with self._connect() as connection:
            connection.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    schedule_no TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    departure_city TEXT NOT NULL,
                    arrival_city TEXT NOT NULL,
                    departure_station TEXT NOT NULL DEFAULT '',
                    arrival_station TEXT NOT NULL DEFAULT '',
                    departure_time TEXT NOT NULL,
                    arrival_time TEXT NOT NULL,
                    cross_day INTEGER NOT NULL DEFAULT 0,
                    duration_minutes INTEGER NOT NULL DEFAULT 0,
                    price REAL NOT NULL DEFAULT 0,
                    weekdays TEXT NOT NULL DEFAULT '[1,2,3,4,5,6,7]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            insert_sql = f"""
                INSERT INTO {TABLE_NAME} (
                    schedule_no, mode, departure_city, arrival_city,
                    departure_station, arrival_station, departure_time, arrival_time,
                    cross_day, duration_minutes, price, weekdays, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """

            def insert_rows(rows: list[dict[str, Any]], now: str) -> None:
                connection.executemany(
                    insert_sql,
                    [
                        (
                            row["schedule_no"], row["mode"], row["departure_city"],
                            row["arrival_city"], row["departure_station"], row["arrival_station"],
                            row["departure_time"], row["arrival_time"], int(row["cross_day"]),
                            row["duration_minutes"], row["price"],
                            json.dumps(row["weekdays"], ensure_ascii=False), now, now,
                        )
                        for row in rows
                    ],
                )

            count = connection.execute(f"SELECT COUNT(*) FROM {TABLE_NAME}").fetchone()[0]
            if count == 0:
                rows = _seed_data()
                insert_rows(rows, _utc_now())
                logger.info("交通班次演示数据已写入 | count=%d", len(rows))
            else:
                # 已有数据库（旧版本无地铁）按班次号补齐，不覆盖用户新增/编辑的数据
                existing = {
                    row[0] for row in connection.execute(
                        f"SELECT schedule_no FROM {TABLE_NAME} WHERE mode = '地铁'"
                    ).fetchall()
                }
                missing = [
                    _finalize(row) for row in _subway_rows()
                    if row["schedule_no"] not in existing
                ]
                if missing:
                    insert_rows(missing, _utc_now())
                    logger.info("地铁班次演示数据已补齐 | count=%d", len(missing))
                existing_all = {
                    row[0] for row in connection.execute(
                        f"SELECT schedule_no FROM {TABLE_NAME}"
                    ).fetchall()
                }
                extra_missing = [
                    row for row in _extra_rows()
                    if row["schedule_no"] not in existing_all
                ]
                if extra_missing:
                    insert_rows(extra_missing, _utc_now())
                    logger.info("扩展城市对演示班次已补齐 | count=%d", len(extra_missing))

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        try:
            data["weekdays"] = json.loads(data["weekdays"] or "[]")
        except json.JSONDecodeError:
            data["weekdays"] = [1, 2, 3, 4, 5, 6, 7]
        data["cross_day"] = bool(data["cross_day"])
        return data

    async def _all_rows(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM {TABLE_NAME} ORDER BY id ASC"
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    async def list(
        self,
        *,
        departure_city: str,
        arrival_city: str,
        mode: str,
        schedule_no: str,
        weekday: int,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        async with self._lock:
            matched = _filter_rows(
                await self._all_rows(),
                departure_city=departure_city,
                arrival_city=arrival_city,
                mode=mode,
                schedule_no=schedule_no,
                weekday=weekday,
            )
            start = (page - 1) * page_size
            return matched[start : start + page_size], len(matched)

    async def distinct_cities(self) -> tuple[list[str], list[str]]:
        async with self._lock:
            rows = await self._all_rows()
        return (
            sorted({row["departure_city"] for row in rows}),
            sorted({row["arrival_city"] for row in rows}),
        )

    async def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        data = _finalize(payload)
        now = _utc_now()
        async with self._lock:
            with self._connect() as connection:
                cursor = connection.execute(
                    f"""
                    INSERT INTO {TABLE_NAME} (
                        schedule_no, mode, departure_city, arrival_city,
                        departure_station, arrival_station, departure_time, arrival_time,
                        cross_day, duration_minutes, price, weekdays, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        data["schedule_no"], data["mode"], data["departure_city"],
                        data["arrival_city"], data["departure_station"], data["arrival_station"],
                        data["departure_time"], data["arrival_time"], int(data["cross_day"]),
                        data["duration_minutes"], data["price"],
                        json.dumps(data["weekdays"], ensure_ascii=False), now, now,
                    ),
                )
                schedule_id = int(cursor.lastrowid or 0)
        return {**data, "id": schedule_id, "created_at": now, "updated_at": now}

    async def update(self, schedule_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
        data = _finalize(payload)
        now = _utc_now()
        async with self._lock:
            with self._connect() as connection:
                existing = connection.execute(
                    f"SELECT created_at FROM {TABLE_NAME} WHERE id = ?", (schedule_id,)
                ).fetchone()
                if existing is None:
                    return None
                connection.execute(
                    f"""
                    UPDATE {TABLE_NAME} SET
                        schedule_no = ?, mode = ?, departure_city = ?, arrival_city = ?,
                        departure_station = ?, arrival_station = ?, departure_time = ?,
                        arrival_time = ?, cross_day = ?, duration_minutes = ?, price = ?,
                        weekdays = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        data["schedule_no"], data["mode"], data["departure_city"],
                        data["arrival_city"], data["departure_station"], data["arrival_station"],
                        data["departure_time"], data["arrival_time"], int(data["cross_day"]),
                        data["duration_minutes"], data["price"],
                        json.dumps(data["weekdays"], ensure_ascii=False), now, schedule_id,
                    ),
                )
                created_at = existing["created_at"]
        return {**data, "id": schedule_id, "created_at": created_at, "updated_at": now}

    async def delete(self, schedule_id: int) -> bool:
        async with self._lock:
            with self._connect() as connection:
                cursor = connection.execute(
                    f"DELETE FROM {TABLE_NAME} WHERE id = ?", (schedule_id,)
                )
                return cursor.rowcount > 0


def get_transport_store() -> TransportStore:
    if settings.SESSION_BACKEND.strip().lower() == "memory":
        return InMemoryTransportStore()
    return SqliteTransportStore(settings.data_dir / "travel.db")


transport_store = get_transport_store()
