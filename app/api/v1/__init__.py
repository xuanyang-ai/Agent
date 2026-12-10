"""v1 路由聚合：任务、对话、工作台等所有业务接口统一挂在 /api/v1 下。"""
from __future__ import annotations

from fastapi import APIRouter

from app.config import settings
from . import admin, attraction, auth, life, transport, travel

api_router = APIRouter()


def health_payload() -> dict[str, str]:
    """健康检查响应体，供根路径与 v1 复用。"""
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "env": settings.APP_ENV,
    }


@api_router.get("/health", tags=["system"], summary="v1 健康检查")
async def v1_health_check() -> dict[str, str]:
    return health_payload()


# 旅游规划业务接口（任务、对话、方案、历史、SSE 流式、目的地工作台）
api_router.include_router(travel.router)
# 交通查询界面（班次筛选、分页、增删改）
api_router.include_router(transport.router)
# 景点介绍界面（城市、类型筛选与景点详情）
api_router.include_router(attraction.router)
# 管理模块（用户 / 模型平台 / 攻略库 / 知识图谱 / 全国省市）
api_router.include_router(admin.router)
# 登录 / 注册 / 会话恢复
api_router.include_router(auth.router)
# 美食攻略 / 酒店Link
api_router.include_router(life.food_router)
api_router.include_router(life.hotel_router)
