"""会话（任务）存储：默认 SQLite 持久化，另保留内存实现用于无状态联调。

API 层只依赖 SessionStore 协议；切换后端只需改 SESSION_BACKEND，无需改接口。
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from app.config import settings
from app.schemas.travel import TravelPlan
from app.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_TITLE = "新的旅行规划"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _dump_datetime(value: datetime) -> str:
    return value.isoformat()


def _load_datetime(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return _utc_now()


@dataclass
class MessageRecord:
    role: str
    content: str
    created_at: datetime = field(default_factory=_utc_now)


@dataclass
class SessionRecord:
    session_id: str
    user_id: str | None
    title: str
    created_at: datetime = field(default_factory=_utc_now)
    updated_at: datetime = field(default_factory=_utc_now)
    status: str = "collecting"
    travel_params: dict[str, Any] = field(default_factory=dict)
    messages: list[MessageRecord] = field(default_factory=list)
    plan: TravelPlan | None = None
    message_count: int = 0
    last_message: str = ""


class SessionStore(Protocol):
    """会话存储契约：内存与 SQLite 实现保持一致。"""

    async def create(self, user_id: str | None, title: str | None) -> SessionRecord: ...

    async def get(self, session_id: str) -> SessionRecord | None: ...

    async def append_message(
        self, session_id: str, role: str, content: str
    ) -> None: ...

    async def save_state(
        self,
        session_id: str,
        *,
        travel_params: dict[str, Any] | None = None,
        plan: dict[str, Any] | None = None,
        status: str | None = None,
    ) -> None: ...

    async def list_sessions(
        self, user_id: str | None = None, limit: int = 50
    ) -> list[SessionRecord]: ...

    async def rename(self, session_id: str, title: str) -> SessionRecord | None: ...

    async def clear_messages(self, session_id: str) -> bool: ...

    async def delete(self, session_id: str) -> bool: ...


def _title_from_message(content: str) -> str:
    """首条用户提问作为任务标题，供左侧任务列表展示。"""
    text = " ".join(content.split())
    return (text[:24] + "…") if len(text) > 24 else (text or DEFAULT_TITLE)


class InMemorySessionStore:
    """进程内存储：服务重启后数据清空，仅用于联调与测试。"""

    def __init__(self) -> None:
        self._sessions: dict[str, SessionRecord] = {}
        self._lock = asyncio.Lock()

    async def create(self, user_id: str | None, title: str | None) -> SessionRecord:
        record = SessionRecord(
            session_id=uuid4().hex,
            user_id=user_id,
            title=title or DEFAULT_TITLE,
        )
        async with self._lock:
            self._sessions[record.session_id] = record
        return record

    async def get(self, session_id: str) -> SessionRecord | None:
        async with self._lock:
            return self._sessions.get(session_id)

    async def append_message(
        self, session_id: str, role: str, content: str
    ) -> None:
        async with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                return
            record.messages.append(MessageRecord(role=role, content=content))
            if role == "user" and record.title == DEFAULT_TITLE:
                record.title = _title_from_message(content)
            record.message_count = len(record.messages)
            record.last_message = content
            record.updated_at = _utc_now()

    async def save_state(
        self,
        session_id: str,
        *,
        travel_params: dict[str, Any] | None = None,
        plan: dict[str, Any] | None = None,
        status: str | None = None,
    ) -> None:
        async with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                return
            if travel_params is not None:
                record.travel_params = dict(travel_params)
            if plan is not None:
                record.plan = TravelPlan.model_validate(plan)
            if status is not None:
                record.status = status
            record.updated_at = _utc_now()

    async def list_sessions(
        self, user_id: str | None = None, limit: int = 50
    ) -> list[SessionRecord]:
        async with self._lock:
            records = [
                record
                for record in self._sessions.values()
                if user_id is None or record.user_id == user_id
            ]
        records.sort(key=lambda item: item.updated_at, reverse=True)
        return records[: max(limit, 0)]

    async def rename(self, session_id: str, title: str) -> SessionRecord | None:
        async with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                return None
            record.title = title
            record.updated_at = _utc_now()
            return record

    async def clear_messages(self, session_id: str) -> bool:
        async with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                return False
            record.messages.clear()
            record.message_count = 0
            record.last_message = ""
            record.travel_params = {}
            record.plan = None
            record.status = "collecting"
            record.updated_at = _utc_now()
            return True

    async def delete(self, session_id: str) -> bool:
        async with self._lock:
            return self._sessions.pop(session_id, None) is not None


class SqliteSessionStore:
    """基于标准库 sqlite3 的持久化实现，无需额外依赖。"""

    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self._db_path), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _init_db(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    travel_params TEXT NOT NULL DEFAULT '{}',
                    plan TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                        ON DELETE CASCADE
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_messages_session "
                "ON messages(session_id, id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_updated "
                "ON sessions(updated_at DESC)"
            )
        logger.info("会话存储就绪 | backend=sqlite | path=%s", self._db_path)

    @staticmethod
    def _row_to_summary(row: sqlite3.Row) -> SessionRecord:
        try:
            params = json.loads(row["travel_params"] or "{}")
        except json.JSONDecodeError:
            params = {}
        plan = None
        if row["plan"]:
            try:
                plan = TravelPlan.model_validate(json.loads(row["plan"]))
            except (json.JSONDecodeError, ValueError):
                logger.warning("会话方案反序列化失败 | session_id=%s", row["session_id"])
        return SessionRecord(
            session_id=row["session_id"],
            user_id=row["user_id"],
            title=row["title"],
            created_at=_load_datetime(row["created_at"]),
            updated_at=_load_datetime(row["updated_at"]),
            status=row["status"],
            travel_params=params if isinstance(params, dict) else {},
            plan=plan,
            message_count=int(row["message_count"] or 0),
            last_message=str(row["last_message"] or ""),
        )

    @staticmethod
    def _summary_query(where: str = "") -> str:
        return f"""
            SELECT s.*,
                   (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.session_id)
                       AS message_count,
                   (SELECT m.content FROM messages m WHERE m.session_id = s.session_id
                    ORDER BY m.id DESC LIMIT 1) AS last_message
            FROM sessions s
            {where}
        """

    async def create(self, user_id: str | None, title: str | None) -> SessionRecord:
        now = _utc_now()
        record = SessionRecord(
            session_id=uuid4().hex,
            user_id=user_id,
            title=title or DEFAULT_TITLE,
            created_at=now,
            updated_at=now,
        )
        async with self._lock:
            with self._connect() as connection:
                connection.execute(
                    "INSERT INTO sessions (session_id, user_id, title, created_at, "
                    "updated_at, status, travel_params, plan) VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
                    (
                        record.session_id,
                        record.user_id,
                        record.title,
                        _dump_datetime(record.created_at),
                        _dump_datetime(record.updated_at),
                        record.status,
                        "{}",
                    ),
                )
        return record

    async def get(self, session_id: str) -> SessionRecord | None:
        async with self._lock:
            with self._connect() as connection:
                row = connection.execute(
                    self._summary_query("WHERE s.session_id = ?"), (session_id,)
                ).fetchone()
                if row is None:
                    return None
                message_rows = connection.execute(
                    "SELECT role, content, created_at FROM messages "
                    "WHERE session_id = ? ORDER BY id ASC",
                    (session_id,),
                ).fetchall()
        record = self._row_to_summary(row)
        record.messages = [
            MessageRecord(
                role=item["role"],
                content=item["content"],
                created_at=_load_datetime(item["created_at"]),
            )
            for item in message_rows
        ]
        return record

    async def append_message(
        self, session_id: str, role: str, content: str
    ) -> None:
        async with self._lock:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT title FROM sessions WHERE session_id = ?", (session_id,)
                ).fetchone()
                if row is None:
                    return
                now = _dump_datetime(_utc_now())
                connection.execute(
                    "INSERT INTO messages (session_id, role, content, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (session_id, role, content, now),
                )
                if role == "user" and row["title"] == DEFAULT_TITLE:
                    connection.execute(
                        "UPDATE sessions SET title = ?, updated_at = ? "
                        "WHERE session_id = ?",
                        (_title_from_message(content), now, session_id),
                    )
                else:
                    connection.execute(
                        "UPDATE sessions SET updated_at = ? WHERE session_id = ?",
                        (now, session_id),
                    )

    async def save_state(
        self,
        session_id: str,
        *,
        travel_params: dict[str, Any] | None = None,
        plan: dict[str, Any] | None = None,
        status: str | None = None,
    ) -> None:
        async with self._lock:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT travel_params, plan, status FROM sessions "
                    "WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if row is None:
                    return
                params_text = (
                    json.dumps(travel_params, ensure_ascii=False)
                    if travel_params is not None
                    else row["travel_params"]
                )
                plan_text = (
                    json.dumps(plan, ensure_ascii=False)
                    if plan is not None
                    else row["plan"]
                )
                new_status = status if status is not None else row["status"]
                connection.execute(
                    "UPDATE sessions SET travel_params = ?, plan = ?, status = ?, "
                    "updated_at = ? WHERE session_id = ?",
                    (
                        params_text,
                        plan_text,
                        new_status,
                        _dump_datetime(_utc_now()),
                        session_id,
                    ),
                )

    async def list_sessions(
        self, user_id: str | None = None, limit: int = 50
    ) -> list[SessionRecord]:
        limit = max(min(limit, 200), 0)
        where = "WHERE s.user_id = ?" if user_id is not None else ""
        sql = self._summary_query(where) + " ORDER BY s.updated_at DESC LIMIT ?"
        params: tuple[Any, ...] = (
            (user_id, limit) if user_id is not None else (limit,)
        )
        async with self._lock:
            with self._connect() as connection:
                rows = connection.execute(sql, params).fetchall()
        return [self._row_to_summary(row) for row in rows]

    async def rename(self, session_id: str, title: str) -> SessionRecord | None:
        async with self._lock:
            with self._connect() as connection:
                cursor = connection.execute(
                    "UPDATE sessions SET title = ?, updated_at = ? "
                    "WHERE session_id = ?",
                    (title, _dump_datetime(_utc_now()), session_id),
                )
                if cursor.rowcount == 0:
                    return None
                row = connection.execute(
                    self._summary_query("WHERE s.session_id = ?"), (session_id,)
                ).fetchone()
        return self._row_to_summary(row) if row else None

    async def clear_messages(self, session_id: str) -> bool:
        async with self._lock:
            with self._connect() as connection:
                exists = connection.execute(
                    "SELECT 1 FROM sessions WHERE session_id = ?", (session_id,)
                ).fetchone()
                if exists is None:
                    return False
                connection.execute(
                    "DELETE FROM messages WHERE session_id = ?", (session_id,)
                )
                connection.execute(
                    "UPDATE sessions SET travel_params = '{}', plan = NULL, "
                    "status = 'collecting', updated_at = ? WHERE session_id = ?",
                    (_dump_datetime(_utc_now()), session_id),
                )
                return True

    async def delete(self, session_id: str) -> bool:
        async with self._lock:
            with self._connect() as connection:
                connection.execute(
                    "DELETE FROM messages WHERE session_id = ?", (session_id,)
                )
                cursor = connection.execute(
                    "DELETE FROM sessions WHERE session_id = ?", (session_id,)
                )
                return cursor.rowcount > 0


_memory_store = InMemorySessionStore()


def get_session_store() -> SessionStore:
    """按 SESSION_BACKEND 选择实现；sqlalchemy 名称兼容映射到 SQLite。"""
    backend = settings.SESSION_BACKEND.strip().lower()
    if backend == "memory":
        return _memory_store
    if backend in ("sqlite", "sqlalchemy"):
        return SqliteSessionStore(settings.data_dir / "travel.db")
    raise ValueError(f"不支持的 SESSION_BACKEND：{backend}")


session_store = get_session_store()
