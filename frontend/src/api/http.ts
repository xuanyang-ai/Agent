import axios, { type AxiosError } from 'axios'
import type { ApiError } from '../types/travel'
import { readAuthToken } from '../utils/auth'

/** 后端地址优先读 .env；未配置时回退到本地默认地址，保证开箱即用。 */
const DEFAULT_BASE_URL = 'http://127.0.0.1:8000/api/v1'
const baseURL = (import.meta.env.VITE_API_BASE_URL || DEFAULT_BASE_URL).replace(/\/$/, '')

/** 仅当后端开启 API_AUTH_TOKEN 时才需要配置；axios 与 fetch(SSE) 共用。 */
export const apiToken = (import.meta.env.VITE_API_TOKEN || '').trim()

export function authHeaders(): Record<string, string> {
  return apiToken ? { Authorization: `Bearer ${apiToken}` } : {}
}

/** 面向 UI 的业务错误：只保留友好提示与错误码，不暴露原始报错栈。 */
export class ApiClientError extends Error {
  readonly code: string
  readonly status?: number

  constructor(message: string, code: string, status?: number) {
    super(message)
    this.name = 'ApiClientError'
    this.code = code
    this.status = status
  }
}

/** axios 与 fetch(SSE) 共用的 HTTP 错误文案映射。 */
export function friendlyHttpMessage(status: number | undefined, code: string): string {
  if (status === 404) return '任务已失效，请新建任务后重试'
  if (status === 422) return '消息不能为空，且不能超过 2000 字'
  if (status === 401 || status === 403) return '接口鉴权失败，请检查 VITE_API_TOKEN 配置'
  if (status === 429) return '请求过于频繁，请稍后再试'
  if (status !== undefined && status >= 500) {
    return code === 'llm_error'
      ? 'AI 服务暂时不可用，请稍后重试'
      : '后端服务异常，请稍后重试'
  }
  return '请求失败，请稍后重试'
}

/** 浏览器在 CORS 预检被拒时也会报网络错误，文案里区分两种可能。 */
export function networkErrorMessage(): string {
  const origin = typeof window === 'undefined' ? '' : window.location.origin
  return `无法连接后端或跨域请求被拒绝（当前页面 ${origin}），请确认 ${baseURL} 已启动且 CORS 已放行`
}

function normalizeError(error: AxiosError<ApiError | string>): ApiClientError {
  const status = error.response?.status
  const raw = error.response?.data
  const payload: ApiError | undefined =
    typeof raw === 'object' && raw !== null ? (raw as ApiError) : undefined
  const code = payload?.code ?? 'http_error'

  // 登录 / 注册等业务校验错误直接展示后端文案（如「用户名或密码不正确」）
  if (status === 400 && payload?.message) {
    return new ApiClientError(payload.message, code, status)
  }
  if (error.code === 'ECONNABORTED') {
    return new ApiClientError('请求超时，请稍后重试', 'timeout')
  }
  if (!error.response) {
    return new ApiClientError(networkErrorMessage(), 'network_error')
  }
  return new ApiClientError(friendlyHttpMessage(status, code), code, status)
}

const http = axios.create({
  baseURL,
  timeout: 120_000,
  headers: { 'Content-Type': 'application/json', ...authHeaders() },
})

http.interceptors.request.use(
  (config) => {
    config.headers.set('X-Client', 'zhiyou-agent-web')
    const userToken = readAuthToken()
    if (userToken) config.headers.set('X-Auth-Token', userToken)
    if (apiToken) config.headers.set('Authorization', `Bearer ${apiToken}`)
    return config
  },
  (error: AxiosError<ApiError | string>) => Promise.reject(normalizeError(error)),
)

http.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiError | string>) => Promise.reject(normalizeError(error)),
)

export default http
export { baseURL }
