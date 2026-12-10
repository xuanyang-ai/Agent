"""美食攻略与酒店Link模块的请求 / 响应模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.attraction import ProvinceGroup


# ---------------- 美食攻略 ----------------
class FoodItem(BaseModel):
    """单个美食卡片与右侧详情（介绍 / 推荐指数 / 做法）所需数据。"""

    id: str
    city: str
    name: str
    category: str = "特色小吃"
    rating: int = Field(default=80, ge=0, le=100)
    intro: str = ""
    recipe: str = ""
    tips: list[str] = Field(default_factory=list)
    image: str | None = None
    # real=在线真实图；generated=按名称生成的代表图；none=未附图
    image_source: str = "none"


class FoodOptionsResponse(BaseModel):
    cities: list[str] = Field(default_factory=list)
    popular_cities: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    province_options: list[ProvinceGroup] = Field(default_factory=list)
    total: int = 0


class FoodListResponse(BaseModel):
    city: str
    matched: bool
    total: int = 0
    items: list[FoodItem] = Field(default_factory=list)
    source: str = ""


# ---------------- 酒店Link ----------------
class HotelItem(BaseModel):
    """景点附近酒店卡片：名称 / 图片 / 星级 / 推荐指数 / 距离 / 推荐交通。"""

    id: str
    city: str
    attraction: str = ""
    name: str
    star: int = Field(default=3, ge=1, le=5)
    rating: int = Field(default=80, ge=0, le=100)
    price_level: str = ""
    intro: str = ""
    distance_km: float = 0.0
    transport: str = ""
    transport_detail: str = ""
    image: str | None = None
    image_source: str = "none"


class HotelOptionsResponse(BaseModel):
    cities: list[str] = Field(default_factory=list)
    popular_cities: list[str] = Field(default_factory=list)
    # 当前城市可筛选的景点（与景点卡册对应）
    attractions: list[str] = Field(default_factory=list)
    province_options: list[ProvinceGroup] = Field(default_factory=list)
    total: int = 0


class HotelListResponse(BaseModel):
    city: str
    attraction: str = ""
    matched: bool
    total: int = 0
    items: list[HotelItem] = Field(default_factory=list)
    source: str = ""
