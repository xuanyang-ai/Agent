const STORAGE_KEY = 'ai_travel_session_id'

/** 本地保存 session_id，刷新页面后仍维持同一轮规划上下文。 */
export function readSessionId(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

export function saveSessionId(sessionId: string): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, sessionId)
  } catch {
    // 隐私模式下 localStorage 可能不可用，忽略即可
  }
}

export function clearSessionId(): void {
  try {
    window.localStorage.removeItem(STORAGE_KEY)
  } catch {
    // 忽略存储异常
  }
}
