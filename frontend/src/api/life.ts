import http from './http'
import type {
  FoodList,
  FoodOptions,
  HotelList,
  HotelOptions,
} from '../types/life'

/** 美食攻略与酒店Link接口，路径相对 VITE_API_BASE_URL（已包含 /api/v1）。 */

export async function getFoodOptions(): Promise<FoodOptions> {
  const { data } = await http.get<FoodOptions>('/food/options')
  return data
}

export async function listFoods(city: string): Promise<FoodList> {
  const { data } = await http.get<FoodList>('/food', { params: { city } })
  return data
}

export async function getHotelOptions(city = ''): Promise<HotelOptions> {
  const { data } = await http.get<HotelOptions>('/hotel/options', {
    params: { city: city || undefined },
  })
  return data
}

export async function listHotels(
  city: string,
  attraction = '',
): Promise<HotelList> {
  const { data } = await http.get<HotelList>('/hotel', {
    params: { city, attraction: attraction || undefined },
  })
  return data
}
