import http, {
  ApiClientError,
  authHeaders,
  baseURL,
  friendlyHttpMessage,
  networkErrorMessage,
} from './http'
import type {
  AgentMeta,
  ChatOptions,
  ChatRequest,
  ClearSessionResponse,
  ChatResponse,
  CreateSessionRequest,
  DeleteSessionResponse,
  DestinationWorkspace,
  ExtraPromptData,
  GraphContext,
  HistoryResponse,
  PlanComparison,
  PlanResponse,
  AgentMetrics,
  SessionContext,
  SessionListResponse,
  SessionResponse,
  TravelPlan,
  ToolTraceItem,
} from '../types/travel'

/** 旅游规划相关接口，路径相对 VITE_API_BASE_URL（已包含 /api/v1）。 */

export async function getAgentMeta(): Promise<AgentMeta> {
  const { data } = await http.get<AgentMeta>('/travel/meta')
  return data
}

export async function createSession(
  payload: CreateSessionRequest = {},
): Promise<SessionResponse> {
  const { data } = await http.post<SessionResponse>('/travel/sessions', payload)
  return data
}

export async function listSessions(): Promise<SessionListResponse> {
  const { data } = await http.get<SessionListResponse>('/travel/sessions', {
    params: { limit: 50 },
  })
  return data
}

export async function renameSession(
  sessionId: string,
  title: string,
): Promise<SessionResponse> {
  const { data } = await http.patch<SessionResponse>(
    `/travel/sessions/${encodeURIComponent(sessionId)}`,
    { title },
  )
  return data
}

export async function deleteSession(
  sessionId: string,
): Promise<DeleteSessionResponse> {
  const { data } = await http.delete<DeleteSessionResponse>(
    `/travel/sessions/${encodeURIComponent(sessionId)}`,
  )
  return data
}

/** 清除当前任务的对话、参数与方案（保留任务记录）。 */
export async function clearMessages(
  sessionId: string,
): Promise<ClearSessionResponse> {
  const { data } = await http.delete<ClearSessionResponse>(
    `/travel/sessions/${encodeURIComponent(sessionId)}/messages`,
  )
  return data
}

export async function getSessionContext(
  sessionId: string,
): Promise<SessionContext> {
  const { data } = await http.get<SessionContext>(
    `/travel/sessions/${encodeURIComponent(sessionId)}/context`,
  )
  return data
}

/** 右侧工作台：按目的地获取概况、景点、住宿与交通简报。 */
export async function getWorkspace(
  destination: string,
  sessionId?: string,
): Promise<DestinationWorkspace> {
  const { data } = await http.get<DestinationWorkspace>('/travel/workspace', {
    params: { destination, session_id: sessionId || undefined },
  })
  return data
}

/** 非流式对话：保留作为 SSE 不可用时的兜底。 */
export async function sendMessage(
  sessionId: string,
  message: string,
  options: ChatOptions = {},
): Promise<ChatResponse> {
  const body: ChatRequest = { message, ...options }
  const { data } = await http.post<ChatResponse>(
    `/travel/sessions/${encodeURIComponent(sessionId)}/messages`,
    body,
  )
  return data
}

export async function getHistory(sessionId: string): Promise<HistoryResponse> {
  const { data } = await http.get<HistoryResponse>(
    `/travel/sessions/${encodeURIComponent(sessionId)}/messages`,
  )
  return data
}

export async function getPlan(sessionId: string): Promise<PlanResponse> {
  const { data } = await http.get<PlanResponse>(
    `/travel/sessions/${encodeURIComponent(sessionId)}/plan`,
  )
  return data
}

/** 后端 SSE 事件回调，字段与 app/api/v1/travel.py 保持一致。 */
export interface StreamEventHandlers {
  onEvent?: () => void
  onStatus?: (data: { node?: string; status?: string; message?: string }) => void
  onDestination?: (data: {
    destination: string
    travel_params: Record<string, unknown>
  }) => void
  onToken?: (delta: string) => void
  onReplyDelta?: (delta: string, reset?: boolean) => void
  onClarification?: (data: { message: string; missing_fields: string[] }) => void
  onReflection?: (data: PlanComparison) => void
  onGraphContext?: (data: GraphContext) => void
  onReactThought?: (data: { round: number; text: string }) => void
  onToolCall?: (data: ToolTraceItem) => void
  onToolResult?: (data: {
    round: number
    id: string
    name: string
    label: string
    cache: string
    summary: string
  }) => void
  onAgentMetrics?: (data: AgentMetrics) => void
  onExtraPrompt?: (data: ExtraPromptData) => void
  onPlan?: (data: { plan: TravelPlan | null; reply: string }) => void
  onError?: (data: { code: string; message: string }) => void
  onDone?: (data: { session_id: string; status: string }) => void
}

