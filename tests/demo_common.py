"""两个测试 demo 共用的夹具：真实 DeepSeek 模型 + 真实 API 路径 + 调用次数统计。

不使用任何 mock：LLM 走 `LLM_PROVIDER=deepseek`（密钥来自系统环境变量 `deepseek`），
工具走项目真实实现（无高德 Key 时按项目语义降级为 `enabled=false`，调用照样计数）。
只把会话存储、鉴权、限流等测试环境变量设为离线安全值。

统计口径来自后端真实 SSE 的 tool_result 事件：
    cache=miss/stale -> 工具真实调用；cache=hit -> 命中缓存，未发起调用
"""
from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 只设置测试隔离相关项，绝不动 LLM 配置（默认即真实 DeepSeek）
os.environ["SESSION_BACKEND"] = "memory"
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["API_AUTH_TOKEN"] = ""
os.environ["DESTINATION_USE_LLM"] = "false"
os.environ["ATTRACTION_ONLINE_IMAGES"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"

from fastapi.testclient import TestClient  # noqa: E402

from app.agent.cache import conversation_cache  # noqa: E402
from app.agent.tools import tool_cache  # noqa: E402
from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402

BASE = "/api/v1/travel"
SAME = "从上海出发去成都，2026-12-20 出发，3 天，2 人，预算 3000 元，偏好美食和人文"
TOOLS = ("get_weather", "search_pois", "search_guides", "search_trains")

# 真实模型 + 密钥就绪才运行；CI 未配置密钥时跳过（不是用 mock 代替）
REAL_MODEL = (
    settings.LLM_PROVIDER.strip().lower() != "mock"
    and bool(settings.get_llm_api_key())
)


@contextmanager
def demo_env(mode: str):
    """切换缓存模式并隔离两类缓存；退出时恢复现场。"""
    previous = settings.AGENT_CACHE_MODE
    settings.AGENT_CACHE_MODE = mode
    tool_cache.invalidate()
    conversation_cache.clear()
    yield TestClient(app)
    tool_cache.invalidate()
    conversation_cache.clear()
    settings.AGENT_CACHE_MODE = previous


def sse_events(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.split("\n\n"):
        lines = block.splitlines()
        event = next((line[7:] for line in lines if line.startswith("event: ")), None)
        data = next((line[6:] for line in lines if line.startswith("data: ")), None)
        if event:
            events.append((event, json.loads(data) if data else {}))
    return events


def ask(client: TestClient, session_id: str, message: str, **extra: Any) -> dict:
    """发一轮请求，返回 SSE 事件、每工具调用次数、结果与本轮墙钟耗时。"""
    started = time.perf_counter()
    response = client.post(
        f"{BASE}/sessions/{session_id}/messages/stream",
        json={"message": message, **extra},
    )
    elapsed = round(time.perf_counter() - started, 2)
    assert response.status_code == 200, response.text
    events = sse_events(response.text)
    per_tool: dict[str, dict[str, Any]] = {
        name: {"calls": 0, "hits": 0, "stale": 0, "result": ""} for name in TOOLS
    }
    for event, data in events:
        if event != "tool_result":
            continue
        name = data["name"]
        bucket = {"miss": "calls", "hit": "hits", "stale": "stale"}[data["cache"]]
        per_tool[name][bucket] += 1
        if data["cache"] != "hit":
            per_tool[name]["result"] = data["summary"]
    metrics = next((data for event, data in events if event == "agent_metrics"), {})
    plan = next((data["plan"] for event, data in events if event == "plan"), None)
    error = next((data for event, data in events if event == "error"), None)
    return {
        "events": [event for event, _ in events],
        "metrics": metrics, "per_tool": per_tool, "plan": plan,
        "elapsed": elapsed, "error": error,
    }


def new_session(client: TestClient) -> str:
    response = client.post(f"{BASE}/sessions", json={})
    assert response.status_code == 201, response.text
    return response.json()["session_id"]


def first_poi(plan: dict | None) -> str:
    if not plan or not plan.get("days_plan"):
        return "-"
    items = plan["days_plan"][0].get("items") or []
    return str(items[0].get("name", "-")) if items else "-"


def budget(plan: dict | None) -> str:
    return str((plan or {}).get("budget", "-"))


def table(header: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines.extend("| " + " | ".join(str(cell) for cell in row) + " |" for row in rows)
    return "\n".join(lines)
