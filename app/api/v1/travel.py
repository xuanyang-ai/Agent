"""智游Agent助手业务接口：任务（会话）、对话、SSE 流式、行程与工作台。

所有响应结构见 app/schemas/travel.py；统一前缀 /api/v1。
"""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.agent.graph import run_travel_agent
from app.agent.prompts import REQUIRED_FIELD_LABELS
from app.agent.state import StreamEmitter, TravelAgentState
from app.config import settings
from app.exceptions import NotFoundError
from app.schemas.travel import (
    AgentMetaResponse,
    ChatRequest,
    ClearSessionResponse,
    ChatResponse,
    CreateSessionRequest,
    DeleteSessionResponse,
    DestinationWorkspace,
    HistoryResponse,
    MessageItem,
    PlanResponse,
    SessionContextResponse,
    SessionListItem,
    SessionListResponse,
    SessionResponse,
    TravelPlan,
    UpdateSessionRequest,
)
from app.services.admin_store import admin_store
from app.services.destination_service import destination_service
from app.services.session_store import SessionRecord, session_store
from app.utils.logger import get_logger

router = APIRouter(prefix="/travel", tags=["travel"])
logger = get_logger(__name__)


async def _get_session_or_404(session_id: str) -> SessionRecord:
    session = await session_store.get(session_id)
    if session is None:
        raise NotFoundError(f"会话不存在：{session_id}")
    return session