type SsePayload = Record<string, unknown>

function readString(payload: SsePayload, key: string): string {
  const value = payload[key]
  return typeof value === 'string' ? value : ''
}

function dispatchSseBlock(block: string, handlers: StreamEventHandlers): void {
  let event = 'message'
  const dataLines: string[] = []
  for (const line of block.split('\n')) {
    const trimmed = line.trimEnd()
    if (trimmed.startsWith('event:')) event = trimmed.slice(6).trim()
    else if (trimmed.startsWith('data:')) dataLines.push(trimmed.slice(5).trim())
  }
  if (dataLines.length === 0) return

  let payload: SsePayload
  try {
    payload = JSON.parse(dataLines.join('\n')) as SsePayload
  } catch {
    return
  }
  handlers.onEvent?.()

  switch (event) {
    case 'status':
      handlers.onStatus?.({
        node: readString(payload, 'node') || undefined,
        status: readString(payload, 'status') || undefined,
        message: readString(payload, 'message') || undefined,
      })
      break
    case 'destination':
      handlers.onDestination?.({
        destination: readString(payload, 'destination'),
        travel_params:
          (payload.travel_params as Record<string, unknown> | undefined) ?? {},
      })
      break
    case 'token':
      handlers.onToken?.(readString(payload, 'delta'))
      break
    case 'reply_delta':
      handlers.onReplyDelta?.(readString(payload, 'delta'), payload.reset === true)
      break
    case 'clarification':
      handlers.onClarification?.({
        message: readString(payload, 'message'),
        missing_fields: Array.isArray(payload.missing_fields)
          ? payload.missing_fields.map(String)
          : [],
      })
      break
    case 'reflection':
      handlers.onReflection?.(payload as unknown as PlanComparison)
      break
    case 'graph_context':
      handlers.onGraphContext?.(payload as unknown as GraphContext)
      break
    case 'react_thought':
      handlers.onReactThought?.({
        round: Number(payload.round) || 0,
        text: readString(payload, 'text'),
      })
      break
    case 'tool_call':
      handlers.onToolCall?.({
        round: Number(payload.round) || 0,
        id: readString(payload, 'id'),
        name: readString(payload, 'name'),
        label: readString(payload, 'label'),
        arguments: (payload.arguments as Record<string, unknown> | undefined) ?? {},
      })
      break
    case 'tool_result':
      handlers.onToolResult?.({
        round: Number(payload.round) || 0,
        id: readString(payload, 'id'),
        name: readString(payload, 'name'),
        label: readString(payload, 'label'),
        cache: readString(payload, 'cache'),
        summary: readString(payload, 'summary'),
      })
      break
    case 'agent_metrics':
      handlers.onAgentMetrics?.(payload as unknown as AgentMetrics)
      break
    case 'extra_prompt':
      handlers.onExtraPrompt?.(payload as unknown as ExtraPromptData)
      break
    case 'plan':
      handlers.onPlan?.({
        plan: (payload.plan as TravelPlan | null) ?? null,
        reply: readString(payload, 'reply'),
      })
      break
    case 'error':
      handlers.onError?.({
        code: readString(payload, 'code') || 'internal_error',
        message: readString(payload, 'message'),
      })
      break
    case 'done':
      handlers.onDone?.({
        session_id: readString(payload, 'session_id'),
        status: readString(payload, 'status'),
      })
      break
  }
}

/** 用 fetch + ReadableStream 消费 SSE；axios 无法读流，这里单独封装。 */
export async function streamMessage(
  sessionId: string,
  message: string,
  handlers: StreamEventHandlers,
  signal?: AbortSignal,
  options: ChatOptions = {},
): Promise<void> {
  const body: ChatRequest = { message, ...options }
  let response: Response
  try {
    response = await fetch(
      `${baseURL}/travel/sessions/${encodeURIComponent(sessionId)}/messages/stream`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify(body),
        signal,
      },
    )
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiClientError(networkErrorMessage(), 'network_error')
  }

  if (!response.ok) {
    let code = 'http_error'
    try {
      const errorBody = (await response.json()) as { code?: string }
      code = errorBody.code ?? code
    } catch {
      // 错误体不是 JSON 时按状态码兜底
    }
    throw new ApiClientError(
      friendlyHttpMessage(response.status, code),
      code,
      response.status,
    )
  }
  if (!response.body) {
    throw new ApiClientError('后端未返回流式响应', 'stream_error')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const blocks = buffer.split('\n\n')
      buffer = blocks.pop() ?? ''
      for (const block of blocks) {
        dispatchSseBlock(block, handlers)
      }
    }
    buffer += decoder.decode()
    if (buffer.trim()) dispatchSseBlock(buffer, handlers)
  } finally {
    reader.releaseLock()
  }
}
