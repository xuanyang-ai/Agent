import http from './http'
import type { AttractionListResponse, AttractionOptions } from '../types/attraction'

/** 景点介绍接口，路径相对 VITE_API_BASE_URL（已包含 /api/v1）。 */

export async function getAttractionOptions(): Promise<AttractionOptions> {
  const { data } = await http.get<AttractionOptions>('/attractions/options')
  return data
}

export async function listAttractions(
  city: string,
  type?: string,
): Promise<AttractionListResponse> {
  const { data } = await http.get<AttractionListResponse>('/attractions', {
    params: { city, type: type || undefined },
  })
  return data
}
