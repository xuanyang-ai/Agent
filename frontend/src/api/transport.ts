import http from './http'
import type { TransportSyncResult } from '../types/admin'
import type {
  DeleteTransportResponse,
  TransportOptions,
  TransportSchedule,
  TransportScheduleListResponse,
  TransportSchedulePayload,
  TransportScheduleQuery,
} from '../types/transport'

/** 交通管理接口，路径相对 VITE_API_BASE_URL（已包含 /api/v1）。 */

export async function getTransportOptions(): Promise<TransportOptions> {
  const { data } = await http.get<TransportOptions>('/transport/options')
  return data
}

/** 同步未来 7 天班次：优先授权接口，不可用自动降级本地排班。 */
export async function syncTransportWeek(): Promise<TransportSyncResult> {
  const { data } = await http.post<TransportSyncResult>('/transport/sync')
  return data
}

export async function listTransportSchedules(
  query: TransportScheduleQuery,
): Promise<TransportScheduleListResponse> {
  const { data } = await http.get<TransportScheduleListResponse>(
    '/transport/schedules',
    { params: query },
  )
  return data
}

export async function createTransportSchedule(
  payload: TransportSchedulePayload,
): Promise<TransportSchedule> {
  const { data } = await http.post<TransportSchedule>('/transport/schedules', payload)
  return data
}

export async function updateTransportSchedule(
  id: number,
  payload: TransportSchedulePayload,
): Promise<TransportSchedule> {
  const { data } = await http.put<TransportSchedule>(
    `/transport/schedules/${encodeURIComponent(String(id))}`,
    payload,
  )
  return data
}

export async function deleteTransportSchedule(
  id: number,
): Promise<DeleteTransportResponse> {
  const { data } = await http.delete<DeleteTransportResponse>(
    `/transport/schedules/${encodeURIComponent(String(id))}`,
  )
  return data
}
