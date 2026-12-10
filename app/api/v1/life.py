"""美食攻略与酒店Link接口：统一挂在 /api/v1 下（/food 与 /hotel）。"""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.schemas.life import (
    FoodListResponse,
    FoodOptionsResponse,
    HotelListResponse,
    HotelOptionsResponse,
)
from app.services.food_service import food_service
from app.services.hotel_service import hotel_service

food_router = APIRouter(prefix="/food", tags=["food"])
hotel_router = APIRouter(prefix="/hotel", tags=["hotel"])


@food_router.get(
    "/options", response_model=FoodOptionsResponse, summary="美食筛选项（城市 / 分类）"
)
async def get_food_options() -> FoodOptionsResponse:
    return food_service.options()


@food_router.get(
    "", response_model=FoodListResponse, summary="按城市推荐当地美食（含介绍 / 指数 / 做法）"
)
async def list_foods(
    city: str = Query(..., min_length=1, max_length=30),
) -> FoodListResponse:
    result = food_service.search(city)
    await food_service.attach_images(result.items)
    return result


@hotel_router.get(
    "/options", response_model=HotelOptionsResponse, summary="酒店筛选项（城市 / 可筛选景点）"
)
async def get_hotel_options(
    city: str = Query(default="", max_length=30),
) -> HotelOptionsResponse:
    return hotel_service.options(city)


@hotel_router.get(
    "", response_model=HotelListResponse, summary="按城市 + 景点查询附近酒店"
)
async def list_hotels(
    city: str = Query(..., min_length=1, max_length=30),
    attraction: str = Query(default="", max_length=40),
) -> HotelListResponse:
    result = hotel_service.search(city, attraction)
    await hotel_service.attach_images(result.items)
    return result
