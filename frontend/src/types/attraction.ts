/** 景点卡册模块类型，与后端 app/schemas/attraction.py 对齐。 */
import type { ProvinceGroup } from './admin'

/** 相邻景点间的一段建议交通（地铁段含起讫站与站数）。 */
export interface RouteLeg {
  from_name: string
  to_name: string
  mode: string
  line: string
  from_station: string
  to_station: string
  stops: number
  distance_km: number
  duration_min: number
  text: string
  source: string
}

export interface AttractionItem {
  id: string
  city: string
  name: string
  type: string
  rating: number
  intro: string
  route: string
  hours: string
  best_time: string
  detail: string
  highlights: string[]
  tips: string[]
  image: string | null
  /** real=在线真实图；generated=生成的代表图 */
  image_source: string
  route_legs?: RouteLeg[]
}

export interface AttractionRegion {
  province: string
  cities: string[]
}

export interface AttractionOptions {
  cities: string[]
  provinces: string[]
  regions: AttractionRegion[]
  types: string[]
  popular_cities: string[]
  province_options: ProvinceGroup[]
  total: number
}

export interface AttractionListResponse {
  city: string
  matched: boolean
  type: string
  total: number
  items: AttractionItem[]
  source: string
}