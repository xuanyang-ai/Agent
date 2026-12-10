"""用户登录 / 注册：复用 admin.db 的 users 表，全部使用标准库实现。

登录成功后签发随机 token 并落 auth_tokens 表，/auth/me 用它恢复登录态。
注册账号强制「普通用户 / 正常」，因此会立即出现在用户管理模块中。
"""
from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings

USERNAME_RE = re.compile(r"^[A-Za-z0-9]{3,20}$")
PASSWORD_MIN, PASSWORD_MAX = 6, 8
PBKDF2_ROUNDS = 60_000


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ROUNDS).hex()
    return f"{salt}${digest}"


def _verify_password(password: str, stored: str) -> bool:
    """兼容 admin_store 的 salt$digest 格式（同为 sha256 / 60000 轮）。"""
    try:
        salt, digest = (stored or "").split("$", 1)
        calculated = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt.encode(), PBKDF2_ROUNDS
        ).hex()
        return secrets.compare_digest(calculated, digest)
    except (ValueError, AttributeError):
        return False


class AuthService:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = Path(db_path or settings.data_dir / "admin.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.db_path), timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _init_db(self) -> None:
        with self._lock, self._connect() as connection:
            # 与 admin_store 的 users 表定义保持一致，保证任一模块先加载都可独立工作
            connection.execute(
                "CREATE TABLE IF NOT EXISTS users ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "username TEXT NOT NULL UNIQUE, "
                "real_name TEXT NOT NULL DEFAULT '', "
                "phone TEXT NOT NULL DEFAULT '', "
                "email TEXT NOT NULL DEFAULT '', "
                "role TEXT NOT NULL DEFAULT '普通用户', "
                "status TEXT NOT NULL DEFAULT '正常', "
                "password_hash TEXT NOT NULL DEFAULT '', "
                "created_at TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS auth_tokens ("
                "token TEXT PRIMARY KEY, username TEXT NOT NULL, created_at TEXT NOT NULL)"
            )

    @staticmethod
    def validate(username: str, password: str) -> str | None:
        """返回错误提示；校验通过返回 None。"""
        if not USERNAME_RE.fullmatch(username or ""):
            return "用户名需为 3-20 位字母或数字"
        if not (PASSWORD_MIN <= len(password or "") <= PASSWORD_MAX):
            return "密码长度需为 6-8 位"
        return None

    @staticmethod
    def _public(row: sqlite3.Row) -> dict[str, Any]:
        return {key: row[key] for key in (
            "id", "username", "real_name", "phone", "email", "role", "status", "created_at"
        )}

    def register(self, payload: dict[str, Any]) -> dict[str, Any]:
        username = str(payload.get("username") or "").strip()
        password = str(payload.get("password") or "")
        error = self.validate(username, password)
        if error:
            raise ValueError(error)
        now = _now()
        with self._lock, self._connect() as connection:
            try:
                cursor = connection.execute(
                    "INSERT INTO users (username, real_name, phone, email, role, status, password_hash, created_at) "
                    "VALUES (?, ?, ?, ?, '普通用户', '正常', ?, ?)",
                    (
                        username, str(payload.get("real_name") or username).strip(),
                        str(payload.get("phone") or "").strip(),
                        str(payload.get("email") or "").strip(),
                        _hash_password(password), now,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("用户名已存在") from exc
            row = connection.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return self._public(row)

    def login(self, username: str, password: str) -> tuple[dict[str, Any], str]:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE username = ?", (username.strip(),)
            ).fetchone()
            if row is None or not _verify_password(password, row["password_hash"]):
                raise ValueError("用户名或密码不正确")
            if row["status"] != "正常":
                raise ValueError("该账号已被禁用，请联系管理员")
            token = secrets.token_urlsafe(32)
            connection.execute(
                "INSERT INTO auth_tokens (token, username, created_at) VALUES (?, ?, ?)",
                (token, row["username"], _now()),
            )
        return self._public(row), token

    def resolve(self, token: str) -> dict[str, Any] | None:
        if not token:
            return None
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT u.* FROM auth_tokens t JOIN users u ON u.username = t.username "
                "WHERE t.token = ? AND u.status = '正常'",
                (token,),
            ).fetchone()
        return self._public(row) if row else None

    def logout(self, token: str) -> None:
        if not token:
            return
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM auth_tokens WHERE token = ?", (token,))


auth_service = AuthService()
