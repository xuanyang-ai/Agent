/** 美食攻略与酒店Link模块类型，与 app/schemas/life.py 对齐。 */
import type { ProvinceGroup } from './admin'

export interface FoodItem {
  id: string
  city: string
  name: string
  category: string
  rating: number
  intro: string
  recipe: string
  tips: string[]
  image: string | null
  image_source: string
}

export interface FoodOptions {
  cities: string[]
  popular_cities: string[]
  categories: string[]
  province_options: ProvinceGroup[]
  total: number
}

export interface FoodList {
  city: string
  matched: boolean
  total: number
  items: FoodItem[]
  source: string
}

export interface HotelItem {
  id: string
  city: string
  attraction: string
  name: string
  star: number
  rating: number
  price_level: string
  intro: string
  distance_km: number
  transport: string
  transport_detail: string
  image: string | null
  image_source: string
}

export interface HotelOptions {
  cities: string[]
  popular_cities: string[]
  attractions: string[]
  province_options: ProvinceGroup[]
  total: number
}

export interface HotelList {
  city: string
  attraction: string
  matched: boolean
  total: number
  items: HotelItem[]
  source: string
}
