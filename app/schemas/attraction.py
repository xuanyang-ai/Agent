"""景点介绍模块的请求 / 响应模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class RouteLeg(BaseModel):
    """相邻景点之间的一段建议交通；地铁段含起讫站与站数。"""

    from_name: str = ""
    to_name: str = ""
    mode: str = "步行"
    line: str = ""
    from_station: str = ""
    to_station: str = ""
    stops: int = 0
    distance_km: float = 0.0
    duration_min: int = 0
    text: str = ""
    source: str = "estimate"


class AttractionItem(BaseModel):
    """单个景点卡片与右侧详情所需的数据。"""

    id: str
    city: str
    name: str
    type: str
    rating: int = Field(ge=0, le=100)
    intro: str = ""
    route: str = ""
    hours: str = ""
    best_time: str = ""
    detail: str = ""
    highlights: list[str] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)
    image: str | None = None
    # real=在线真实图；generated=按景点名生成的代表图；none=未附图
    image_source: str = "none"
    route_legs: list[RouteLeg] = Field(default_factory=list)


class RegionEntry(BaseModel):
    """省级行政区及其下属城市，用于景点模块城市下拉框完整选项。"""

    province: str
    cities: list[str] = Field(default_factory=list)


class ProvinceCityOption(BaseModel):
    """省分组下的单个城市；is_capital 标记省会 / 首府（排在省内首位）。"""

    value: str
    label: str
    is_capital: bool = False


class ProvinceGroupEntry(BaseModel):
    """同一首字母下的一个省级行政区及其城市列表。"""

    province: str
    type: str = "省"
    initial: str = ""
    cities: list[ProvinceCityOption] = Field(default_factory=list)


class ProvinceGroup(BaseModel):
    """按省级行政区首字母聚合的下拉分组（字母索引只对应省 / 直辖市 / 港澳台）。"""

    initial: str
    provinces: list[ProvinceGroupEntry] = Field(default_factory=list)
    city_count: int = 0


class AttractionOptionsResponse(BaseModel):
    cities: list[str] = Field(default_factory=list)
    provinces: list[str] = Field(default_factory=list)
    regions: list[RegionEntry] = Field(default_factory=list)
    types: list[str] = Field(default_factory=list)
    popular_cities: list[str] = Field(default_factory=list)
    # 去重后的扁平城市选项（value / label / province / type）
    city_options: list[dict[str, str]] = Field(default_factory=list)
    # 按省首字母分组、省会优先的城市下拉结构（景点卡册 / 交通管理共用）
    province_options: list[ProvinceGroup] = Field(default_factory=list)
    total: int = 0


class AttractionListResponse(BaseModel):
    city: str
    matched: bool
    type: str = ""
    total: int = 0
    items: list[AttractionItem] = Field(default_factory=list)
    source: str = ""