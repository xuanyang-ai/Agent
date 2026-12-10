"""管理模块接口：用户管理、模型平台、攻略库与知识图谱、全国省市。

统一挂在 /api/v1/admin 下，全部使用标准库 / 现有依赖，离线环境即可联调。
"""
from __future__ import annotations

import time
from typing import Any

import httpx
from fastapi import APIRouter, Body, Query

from app.config import settings
from app.exceptions import BadRequestError, NotFoundError
from app.schemas.admin import (
    ActionResponse,
    GraphNodeDetail,
    GraphResponse,
    GraphTravelContext,
    GuideCategory,
    GuideChunk,
    GuideDoc,
    GuideDocListResponse,
    GuideStats,
    GuideUploadPayload,
    ItineraryDetail,
    ItinerarySummary,
    ModelPlatform,
    ModelPlatformListResponse,
    ModelPlatformPayload,
    ModelTestResponse,
    PromptTemplate,
    PromptTemplatePayload,
    RegionOptions,
    StructuredGuide,
    UserItem,
    UserListResponse,
    UserPayload,
)
from app.schemas.attraction import RegionEntry
from app.services import graph_service, guide_parser
from app.services.admin_store import admin_store
from app.services.region_service import all_cities, all_provinces, city_options, load_regions, province_city_options
from app.services.session_store import session_store
from app.utils.logger import get_logger

router = APIRouter(prefix="/admin", tags=["admin"])
logger = get_logger(__name__)


# ---------------- 全国省市 ----------------
@router.get("/regions", response_model=RegionOptions, summary="全国省份与城市下拉选项")
async def get_regions() -> RegionOptions:
    regions = [RegionEntry(**row) for row in load_regions()]
    cities = all_cities()
    return RegionOptions(
        provinces=all_provinces(), cities=cities, regions=regions,
        city_options=city_options(), province_options=province_city_options(),
        total=len(cities),
    )


