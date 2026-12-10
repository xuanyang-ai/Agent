"""LLM 调用封装：ModelScope / OpenAI 兼容协议，支持流式输出。

切换服务商只需改 .env 中 LLM_PROVIDER / LLM_MODEL / LLM_BASE_URL / LLM_API_KEY，
Agent 与接口层不感知具体模型。LLM_PROVIDER=mock 为本地无网络验证模式。
"""
from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from typing import Any, Protocol

from openai import AsyncOpenAI

from app.config import settings
from app.exceptions import LLMError
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _describe_llm_error(exc: Exception, prefix: str = "大模型调用失败") -> str:
    """把 ModelScope 常见账号 / 模型错误转换成可操作的排障提示。"""
    detail = str(exc)
    if "has no provider supported" in detail:
        return (
            prefix
            + "：该模型 ID 当前没有可用推理提供方，请用 GET /v1/models 核对；原始错误："
            + detail
        )
    if "email verification" in detail or "complete your profile" in detail:
        return (
            prefix
            + "：魔搭账号需完成邮箱验证 / 资料完善"
            + "（https://modelscope.cn/my/settings/account）；原始错误："
            + detail
        )
    if "bind your Alibaba Cloud account" in detail:
        return prefix + "：魔搭账号需绑定阿里云账号；原始错误：" + detail
    return prefix + "：" + detail


class LLMService(Protocol):
    """Agent 依赖的 LLM 能力契约。"""

    async def chat(self, messages: list[dict[str, str]]) -> str: ...

    def chat_stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]: ...


class OpenAICompatibleLLMService:
    """基于 OpenAI 兼容协议的异步 LLM 客户端（ModelScope API-Inference 等）。"""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        temperature: float,
        timeout: int,
        max_tokens: int,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self.temperature = temperature
        self.timeout = timeout
        self.max_tokens = max_tokens
        self._client: AsyncOpenAI | None = None
        self._client_loop: asyncio.AbstractEventLoop | None = None

    async def _get_client(self) -> AsyncOpenAI:
        """按事件循环缓存客户端，避免跨 loop 复用导致 Event loop is closed。"""
        if not self.api_key or not self.base_url or not self.model:
            raise LLMError(
                "LLM 配置不完整：请检查 .env 中 LLM_PROVIDER / LLM_MODEL / "
                "LLM_BASE_URL / LLM_API_KEY"
            )
        loop = asyncio.get_running_loop()
        if self._client is None or self._client_loop is not loop:
            if self._client is not None:
                try:
                    await self._client.close()
                except Exception as exc:
                    logger.debug("关闭旧 LLM 客户端失败（可忽略）| error=%s", exc)
            self._client = AsyncOpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=self.timeout,
            )
            self._client_loop = loop
        return self._client

    async def chat(self, messages: list[dict[str, str]]) -> str:
        """非流式调用，用于信息抽取、JSON 修复等短请求。"""
        try:
            client = await self._get_client()
            response = await client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            return response.choices[0].message.content or ""
        except LLMError:
            raise
        except Exception as exc:
            logger.exception("LLM 非流式调用失败 | model=%s", self.model)
            raise LLMError(_describe_llm_error(exc)) from exc

    async def chat_stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        """流式调用，逐个产出文本增量，供 SSE 推送给前端。"""
        try:
            client = await self._get_client()
            stream = await client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                stream=True,
            )
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta
        except LLMError:
            raise
        except Exception as exc:
            logger.exception("LLM 流式调用失败 | model=%s", self.model)
            raise LLMError(
                _describe_llm_error(exc, "大模型流式调用失败")
            ) from exc