def _diff_params(old: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """计算表单相对上一轮的变化，供反思对比与修改指令使用。"""
    keys = ("destination", "start_date", "days", "travelers", "budget", "preferences")
    changes: dict[str, Any] = {}
    for key in keys:
        new_value = profile.get(key)
        if new_value in (None, "", [], 0):
            continue
        old_value = old.get(key)
        if old_value in (None, "", [], 0):
            continue
        if str(new_value) != str(old_value):
            changes[key] = {"from": str(old_value), "to": str(new_value)}
    extra_info = {
        str(key): str(value).strip()
        for key, value in (profile.get("extra_info") or {}).items()
        if str(value).strip()
    }
    if extra_info:
        changes["extra_info"] = {
            "from": "未补充",
            "to": "；".join(extra_info.values())[:80],
        }
    return changes


def _build_initial_state(session: SessionRecord, payload: ChatRequest) -> TravelAgentState:
    """把存储中的会话恢复成 LangGraph 状态，并注入表单信息与上一版方案。"""
    history = [
        {"role": message.role, "content": message.content}
        for message in session.messages
    ]
    history.append({"role": "user", "content": payload.message})
    profile = payload.profile.model_dump() if payload.profile else None
    mode = payload.mode if payload.mode in ("chat", "form", "refine") else "chat"
    return {
        "session_id": session.session_id,
        "messages": history,
        "travel_params": dict(session.travel_params),
        "plan": session.plan.model_dump(mode="json") if session.plan else None,
        "profile": profile,
        "param_changes": _diff_params(dict(session.travel_params), profile or {}),
        "mode": mode,
        "reflection": None,
        "missing_fields": [],
        "clarification": "",
        "revision_instruction": "",
        "map_context": {},
        "plan_markdown": "",
        "status": "collecting",
        "error": None,
    }  # type: ignore[return-value]


async def _persist_round(
    session_id: str, user_message: str, final_state: dict[str, Any]
) -> str:
    """把本轮对话、旅行参数与方案写回会话存储。"""
    status = final_state.get("status")
    await session_store.append_message(session_id, "user", user_message)

    if status == "done" and final_state.get("plan"):
        plan = final_state["plan"]
        reply = final_state.get("reply") or (
            f"已生成 {plan.get('days', 1)} 天行程方案：{plan.get('title', '旅行计划')}。"
        )
        await session_store.save_state(
            session_id,
            travel_params=final_state.get("travel_params") or {},
            plan=plan,
            status="done",
        )
        # 同步写入行程单：同一任务只保留最新一版「最终确定」的行程
        try:
            admin_store.upsert_itinerary(session_id, plan)
        except Exception as exc:
            logger.warning("行程单写入失败 | session_id=%s | error=%s", session_id, exc)
    else:
        reply = (
            final_state.get("reply")
            or final_state.get("clarification")
            or "请继续补充旅行信息。"
        )
        await session_store.save_state(
            session_id,
            travel_params=final_state.get("travel_params") or {},
            status="clarifying",
        )

    await session_store.append_message(session_id, "assistant", reply)
    return reply


def _to_chat_response(
    session_id: str, final_state: dict[str, Any], reply: str
) -> ChatResponse:
    plan_data = final_state.get("plan")
    params = final_state.get("travel_params") or {}
    return ChatResponse(
        session_id=session_id,
        status=final_state.get("status", "error"),
        reply=reply,
        clarification=final_state.get("clarification") or None,
        missing_fields=final_state.get("missing_fields") or [],
        travel_params=params,
        destination=str(params.get("destination") or ""),
        plan=TravelPlan.model_validate(plan_data) if plan_data else None,
        reflection=final_state.get("reflection"),
        agent_metrics=final_state.get("agent_metrics"),
        tool_trace=final_state.get("tool_trace") or [],
    )


def _to_session_response(session: SessionRecord) -> SessionResponse:
    return SessionResponse(
        session_id=session.session_id,
        user_id=session.user_id,
        title=session.title,
        created_at=session.created_at,
        updated_at=session.updated_at,
        status=session.status,
        has_plan=session.plan is not None,
        message_count=session.message_count,
        last_message=session.last_message,
    )


def _format_sse(event: dict[str, Any]) -> str:
    """按 SSE 协议格式化一个事件。"""
    payload = json.dumps(event["data"], ensure_ascii=False, default=str)
    return f"event: {event['event']}\ndata: {payload}\n\n"


@router.get(
    "/meta",
    response_model=AgentMetaResponse,
    tags=["system"],
    summary="获取当前调用模型与运行时能力",
)
async def get_agent_meta() -> AgentMetaResponse:
    """前端中间栏底部展示当前模型名称，并据此提示 LLM / 地图能力状态。"""
    return AgentMetaResponse(
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        provider=settings.LLM_PROVIDER.strip() or "未配置",
        model=settings.LLM_MODEL.strip(),
        model_label=settings.llm_display_name,
        llm_ready=settings.llm_configured,
        amap_enabled=bool(settings.AMAP_WEB_API_KEY.strip()),
        session_backend=settings.SESSION_BACKEND.strip().lower(),
        rate_limit_per_minute=settings.RATE_LIMIT_PER_MINUTE,
        auth_required=settings.auth_required,
        agent_cache_mode=settings.AGENT_CACHE_MODE.strip().lower(),
        cache_enabled=settings.AGENT_CACHE_MODE.strip().lower() != "full",
        agent_max_tool_rounds=settings.AGENT_MAX_TOOL_ROUNDS,
    )


@router.get(
    "/workspace",
    response_model=DestinationWorkspace,
    summary="获取目的地工作台简报",
    description="返回目的地概况、景点、住宿建议与交通信息；可选 session_id 用于补充已收集偏好。",
)
async def get_workspace(
    destination: str = Query(..., min_length=1, max_length=60),
    session_id: str | None = Query(default=None),
) -> DestinationWorkspace:
    travel_params: dict[str, Any] = {}
    if session_id:
        session = await session_store.get(session_id)
        if session is not None:
            travel_params = session.travel_params
    return await destination_service.build_workspace(destination, travel_params)


@router.get(
    "/sessions",
    response_model=SessionListResponse,
    summary="获取任务列表（按最近更新排序）",
)
async def list_sessions(
    user_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> SessionListResponse:
    records = await session_store.list_sessions(user_id=user_id, limit=limit)
    sessions = [
        SessionListItem(
            session_id=record.session_id,
            user_id=record.user_id,
            title=record.title,
            created_at=record.created_at,
            updated_at=record.updated_at,
            status=record.status,
            has_plan=record.plan is not None,
            message_count=record.message_count,
            last_message=record.last_message,
            travel_params=record.travel_params,
        )
        for record in records
    ]
    return SessionListResponse(sessions=sessions, total=len(sessions))


@router.post(
    "/sessions",
    response_model=SessionResponse,
    status_code=201,
    summary="创建旅游规划任务",
)
async def create_session(payload: CreateSessionRequest) -> SessionResponse:
    session = await session_store.create(payload.user_id, payload.title)
    return _to_session_response(session)


@router.patch(
    "/sessions/{session_id}",
    response_model=SessionResponse,
    summary="重命名任务",
)
async def rename_session(
    session_id: str, payload: UpdateSessionRequest
) -> SessionResponse:
    await _get_session_or_404(session_id)
    session = await session_store.rename(session_id, payload.title.strip())
    if session is None:
        raise NotFoundError(f"会话不存在：{session_id}")
    return _to_session_response(session)


@router.delete(
    "/sessions/{session_id}",
    response_model=DeleteSessionResponse,
    summary="删除任务及其对话",
)
async def delete_session(session_id: str) -> DeleteSessionResponse:
    deleted = await session_store.delete(session_id)
    if not deleted:
        raise NotFoundError(f"会话不存在：{session_id}")
    return DeleteSessionResponse(session_id=session_id, deleted=True)


@router.delete(
    "/sessions/{session_id}/messages",
    response_model=ClearSessionResponse,
    summary="清空任务对话（保留任务）",
)
async def clear_session_messages(session_id: str) -> ClearSessionResponse:
    """前端回答框的「清除」按钮：清空历史、参数与方案，任务记录保留。"""
    cleared = await session_store.clear_messages(session_id)
    if not cleared:
        raise NotFoundError(f"会话不存在：{session_id}")
    return ClearSessionResponse(session_id=session_id, cleared=True)


@router.get(
    "/sessions/{session_id}/context",
    response_model=SessionContextResponse,
    summary="获取当前任务上下文（工作台顶部）",
)
async def get_session_context(session_id: str) -> SessionContextResponse:
    session = await _get_session_or_404(session_id)
    params = session.travel_params or {}
    missing = [field for field in REQUIRED_FIELD_LABELS if not params.get(field)]
    return SessionContextResponse(
        session_id=session.session_id,
        title=session.title,
        status=session.status,
        destination=str(params.get("destination") or ""),
        travel_params=params,
        missing_fields=missing,
        has_plan=session.plan is not None,
    )


@router.post(
    "/sessions/{session_id}/messages",
    response_model=ChatResponse,
    summary="提交任务（非流式）",
)
async def chat(session_id: str, payload: ChatRequest) -> ChatResponse:
    session = await _get_session_or_404(session_id)
    initial_state = _build_initial_state(session, payload)
    final_state = await run_travel_agent(initial_state)
    reply = await _persist_round(session_id, payload.message, final_state)
    return _to_chat_response(session_id, final_state, reply)


@router.post(
    "/sessions/{session_id}/messages/stream",
    summary="提交任务（SSE 流式）",
    description=(
        "返回 text/event-stream。事件类型：status（节点进度）、"
        "destination（已识别目的地）、token（LLM 增量）、"
        "reply_delta（可展示的流式回复增量）、clarification（必要信息追问）、"
        "reflection（新旧方案反思对比）、extra_prompt（额外信息询问）、"
        "graph_context（GraphRAG 命中的图谱子图与地铁换乘）、"
        "react_thought（第 N 轮 Thought）、tool_call（标准 function calling 调用）、"
        "tool_result（Observation 与缓存命中状态）、agent_metrics（本轮调用统计）、"
        "plan（最终结构化方案）、error、done。"
    ),
)
async def chat_stream(session_id: str, payload: ChatRequest) -> StreamingResponse:
    session = await _get_session_or_404(session_id)
    initial_state = _build_initial_state(session, payload)
    emitter = StreamEmitter()

    async def run_agent() -> None:
        try:
            final_state = await run_travel_agent(initial_state, emitter)
            await _persist_round(session_id, payload.message, final_state)
            await emitter.emit(
                "done",
                {"session_id": session_id, "status": final_state.get("status")},
            )
        except asyncio.CancelledError:
            logger.info("流式任务被取消 | session_id=%s", session_id)
            raise
        except Exception as exc:
            logger.exception("流式 Agent 执行失败 | session_id=%s", session_id)
            await emitter.emit(
                "error",
                {
                    "code": getattr(exc, "code", "internal_error"),
                    "message": str(exc),
                },
            )
            # 出错也补一个 done，保证前端能收尾，不会停在「执行中」
            await emitter.emit("done", {"session_id": session_id, "status": "error"})
        finally:
            await emitter.close()

    task = asyncio.create_task(run_agent())

    async def event_stream() -> AsyncIterator[str]:
        try:
            async for event in emitter:
                yield _format_sse(event)
                # 逐帧节流：避免浏览器一次性收到全部帧，保证回复逐字流式显示
                if event["event"] in ("reply_delta", "token"):
                    await asyncio.sleep(0.01)
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/sessions/{session_id}/plan",
    response_model=PlanResponse,
    summary="获取结构化规划结果",
)
async def get_plan(session_id: str) -> PlanResponse:
    session = await _get_session_or_404(session_id)
    return PlanResponse(
        session_id=session_id,
        plan=session.plan,
        updated_at=session.updated_at,
    )


@router.get(
    "/sessions/{session_id}/messages",
    response_model=HistoryResponse,
    summary="获取历史对话",
)
async def get_history(session_id: str) -> HistoryResponse:
    session = await _get_session_or_404(session_id)
    messages = [
        MessageItem(
            role=message.role,
            content=message.content,
            created_at=message.created_at,
        )
        for message in session.messages
    ]
    return HistoryResponse(
        session_id=session_id,
        messages=messages,
        total=len(messages),
    )