# ---------------- 用户管理 ----------------
@router.get("/users", response_model=UserListResponse, summary="用户列表（搜索 + 分页）")
async def list_users(
    username: str = Query(default=""),
    real_name: str = Query(default=""),
    role: str = Query(default=""),
    status: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
) -> UserListResponse:
    items, total = admin_store.list_users(
        username=username, real_name=real_name, role=role, status=status,
        page=page, page_size=page_size,
    )
    return UserListResponse(
        items=[UserItem.model_validate(item) for item in items], total=total,
        page=page, page_size=page_size,
        total_pages=max((total + page_size - 1) // page_size, 1),
    )


@router.post("/users", response_model=UserItem, status_code=201, summary="添加用户")
async def create_user(payload: UserPayload) -> UserItem:
    try:
        return UserItem.model_validate(admin_store.create_user(payload.model_dump()))
    except ValueError as exc:
        raise BadRequestError(str(exc)) from exc


@router.patch("/users/{user_id}", response_model=UserItem, summary="编辑用户")
async def update_user(user_id: int, payload: UserPayload) -> UserItem:
    data = payload.model_dump()
    if not data.get("username"):
        raise BadRequestError("用户名不能为空")
    try:
        item = admin_store.update_user(user_id, data)
    except ValueError as exc:
        raise BadRequestError(str(exc)) from exc
    if item is None:
        raise NotFoundError(f"用户不存在：{user_id}")
    return UserItem.model_validate(item)


@router.delete("/users/{user_id}", response_model=ActionResponse, summary="删除用户")
async def delete_user(user_id: int) -> ActionResponse:
    if not admin_store.delete_user(user_id):
        raise NotFoundError(f"用户不存在：{user_id}")
    return ActionResponse(message="用户已删除")


@router.post("/users/{user_id}/reset-password", response_model=ActionResponse, summary="重置密码")
async def reset_password(
    user_id: int, password: str = Body(default="123456", embed=True)
) -> ActionResponse:
    if not admin_store.reset_password(user_id, password):
        raise NotFoundError(f"用户不存在：{user_id}")
    return ActionResponse(message="密码已重置")


@router.post("/users/{user_id}/toggle", response_model=UserItem, summary="启用 / 禁用用户")
async def toggle_user(user_id: int) -> UserItem:
    item = admin_store.toggle_user(user_id)
    if item is None:
        raise NotFoundError(f"用户不存在：{user_id}")
    return UserItem.model_validate(item)


# ---------------- 模型 / API 平台管理 ----------------
@router.get(
    "/model-platforms", response_model=ModelPlatformListResponse,
    summary="API 平台与大模型配置列表",
)
async def list_model_platforms() -> ModelPlatformListResponse:
    items = admin_store.list_platforms()
    return ModelPlatformListResponse(
        items=[ModelPlatform.model_validate(item) for item in items],
        total=len(items),
        llm_provider=settings.LLM_PROVIDER.strip() or "未配置",
        llm_model=settings.LLM_MODEL.strip() or "未配置",
    )


@router.patch(
    "/model-platforms/{code}", response_model=ModelPlatform, summary="编辑平台配置"
)
async def update_model_platform(code: str, payload: ModelPlatformPayload) -> ModelPlatform:
    item = admin_store.update_platform(code, payload.model_dump(exclude_none=True))
    if item is None:
        raise NotFoundError(f"平台不存在：{code}")
    return ModelPlatform.model_validate(item)


@router.post(
    "/model-platforms/{code}/test", response_model=ModelTestResponse,
    summary="测试平台连通性",
)
async def test_model_platform(code: str) -> ModelTestResponse:
    platform = admin_store.get_platform(code)
    if platform is None:
        raise NotFoundError(f"平台不存在：{code}")
    started = time.perf_counter()
    if not platform["api_key_configured"]:
        return ModelTestResponse(
            success=False, message=f"{platform['name']} 尚未配置 API Key",
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
    if settings.LLM_PROVIDER.strip().lower() == "mock":
        return ModelTestResponse(
            success=True, message="mock 模式下仅校验配置，凭据已保存",
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            response = await client.get(
                f"{platform['base_url'].rstrip('/')}/models",
                headers={"Authorization": f"Bearer {_secret(code)}"},
            )
        ok = response.status_code < 500
        return ModelTestResponse(
            success=ok,
            message=f"{platform['name']} 接口响应 {response.status_code}",
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
    except Exception as exc:
        return ModelTestResponse(
            success=False, message=f"连接失败：{str(exc)[:80]}",
            latency_ms=int((time.perf_counter() - started) * 1000),
        )


def _secret(code: str) -> str:
    with admin_store._connect() as connection:  # noqa: SLF001 - 管理端读取密钥用于连通性测试
        row = connection.execute(
            "SELECT api_key FROM model_platforms WHERE code = ?", (code,)
        ).fetchone()
    return (row["api_key"] if row else "") or ""


@router.post(
    "/model-platforms/refresh", response_model=ModelPlatformListResponse,
    summary="刷新平台列表",
)
async def refresh_model_platforms() -> ModelPlatformListResponse:
    return await list_model_platforms()


# ---------------- 攻略库 ----------------
@router.get(
    "/guide/categories", response_model=list[GuideCategory], summary="攻略分类树"
)
async def list_guide_categories() -> list[GuideCategory]:
    return [GuideCategory.model_validate(row) for row in admin_store.list_categories()]


@router.get(
    "/guide/docs", response_model=GuideDocListResponse, summary="攻略文档列表"
)
async def list_guide_docs(
    category_id: int = Query(default=0), keyword: str = Query(default="")
) -> GuideDocListResponse:
    items = admin_store.list_docs(category_id=category_id, keyword=keyword)
    return GuideDocListResponse(
        items=[GuideDoc.model_validate(item) for item in items], total=len(items)
    )


@router.get("/guide/stats", response_model=GuideStats, summary="攻略库统计")
async def guide_stats() -> GuideStats:
    return GuideStats.model_validate(admin_store.stats())


@router.get("/guide/docs/{doc_id}", response_model=GuideDoc, summary="攻略文档详情")
async def get_guide_doc(doc_id: int) -> GuideDoc:
    doc = admin_store.get_doc(doc_id)
    if doc is None:
        raise NotFoundError(f"攻略文档不存在：{doc_id}")
    return GuideDoc.model_validate(doc)


@router.post(
    "/guide/docs", response_model=GuideDoc, status_code=201,
    summary="上传攻略文档（base64，支持 TXT/PDF/WORD/EXCEL）",
)
async def upload_guide_doc(payload: GuideUploadPayload) -> GuideDoc:
    doc = admin_store.create_doc(payload.model_dump())
    return GuideDoc.model_validate(doc)


@router.delete(
    "/guide/docs/{doc_id}", response_model=ActionResponse, summary="删除攻略文档"
)
async def delete_guide_doc(doc_id: int) -> ActionResponse:
    if not admin_store.delete_doc(doc_id):
        raise NotFoundError(f"攻略文档不存在：{doc_id}")
    return ActionResponse(message="文档与图谱已删除")


@router.post(
    "/guide/docs/{doc_id}/extract", response_model=ActionResponse,
    summary="提取文档内容与关键词",
)
async def extract_guide_doc(doc_id: int) -> ActionResponse:
    doc = admin_store.get_doc(doc_id)
    if doc is None:
        raise NotFoundError(f"攻略文档不存在：{doc_id}")
    keywords = graph_service.keywords(doc["content"])
    structured = guide_parser.parse_structured_guide(doc["content"], doc["title"])
    return ActionResponse(
        message=(
            f"已提取结构化攻略：{structured['destination'] or '未识别目的地'}"
            f" · {len(structured['daily_plans'])} 段行程 · {len(keywords)} 个关键词"
        ),
        data={
            "content": doc["content"],
            "keywords": keywords,
            "count": len(keywords),
            "structured": structured,
        },
    )


# ---------------- 知识图谱 ----------------
@router.post(
    "/guide/docs/{doc_id}/graph/build", response_model=GraphResponse,
    summary="解析实体关系并构建知识图谱（可选 Neo4j）",
)
async def build_graph(doc_id: int) -> GraphResponse:
    result = graph_service.build(doc_id)
    if result is None:
        raise NotFoundError(f"攻略文档不存在：{doc_id}")
    return GraphResponse.model_validate(result)


@router.get(
    "/guide/docs/{doc_id}/graph", response_model=GraphResponse,
    summary="获取文档知识图谱",
)
async def get_graph(doc_id: int) -> GraphResponse:
    result = graph_service.read(doc_id)
    if result is None:
        raise NotFoundError(f"攻略文档不存在：{doc_id}")
    if not result["nodes"]:
        result = graph_service.build(doc_id) or result
    return GraphResponse.model_validate(result)


@router.get(
    "/guide/docs/{doc_id}/graph/nodes/{node_id}", response_model=GraphNodeDetail,
    summary="图谱节点简信息与邻接关系",
)
async def get_graph_node(doc_id: int, node_id: str) -> GraphNodeDetail:
    detail = admin_store.node_detail(doc_id, node_id)
    if detail is None:
        raise NotFoundError(f"图谱节点不存在：{node_id}")
    return GraphNodeDetail.model_validate(detail)


@router.get(
    "/graph/travel-context", response_model=GraphTravelContext,
    summary="GraphRAG：按目的地检索攻略图谱上下文（含地铁换乘）",
)
async def graph_travel_context(
    destination: str = Query(..., min_length=1, max_length=30),
) -> GraphTravelContext:
    return GraphTravelContext.model_validate(graph_service.travel_context(destination))


# ---------------- 结构化攻略 / 语义切分 / 精选攻略 ----------------
@router.get(
    "/guide/docs/{doc_id}/structured", response_model=StructuredGuide,
    summary="获取文档内的结构化旅游攻略",
)
async def get_structured_guide(doc_id: int) -> StructuredGuide:
    doc = admin_store.get_doc(doc_id)
    if doc is None:
        raise NotFoundError(f"攻略文档不存在：{doc_id}")
    return StructuredGuide.model_validate(
        guide_parser.parse_structured_guide(doc["content"], doc["title"])
    )


@router.post(
    "/guide/docs/{doc_id}/segment", response_model=list[GuideChunk],
    summary="对攻略文档做语义切分并保存",
)
async def segment_guide_doc(doc_id: int) -> list[GuideChunk]:
    doc = admin_store.get_doc(doc_id)
    if doc is None:
        raise NotFoundError(f"攻略文档不存在：{doc_id}")
    chunks = guide_parser.segment_document(doc["content"])
    admin_store.save_chunks(doc_id, chunks)
    return [GuideChunk.model_validate(chunk) for chunk in chunks]


@router.get(
    "/guide/docs/{doc_id}/segments", response_model=list[GuideChunk],
    summary="读取已保存的语义切分结果",
)
async def get_guide_segments(doc_id: int) -> list[GuideChunk]:
    if admin_store.get_doc(doc_id) is None:
        raise NotFoundError(f"攻略文档不存在：{doc_id}")
    return [GuideChunk.model_validate(chunk) for chunk in admin_store.get_chunks(doc_id)]


@router.post(
    "/guide/curated/import", response_model=ActionResponse,
    summary="一键导入内置精选旅游攻略（按标题幂等）",
)
async def import_curated_guides() -> ActionResponse:
    count = admin_store.import_curated_guides()
    return ActionResponse(
        message=f"已导入 {count} 篇精选攻略（已存在的不重复导入）",
        data={"count": count},
    )


# ---------------- Prompt 模板管理 ----------------
@router.get(
    "/prompt-templates", response_model=list[PromptTemplate],
    summary="Prompt 模板列表",
)
async def list_prompt_templates() -> list[PromptTemplate]:
    return [PromptTemplate.model_validate(item) for item in admin_store.list_prompt_templates()]


@router.get("/prompt-templates/active", summary="Agent 当前使用的 Prompt 模板")
async def active_prompt_template(scene: str = Query(default="itinerary")) -> dict[str, Any]:
    return {"scene": scene, "content": admin_store.active_prompt(scene)}


@router.post(
    "/prompt-templates", response_model=PromptTemplate, status_code=201,
    summary="新增 Prompt 模板",
)
async def create_prompt_template(payload: PromptTemplatePayload) -> PromptTemplate:
    return PromptTemplate.model_validate(
        admin_store.create_prompt_template(payload.model_dump())
    )


@router.patch(
    "/prompt-templates/{template_id}", response_model=PromptTemplate,
    summary="编辑 Prompt 模板",
)
async def update_prompt_template(
    template_id: int, payload: PromptTemplatePayload,
) -> PromptTemplate:
    item = admin_store.update_prompt_template(template_id, payload.model_dump())
    if item is None:
        raise NotFoundError(f"Prompt 模板不存在：{template_id}")
    return PromptTemplate.model_validate(item)


@router.delete(
    "/prompt-templates/{template_id}", response_model=ActionResponse,
    summary="删除 Prompt 模板",
)
async def delete_prompt_template(template_id: int) -> ActionResponse:
    if not admin_store.delete_prompt_template(template_id):
        raise NotFoundError(f"Prompt 模板不存在：{template_id}")
    return ActionResponse(message="Prompt 模板已删除")


@router.post(
    "/prompt-templates/{template_id}/activate", response_model=PromptTemplate,
    summary="设为 Agent 默认使用的模板",
)
async def activate_prompt_template(template_id: int) -> PromptTemplate:
    item = admin_store.activate_prompt_template(template_id)
    if item is None:
        raise NotFoundError(f"Prompt 模板不存在：{template_id}")
    return PromptTemplate.model_validate(item)


# ---------------- 行程单 ----------------
@router.get(
    "/itineraries", response_model=list[ItinerarySummary],
    summary="行程单列表（当前 + 历史行程）",
)
async def list_itineraries() -> list[ItinerarySummary]:
    return [ItinerarySummary.model_validate(item) for item in admin_store.list_itineraries()]


@router.post(
    "/itineraries/from-session/{session_id}", response_model=ItineraryDetail,
    summary="把某次任务的最终方案保存为行程单",
)
async def save_itinerary_from_session(session_id: str) -> ItineraryDetail:
    session = await session_store.get(session_id)
    if session is None:
        raise NotFoundError(f"会话不存在：{session_id}")
    if session.plan is None:
        raise BadRequestError("该任务尚未生成行程方案")
    itinerary_id = admin_store.upsert_itinerary(
        session_id, session.plan.model_dump(mode="json")
    )
    return ItineraryDetail.model_validate(admin_store.get_itinerary(itinerary_id))


@router.get(
    "/itineraries/{itinerary_id}", response_model=ItineraryDetail,
    summary="行程单详情（含完整逐日方案）",
)
async def get_itinerary(itinerary_id: int) -> ItineraryDetail:
    item = admin_store.get_itinerary(itinerary_id)
    if item is None:
        raise NotFoundError(f"行程单不存在：{itinerary_id}")
    return ItineraryDetail.model_validate(item)


@router.delete(
    "/itineraries/{itinerary_id}", response_model=ActionResponse,
    summary="删除行程单",
)
async def delete_itinerary(itinerary_id: int) -> ActionResponse:
    if not admin_store.delete_itinerary(itinerary_id):
        raise NotFoundError(f"行程单不存在：{itinerary_id}")
    return ActionResponse(message="行程单已删除")


@router.post(
    "/itineraries/batch-delete", response_model=ActionResponse,
    summary="批量删除行程单",
)
async def batch_delete_itineraries(payload: dict[str, Any] = Body(...)) -> ActionResponse:
    ids = payload.get("ids") or []
    if not isinstance(ids, list) or not ids:
        raise BadRequestError("请至少选择一份行程单")
    clean: list[int] = []
    for value in ids:
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise BadRequestError("行程单编号格式不正确")
        clean.append(value)
    deleted = admin_store.delete_itineraries(clean)
    if not deleted:
        raise NotFoundError("所选行程单不存在")
    return ActionResponse(message=f"已删除 {deleted} 份行程单", data={"deleted": deleted})


@router.get("/graph/backend", summary="知识图谱后端状态")
async def graph_backend() -> dict[str, Any]:
    return {
        "backend": "neo4j" if settings.NEO4J_URI.strip() else "sqlite",
        "uri": settings.NEO4J_URI.strip(),
        "configured": bool(settings.NEO4J_URI.strip()),
        "cypher": graph_service.CYPHER_EXAMPLE,
    }