def _to_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _mock_current_message(text: str) -> str:
    """从抽取提示词里取回当前用户消息（本地 mock 用）。"""
    match = re.search(r'"current_message"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
    if not match:
        return text
    try:
        return json.loads(f'"{match.group(1)}"')
    except json.JSONDecodeError:
        return match.group(1)


def _mock_extract_params(text: str) -> dict[str, Any]:
    """极简规则抽取，仅用于本地跑通多轮对话流程。"""
    message = _mock_current_message(text)
    destination = re.search(r"去([\u4e00-\u9fa5A-Za-z]{2,10})", message)
    start_date = re.search(r"\d{4}-\d{1,2}-\d{1,2}", message)
    days = re.search(r"(\d+)\s*天", message)
    travelers = re.search(r"(\d+)\s*人", message)
    budget = re.search(r"预算[^\d]{0,6}(\d+)", message)
    special = re.search(r"特殊需求[:：]?\s*([^，,。\n]+)", message)
    preferences = [
        item for item in ("美食", "自然风光", "人文", "休闲") if item in message
    ]
    revision_keywords = ("修改", "调整", "换成", "换", "去掉", "增加", "改成")
    return {
        "destination": destination.group(1) if destination else "",
        "start_date": start_date.group(0) if start_date else "",
        "days": int(days.group(1)) if days else 0,
        "travelers": int(travelers.group(1)) if travelers else 0,
        "budget": f"{budget.group(1)} 元" if budget else "",
        "preferences": preferences,
        "special_requirements": special.group(1).strip() if special else "",
        "revision_instruction": (
            message if any(keyword in message for keyword in revision_keywords) else ""
        ),
    }


def _mock_build_plan(text: str) -> dict[str, Any]:
    """按提示词中的参数构造一份合法的结构化行程（本地 mock 用）。"""
    params_match = re.search(r"PARAMS_JSON:\s*(\{.*\})", text)
    params: dict[str, Any] = {}
    if params_match:
        try:
            params = json.loads(params_match.group(1))
        except json.JSONDecodeError:
            params = {}

    map_match = re.search(r"MAP_CONTEXT_JSON:\s*(\{.*\})", text)
    map_context: dict[str, Any] = {}
    if map_match:
        try:
            map_context = json.loads(map_match.group(1))
        except json.JSONDecodeError:
            map_context = {}

    revision_match = re.search(r"^REVISION:\s*(.+)$", text, re.MULTILINE)
    revision = revision_match.group(1).strip() if revision_match else ""

    destination = str(params.get("destination") or "目的地")
    days = min(max(_to_int(params.get("days"), 2), 1), 7)
    travelers = _to_int(params.get("travelers"), 1)
    preferences = params.get("preferences") or []
    if isinstance(preferences, str):
        preferences = [preferences]

    days_plan: list[dict[str, Any]] = []
    for day_index in range(1, days + 1):
        days_plan.append(
            {
                "day": day_index,
                "date": str(params.get("start_date") or ""),
                "theme": f"第 {day_index} 天：{destination}经典路线",
                "items": [
                    {
                        "type": "attraction",
                        "time": "09:00",
                        "name": f"{destination}·第{day_index}天景点",
                        "description": "结合偏好安排的代表性景点",
                        "address": "",
                        "estimated_cost": 80,
                        "tips": "建议提前查看开放时间",
                    },
                    {
                        "type": "meal",
                        "time": "12:00",
                        "name": f"{destination}特色午餐",
                        "description": "当地风味餐饮",
                        "estimated_cost": 120,
                        "tips": "",
                    },
                    {
                        "type": "transport",
                        "time": "14:00",
                        "name": "市内交通",
                        "description": "地铁 / 公交 / 打车组合",
                        "estimated_cost": 60,
                        "tips": "",
                    },
                    {
                        "type": "note",
                        "time": "18:00",
                        "name": "当日注意事项",
                        "description": "预留休息时间，注意天气变化",
                        "estimated_cost": 0,
                        "tips": "保管好随身物品",
                    },
                ],
                "daily_estimated_cost": 400,
            }
        )

    notes = ["本方案由本地 mock 模型生成，仅用于验证接口与 Agent 流程"]
    if revision:
        notes.append(f"已按你的要求更新方案：{revision}")
    if map_context.get("enabled"):
        notes.append("已结合高德地图 POI / 天气数据")

    return {
        "title": f"{destination} {days} 天行程",
        "destination": destination,
        "start_date": str(params.get("start_date") or ""),
        "days": days,
        "travelers": travelers,
        "budget": str(params.get("budget") or ""),
        "currency": "CNY",
        "preferences": preferences,
        "special_requirements": str(params.get("special_requirements") or ""),
        "total_estimated_cost": 400 * days,
        "days_plan": days_plan,
        "transport_summary": "市内以公共交通为主，远距离打车",
        "notes": notes,
        "map_context": map_context,
    }


class MockLLMService:
    """本地模拟模型：不发网络请求，用于无配额 / 403 时验证完整流程。"""

    async def chat(self, messages: list[dict[str, str]]) -> str:
        text = "\n".join(message["content"] for message in messages)
        if "[任务:信息抽取]" in text:
            return json.dumps(_mock_extract_params(text), ensure_ascii=False)
        if "[任务:JSON修复]" in text:
            start, end = text.find("{"), text.rfind("}")
            return text[start : end + 1] if start >= 0 and end > start else "{}"
        if "[任务:自然追问]" in text:
            return "好呀，咱们慢慢把行程定下来～再说说几号出发、玩几天、几个人，还有预算和偏好的玩法？"
        if "[任务:方案反思与择优]" in text:
            return json.dumps(
                {
                    "winner": "new",
                    "reason": "新方案按最新信息重新排布，更贴合当前要求。",
                    "improvements": ["已按最新参数重排逐日安排", "预算与节奏重新核算"],
                    "tradeoffs": ["部分原有安排会有调整"],
                    "advice": ["可继续补充特殊需求后再优化一版"],
                },
                ensure_ascii=False,
            )
        return "{}"

    async def chat_stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        text = "\n".join(message["content"] for message in messages)
        raw = json.dumps(_mock_build_plan(text), ensure_ascii=False)
        for index in range(0, len(raw), 32):
            yield raw[index : index + 32]
            await asyncio.sleep(0)


def create_llm_service() -> LLMService:
    """按配置创建 LLM 服务；Agent 只依赖 LLMService 协议。"""
    provider = settings.LLM_PROVIDER.strip().lower()
    if provider == "mock":
        logger.warning("LLM_PROVIDER=mock：使用本地模拟模型，不会调用真实大模型")
        return MockLLMService()

    service = OpenAICompatibleLLMService(
        api_key=settings.get_llm_api_key(),
        base_url=settings.get_llm_base_url(),
        model=settings.LLM_MODEL.strip(),
        temperature=settings.LLM_TEMPERATURE,
        timeout=settings.LLM_TIMEOUT,
        max_tokens=settings.LLM_MAX_TOKENS,
    )
    logger.info(
        "LLM 服务初始化 | provider=%s | model=%s | base_url=%s",
        provider or "未配置",
        settings.LLM_MODEL or "未配置",
        settings.get_llm_base_url() or "未配置",
    )
    return service


llm_service = create_llm_service()
