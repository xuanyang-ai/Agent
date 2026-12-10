"""交通管理界面：班次请求 / 响应 / 筛选项的 Pydantic 模型。"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.attraction import ProvinceGroup

TransportMode = Literal["飞机", "高铁", "动车", "大巴", "地铁"]

TRANSPORT_MODES: tuple[str, ...] = ("飞机", "高铁", "动车", "大巴", "地铁")
WEEKDAY_LABELS: dict[int, str] = {
    1: "周一",
    2: "周二",
    3: "周三",
    4: "周四",
    5: "周五",
    6: "周六",
    7: "周日",
}
ALL_WEEKDAYS: list[int] = [1, 2, 3, 4, 5, 6, 7]

_TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class TransportScheduleBase(BaseModel):
    """班次的可编辑字段；跨天与总时长留空时由起降时间自动推断。"""

    schedule_no: str = Field(min_length=1, max_length=24)
    mode: TransportMode
    departure_city: str = Field(min_length=1, max_length=30)
    arrival_city: str = Field(min_length=1, max_length=30)
    departure_station: str = Field(default="", max_length=60)
    arrival_station: str = Field(default="", max_length=60)
    departure_time: str
    arrival_time: str
    cross_day: bool | None = None
    duration_minutes: int | None = Field(default=None, ge=0, le=10080)
    price: float = Field(ge=0, le=1_000_000)
    weekdays: list[int] = Field(default_factory=lambda: list(ALL_WEEKDAYS))

    @field_validator("schedule_no", "departure_city", "arrival_city")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("不能为空")
        return cleaned

    @field_validator("departure_station", "arrival_station")
    @classmethod
    def _strip_optional_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("departure_time", "arrival_time")
    @classmethod
    def _check_time(cls, value: str) -> str:
        if not _TIME_PATTERN.fullmatch(value):
            raise ValueError("时间格式应为 HH:MM（24 小时制）")
        return value

    @field_validator("weekdays")
    @classmethod
    def _check_weekdays(cls, value: list[int]) -> list[int]:
        days = sorted({int(day) for day in value if 1 <= int(day) <= 7})
        return days or list(ALL_WEEKDAYS)


class TransportScheduleCreate(TransportScheduleBase):
    """新增班次请求。"""


class TransportScheduleUpdate(TransportScheduleBase):
    """编辑班次请求（全量更新）。"""


class TransportScheduleOut(BaseModel):
    """班次列表 / 详情响应。"""

    id: int
    schedule_no: str
    mode: TransportMode
    departure_city: str
    arrival_city: str
    departure_station: str
    arrival_station: str
    departure_time: str
    arrival_time: str
    cross_day: bool
    duration_minutes: int
    price: float
    weekdays: list[int]
    created_at: datetime
    updated_at: datetime
    # 实时同步的一周班次带有具体运行日期；本地周班期为 None
    travel_date: str | None = None


class TransportScheduleListResponse(BaseModel):
    items: list[TransportScheduleOut] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 10
    total_pages: int = 0
    # 数据来源展示：第三方实时接口 / 本地演示排班
    source: str = ""
    synced_at: str = ""
    provider: str = ""
    live: bool = False


class DeleteTransportResponse(BaseModel):
    id: int
    deleted: bool = True


class TransportDateOption(BaseModel):
    value: str
    label: str
    weekday: int


class TransportOptionsResponse(BaseModel):
    """筛选栏下拉选项：城市、交通方式与今天起一周内的日期。"""

    departure_cities: list[str] = Field(default_factory=list)
    arrival_cities: list[str] = Field(default_factory=list)
    # 全国 34 个省级行政区及其城市，供下拉框完整展示与搜索
    cities: list[str] = Field(default_factory=list)
    regions: list[dict] = Field(default_factory=list)
    # 去重后的扁平城市选项，前端直接使用，避免重复与卡顿
    city_options: list[dict[str, str]] = Field(default_factory=list)
    # 按省首字母分组、省会优先的城市下拉结构
    province_options: list[ProvinceGroup] = Field(default_factory=list)
    modes: list[str] = Field(default_factory=list)
    dates: list[TransportDateOption] = Field(default_factory=list)
    source: str = ""
    synced_at: str = ""
    provider: str = ""
