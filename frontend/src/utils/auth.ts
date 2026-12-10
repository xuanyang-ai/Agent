/** 登录态：token 与用户资料存 localStorage，刷新后可恢复。 */
export interface AuthUser {
  id: number
  username: string
  real_name: string
  phone: string
  email: string
  role: string
  status: string
  created_at: string
}

const TOKEN_KEY = 'zhiyou_auth_token'
const USER_KEY = 'zhiyou_auth_user'

export function readAuthToken(): string {
  try {
    return window.localStorage.getItem(TOKEN_KEY) || ''
  } catch {
    return ''
  }
}

export function readAuthUser(): AuthUser | null {
  try {
    const raw = window.localStorage.getItem(USER_KEY)
    return raw ? (JSON.parse(raw) as AuthUser) : null
  } catch {
    return null
  }
}

export function saveAuth(token: string, user: AuthUser): void {
  try {
    window.localStorage.setItem(TOKEN_KEY, token)
    window.localStorage.setItem(USER_KEY, JSON.stringify(user))
  } catch {
    // 隐私模式下 localStorage 不可用时，仅保持本次会话的登录态
  }
}

export function clearAuth(): void {
  try {
    window.localStorage.removeItem(TOKEN_KEY)
    window.localStorage.removeItem(USER_KEY)
  } catch {
    // 忽略存储不可用
  }
}
