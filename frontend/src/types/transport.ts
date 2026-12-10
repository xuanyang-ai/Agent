/** 交通管理界面类型，与后端 app/schemas/transport.py 对齐。 */

export type TransportMode = '飞机' | '高铁' | '动车' | '大巴' | '地铁'

export const TRANSPORT_MODES: TransportMode[] = ['飞机', '高铁', '动车', '大巴', '地铁']

export const WEEKDAY_LABELS: Record<number, string> = {
  1: '周一',
  2: '周二',
  3: '周三',
  4: '周四',
  5: '周五',
  6: '周六',
  7: '周日',
}

import type { ProvinceGroup } from './admin'

/** 省级行政区与下属城市，用于下拉框分组。 */
export interface TransportRegion {
  province: string
  cities: string[]
}

export interface TransportSchedule {
  id: number
  schedule_no: string
  mode: TransportMode
  departure_city: string
  arrival_city: string
  departure_station: string
  arrival_station: string
  departure_time: string
  arrival_time: string
  cross_day: boolean
  duration_minutes: number
  price: number
  weekdays: number[]
  created_at: string
  updated_at: string
  /** 一周实时排班的具体运行日期，本地周班期为 null。 */
  travel_date?: string | null
}

/** 新增 / 编辑表单提交的数据；跨天与总时长可留空由后端推断。 */
export interface TransportSchedulePayload {
  schedule_no: string
  mode: TransportMode
  departure_city: string
  arrival_city: string
  departure_station: string
  arrival_station: string
  departure_time: string
  arrival_time: string
  cross_day?: boolean | null
  duration_minutes?: number | null
  price: number
  weekdays: number[]
}

export interface TransportScheduleQuery {
  departure_city?: string
  arrival_city?: string
  mode?: string
  schedule_no?: string
  date?: string
  page?: number
  page_size?: number
}

export interface TransportScheduleListResponse {
  items: TransportSchedule[]
  total: number
  page: number
  page_size: number
  total_pages: number
  source: string
  synced_at: string
  provider: string
  live: boolean
}

export interface TransportDateOption {
  value: string
  label: string
  weekday: number
}

export interface TransportOptions {
  departure_cities: string[]
  arrival_cities: string[]
  /** 全国 34 个省级行政区 + 全部地级市 */
  cities: string[]
  regions: TransportRegion[]
  province_options: ProvinceGroup[]
  modes: TransportMode[]
  dates: TransportDateOption[]
  source: string
  synced_at: string
  provider: string
}

export interface DeleteTransportResponse {
  id: number
  deleted: boolean
}
