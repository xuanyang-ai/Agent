"""旅游规划相关的 Pydantic 请求 / 响应模型。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PlanItem(BaseModel):
    """行程中的单个条目：景点 / 餐饮 / 交通 / 注意事项。"""

    model_config = ConfigDict(extra="ignore")

    type: str = "attraction"  # attraction | meal | transport | note
    time: str = ""
    name: str = "待定"
    description: str = ""
    address: str = ""
    estimated_cost: float = 0
    tips: str = ""


class DayPlan(BaseModel):
    """单日行程。"""

    model_config = ConfigDict(extra="ignore")

    day: int = 1
    date: str = ""
    theme: str = ""
    items: list[PlanItem] = Field(default_factory=list)
    daily_estimated_cost: float = 0


class TravelPlan(BaseModel):
    """结构化旅行方案，前端可直接按此结构渲染。"""

    model_config = ConfigDict(extra="ignore")

    title: str = ""
    destination: str = ""
    start_date: str = ""
    days: int = 1
    travelers: int = 1
    budget: str = ""
    currency: str = "CNY"
    preferences: list[str] = Field(default_factory=list)
    special_requirements: str = ""
    total_estimated_cost: float = 0
    days_plan: list[DayPlan] = Field(default_factory=list)
    transport_summary: str = ""
    notes: list[str] = Field(default_factory=list)
    map_context: dict[str, Any] = Field(default_factory=dict)


class CreateSessionRequest(BaseModel):
    """创建任务（会话）请求。"""

    user_id: str | None = None
    title: str | None = Field(default=None, max_length=80)


class UpdateSessionRequest(BaseModel):
    """重命名任务。"""

    title: str = Field(..., min_length=1, max_length=80)


class SessionResponse(BaseModel):
    session_id: str
    user_id: str | None = None
    title: str
    created_at: datetime
    updated_at: datetime
    status: str
    has_plan: bool
    message_count: int = 0
    last_message: str = ""


class SessionListItem(BaseModel):
    """左侧任务列表的一项。"""

    session_id: str
    user_id: str | None = None
    title: str
    created_at: datetime
    updated_at: datetime
    status: str
    has_plan: bool
    message_count: int
    last_message: str
    travel_params: dict[str, Any] = Field(default_factory=dict)


class SessionListResponse(BaseModel):
    sessions: list[SessionListItem] = Field(default_factory=list)
    total: int = 0


class DeleteSessionResponse(BaseModel):
    session_id: str
    deleted: bool = True


class ClearSessionResponse(BaseModel):
    """清空一个任务的对话、参数与方案（任务本身保留）。"""

    session_id: str
    cleared: bool = True


class AgentMetaResponse(BaseModel):
    """前端展示当前调用模型、能力开关等运行时信息。"""

    app_name: str
    version: str
    provider: str
    model: str
    model_label: str
    llm_ready: bool
    amap_enabled: bool
    session_backend: str
    rate_limit_per_minute: int
    auth_required: bool
    agent_cache_mode: str = "incremental"  # incremental | full
    cache_enabled: bool = True
    agent_max_tool_rounds: int = 6


class SessionContextResponse(BaseModel):
    """右侧工作台展示的当前任务上下文。"""

    session_id: str
    title: str
    status: str
    destination: str = ""
    travel_params: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    has_plan: bool = False


class TravelProfile(BaseModel):
    """用户在聊天框表单里逐项填写的旅行信息（可反复修改触发反思优化）。"""

    destination: str = ""
    start_date: str = ""
    days: int | None = None
    travelers: int | None = None
    budget: str = ""
    preferences: list[str] = Field(default_factory=list)
    special_requirements: str = ""
    extra_notes: str = ""
    extra_info: dict[str, str] = Field(default_factory=dict)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    profile: TravelProfile | None = None
    mode: str = "chat"  # chat | form（表单首版） | refine（表单修改后反思优化）


class ChatResponse(BaseModel):
    session_id: str
    status: str  # clarifying | done
    reply: str
    clarification: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    travel_params: dict[str, Any] = Field(default_factory=dict)
    destination: str = ""
    plan: TravelPlan | None = None
    reflection: dict[str, Any] | None = None
    # ReAct 模式的本轮工具轨迹与统计；预取模式返回对照基线
    agent_metrics: dict[str, Any] | None = None
    tool_trace: list[dict[str, Any]] = Field(default_factory=list)


class PlanResponse(BaseModel):
    session_id: str
    plan: TravelPlan | None = None
    updated_at: datetime


class MessageItem(BaseModel):
    role: str
    content: str
    created_at: datetime


class HistoryResponse(BaseModel):
    session_id: str
    messages: list[MessageItem]
    total: int


class WorkspaceHighlight(BaseModel):
    """目的地景点概况条目。"""

    name: str
    category: str = "景点"
    description: str = ""
    area: str = ""
    tips: str = ""


class HotelSuggestion(BaseModel):
    """住宿建议：按区域与档位给出，不编造具体酒店房价。"""

    area: str
    type: str = ""
    price_level: str = ""
    tips: str = ""


class TransportInfo(BaseModel):
    arrival: str = ""
    local: str = ""
    tips: list[str] = Field(default_factory=list)


class WeatherInfo(BaseModel):
    weather: str = ""
    temperature: str = ""
    winddirection: str = ""
    windpower: str = ""
    reporttime: str = ""


class DestinationWorkspace(BaseModel):
    """右侧 Agent 工作台的完整目的地简报。"""

    destination: str
    matched: bool
    tagline: str = ""
    summary: str = ""
    best_season: str = ""
    climate: str = ""
    weather: WeatherInfo | None = None
    highlights: list[WorkspaceHighlight] = Field(default_factory=list)
    hotels: list[HotelSuggestion] = Field(default_factory=list)
    transport: TransportInfo = Field(default_factory=TransportInfo)
    food: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    source: str = ""
    disclaimer: str = ""
    updated_at: datetime
