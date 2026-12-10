"""用户管理、模型平台、攻略库与知识图谱的请求 / 响应模型。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.attraction import ProvinceGroup, RegionEntry


# ---------------- 用户管理 ----------------
class UserItem(BaseModel):
    id: int
    username: str
    real_name: str = ""
    phone: str = ""
    email: str = ""
    role: str = "普通用户"
    status: str = "正常"
    created_at: str = ""


class UserPayload(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    real_name: str = Field(default="", max_length=40)
    phone: str = Field(default="", max_length=20)
    email: str = Field(default="", max_length=80)
    role: str = "普通用户"
    status: str = "正常"
    password: str = Field(default="", max_length=128)


class UserListResponse(BaseModel):
    items: list[UserItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 10
    total_pages: int = 0


class ActionResponse(BaseModel):
    success: bool = True
    message: str = ""
    data: dict[str, Any] | None = None


# ---------------- 模型 / API 平台管理 ----------------
class ModelPlatform(BaseModel):
    code: str
    name: str
    api_key_masked: str = ""
    api_key_configured: bool = False
    base_url: str = ""
    model: str = ""
    enabled: bool = True
    remark: str = ""
    updated_at: str = ""


class ModelPlatformPayload(BaseModel):
    name: str | None = None
    api_key: str | None = None
    base_url: str | None = None
    model: str | None = None
    enabled: bool | None = None
    remark: str | None = None


class ModelPlatformListResponse(BaseModel):
    items: list[ModelPlatform] = Field(default_factory=list)
    total: int = 0
    llm_provider: str = ""
    llm_model: str = ""


class ModelTestResponse(BaseModel):
    success: bool
    message: str
    latency_ms: int = 0


# ---------------- 攻略库 / 知识图谱 ----------------
class GuideCategory(BaseModel):
    id: int
    name: str
    parent_id: int = 0
    count: int = 0


class GuideDoc(BaseModel):
    id: int
    category_id: int
    category_name: str = ""
    title: str
    file_name: str
    file_type: str
    size_kb: float = 0
    content: str = ""
    author: str = "系统管理员"
    created_at: str = ""
    status: str = "未构建"
    graph_built: bool = False
    keyword_count: int = 0
    entity_count: int = 0
    relation_count: int = 0
    source: str = "seed"


class GuideDocListResponse(BaseModel):
    items: list[GuideDoc] = Field(default_factory=list)
    total: int = 0


class GuideStats(BaseModel):
    total: int = 0
    by_type: dict[str, int] = Field(default_factory=dict)
    built: int = 0
    unbuilt: int = 0
    invalid: int = 0
    categories: int = 0


class GuideUploadPayload(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    file_name: str = Field(min_length=1, max_length=160)
    file_type: str = "TXT"
    content_base64: str = ""
    category_id: int = 1
    author: str = "系统管理员"


class GraphNode(BaseModel):
    id: str
    name: str
    type: str
    brief: str = ""
    x: float = 0
    y: float = 0
    size: int = 18


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relation: str


class GraphResponse(BaseModel):
    doc_id: int
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    backend: str = "sqlite"
    cypher: str = ""


class GraphNodeDetail(BaseModel):
    id: str
    name: str
    type: str
    brief: str = ""
    properties: dict[str, str] = Field(default_factory=dict)
    neighbors: list[dict[str, str]] = Field(default_factory=list)


class GraphTravelContext(BaseModel):
    """GraphRAG 检索结果：规划前命中与目的地相关的图谱子图。"""

    destination: str = ""
    entity_count: int = 0
    relation_count: int = 0
    entities: list[dict[str, str]] = Field(default_factory=list)
    relations: list[dict[str, str]] = Field(default_factory=list)
    subway_lines: list[str] = Field(default_factory=list)
    routes: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    text: str = ""


# ---------------- 全国省市 ----------------
class RegionOptions(BaseModel):
    provinces: list[str] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list)
    regions: list[RegionEntry] = Field(default_factory=list)
    city_options: list[dict[str, str]] = Field(default_factory=list)
    province_options: list[ProvinceGroup] = Field(default_factory=list)
    total: int = 0


# ---------------- 结构化攻略 / 语义切分 ----------------
class GuideChunk(BaseModel):
    index: int
    title: str = ""
    topic: str = "概览"
    content: str = ""
    char_count: int = 0
    entities: list[str] = Field(default_factory=list)


class StructuredGuide(BaseModel):
    title: str = ""
    destination: str = ""
    days: int = 0
    travelers: int = 0
    budget: str = ""
    preferences: list[str] = Field(default_factory=list)
    summary: str = ""
    daily_plans: list[dict[str, Any]] = Field(default_factory=list)
    attractions: list[str] = Field(default_factory=list)
    hotels: list[str] = Field(default_factory=list)
    transport: list[str] = Field(default_factory=list)
    subway_lines: list[str] = Field(default_factory=list)
    food: list[str] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)
    entity_count: int = 0


# ---------------- Prompt 模板 ----------------
class PromptTemplate(BaseModel):
    id: int
    name: str
    scene: str = "itinerary"
    content: str = ""
    enabled: bool = True
    is_default: bool = False
    updated_at: str = ""


class PromptTemplatePayload(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    scene: str = "itinerary"
    content: str = ""
    enabled: bool = True
    is_default: bool = False


# ---------------- 行程单 ----------------
class ItinerarySummary(BaseModel):
    id: int
    session_id: str
    title: str
    destination: str = ""
    start_date: str = ""
    days: int = 0
    travelers: int = 0
    budget: str = ""
    status: str = "已确定"
    created_at: str = ""
    updated_at: str = ""
    item_count: int = 0
    total_estimated_cost: float = 0


class ItineraryDetail(ItinerarySummary):
    plan: dict[str, Any] | None = None


# ---------------- 实时交通同步 ----------------
class TransportSyncResponse(BaseModel):
    provider: str
    source: str
    synced_at: str
    count: int = 0
    fallback: bool = False
    message: str = ""
    dates: list[str] = Field(default_factory=list)
