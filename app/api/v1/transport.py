"""交通管理接口：全国省市筛选项、一周班次同步、分页查询与增删改。"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Query

from app.exceptions import BadRequestError, NotFoundError
from app.schemas.admin import TransportSyncResponse
from app.schemas.transport import (
    TRANSPORT_MODES,
    WEEKDAY_LABELS,
    DeleteTransportResponse,
    TransportDateOption,
    TransportOptionsResponse,
    TransportScheduleCreate,
    TransportScheduleListResponse,
    TransportScheduleOut,
    TransportScheduleUpdate,
)
from app.services import transport_provider
from app.services.region_service import all_cities, city_options, load_regions, province_city_options
from app.services.transport_store import transport_store

router = APIRouter(prefix="/transport", tags=["transport"])


def _parse_date(value: str | None) -> int:
    """把日期筛选转换成 ISO 星期（1=周一 … 7=周日）。"""
    if not value:
        return 0
    try:
        target = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise BadRequestError("日期格式应为 YYYY-MM-DD") from exc
    today = date.today()
    if not today <= target <= today + timedelta(days=6):
        raise BadRequestError("日期只能选择今天起一周内的日期")
    return target.isoweekday()


@router.get(
    "/options",
    response_model=TransportOptionsResponse,
    summary="交通筛选项（全国省市、方式、未来一周日期）",
)
async def get_transport_options() -> TransportOptionsResponse:
    departure_cities, arrival_cities = await transport_store.distinct_cities()
    state = await transport_provider.ensure_synced()
    today = date.today()
    dates = []
    for offset in range(7):
        target = today + timedelta(days=offset)
        weekday = target.isoweekday()
        dates.append(
            TransportDateOption(
                value=target.isoformat(),
                label=f"{target.month:02d}-{target.day:02d} {WEEKDAY_LABELS[weekday]}",
                weekday=weekday,
            )
        )
    return TransportOptionsResponse(
        departure_cities=departure_cities,
        arrival_cities=arrival_cities,
        cities=all_cities(),
        regions=load_regions(),
        city_options=city_options(),
        province_options=province_city_options(),
        modes=list(TRANSPORT_MODES),
        dates=dates,
        source=state.source,
        synced_at=state.synced_at,
        provider=state.provider,
    )


@router.post(
    "/sync", response_model=TransportSyncResponse,
    summary="同步未来 7 天交通班次（授权接口 / 本地排班降级）",
)
async def sync_transport_week() -> TransportSyncResponse:
    state = await transport_provider.sync_week()
    return TransportSyncResponse(
        provider=state.provider, source=state.source, synced_at=state.synced_at,
        count=len(state.rows), fallback=state.fallback, message=state.message,
        dates=state.dates,
    )


@router.get(
    "/schedules",
    response_model=TransportScheduleListResponse,
    summary="分页查询班次（选择具体日期时返回一周实时排班）",
)
async def list_transport_schedules(
    departure_city: str | None = Query(default=None),
    arrival_city: str | None = Query(default=None),
    mode: str | None = Query(default=None),
    schedule_no: str | None = Query(default=None, max_length=24),
    travel_date: str | None = Query(default=None, alias="date"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
) -> TransportScheduleListResponse:
    if mode and mode not in TRANSPORT_MODES:
        raise BadRequestError("不支持的交通方式")
    _parse_date(travel_date)
    state = await transport_provider.ensure_synced()
    use_live = bool(travel_date) and bool(state.rows)

    if use_live:
        items, total = transport_provider.list_live(
            departure_city=(departure_city or "").strip(),
            arrival_city=(arrival_city or "").strip(),
            mode=(mode or "").strip(),
            schedule_no=(schedule_no or "").strip(),
            travel_date=(travel_date or "").strip(),
            page=page, page_size=page_size,
        )
    else:
        items, total = await transport_store.list(
            departure_city=(departure_city or "").strip(),
            arrival_city=(arrival_city or "").strip(),
            mode=(mode or "").strip(),
            schedule_no=(schedule_no or "").strip(),
            weekday=_parse_date(travel_date),
            page=page,
            page_size=page_size,
        )
    total_pages = (total + page_size - 1) // page_size
    return TransportScheduleListResponse(
        items=[TransportScheduleOut.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        source=state.source if use_live else "本地班次库",
        synced_at=state.synced_at if use_live else "",
        provider=state.provider if use_live else "local",
        live=use_live,
    )


@router.post(
    "/schedules",
    response_model=TransportScheduleOut,
    status_code=201,
    summary="新增班次",
)
async def create_transport_schedule(
    payload: TransportScheduleCreate,
) -> TransportScheduleOut:
    row = await transport_store.create(payload.model_dump())
    return TransportScheduleOut.model_validate(row)


@router.put(
    "/schedules/{schedule_id}",
    response_model=TransportScheduleOut,
    summary="编辑班次",
)
async def update_transport_schedule(
    schedule_id: int, payload: TransportScheduleUpdate
) -> TransportScheduleOut:
    row = await transport_store.update(schedule_id, payload.model_dump())
    if row is None:
        raise NotFoundError(f"班次不存在：{schedule_id}")
    return TransportScheduleOut.model_validate(row)


@router.delete(
    "/schedules/{schedule_id}",
    response_model=DeleteTransportResponse,
    summary="删除班次",
)
async def delete_transport_schedule(schedule_id: int) -> DeleteTransportResponse:
    deleted = await transport_store.delete(schedule_id)
    if not deleted:
        raise NotFoundError(f"班次不存在：{schedule_id}")
    return DeleteTransportResponse(id=schedule_id, deleted=True)
