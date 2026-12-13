/** 与后端 app/schemas/travel.py 对齐的数据结构（字段名保持 snake_case）。 */

export interface PlanItem {
  type: string // attraction | meal | transport | note
  time: string
  name: string
  description: string
  address: string
  estimated_cost: number
  tips: string
}

export interface DayPlan {
  day: number
  date: string
  theme: string
  items: PlanItem[]
  daily_estimated_cost: number
}

export interface TravelPlan {
  title: string
  destination: string
  start_date: string
  days: number
  travelers: number
  budget: string
  currency: string
  preferences: string[]
  special_requirements: string
  total_estimated_cost: number
  days_plan: DayPlan[]
  transport_summary: string
  notes: string[]
  map_context: Record<string, unknown>
}

export interface CreateSessionRequest {
  user_id?: string | null
  title?: string | null
}

export interface SessionResponse {
  session_id: string
  user_id: string | null
  title: string
  created_at: string
  updated_at: string
  status: string
  has_plan: boolean
  message_count: number
  last_message: string
}

/** 左侧任务列表项：由后端首条用户提问自动命名。 */
export interface SessionListItem {
  session_id: string
  user_id: string | null
  title: string
  created_at: string
  updated_at: string
  status: string
  has_plan: boolean
  message_count: number
  last_message: string
  travel_params: Record<string, unknown>
}

export interface SessionListResponse {
  sessions: SessionListItem[]
  total: number
}

export interface DeleteSessionResponse {
  session_id: string
  deleted: boolean
}

export interface ClearSessionResponse {
  session_id: string
  cleared: boolean
}

/** 中间栏底部展示的当前调用模型与运行时能力。 */
export interface AgentMeta {
  app_name: string
  version: string
  provider: string
  model: string
  model_label: string
  llm_ready: boolean
  amap_enabled: boolean
  session_backend: string
  rate_limit_per_minute: number
  auth_required: boolean
  agent_cache_mode?: string // incremental | full
  cache_enabled?: boolean
  agent_max_tool_rounds?: number
}

/** 右侧工作台顶部的当前任务上下文。 */
export interface SessionContext {
  session_id: string
  title: string
  status: string
  destination: string
  travel_params: Record<string, unknown>
  missing_fields: string[]
  has_plan: boolean
}

export interface WorkspaceHighlight {
  name: string
  category: string
  description: string
  area: string
  tips: string
}

export interface HotelSuggestion {
  area: string
  type: string
  price_level: string
  tips: string
}

export interface TransportInfo {
  arrival: string
  local: string
  tips: string[]
}

export interface WeatherInfo {
  weather: string
  temperature: string
  winddirection: string
  windpower: string
  reporttime: string
}

/** 右侧 Agent 工作台数据。 */
export interface DestinationWorkspace {
  destination: string
  matched: boolean
  tagline: string
  summary: string
  best_season: string
  climate: string
  weather: WeatherInfo | null
  highlights: WorkspaceHighlight[]
  hotels: HotelSuggestion[]
  transport: TransportInfo
  food: string[]
  notes: string[]
  source: string
  disclaimer: string
  updated_at: string
}

/** 聊天框表单里逐项填写的旅行信息。 */
export interface TravelProfile {
  destination: string
  start_date: string
  days: number | null
  travelers: number | null
  budget: string
  preferences: string[]
  special_requirements: string
  extra_notes: string
  extra_info: Record<string, string>
}

/** 对话内信息卡的额外输入项与提交数据。 */
export interface ExtraInfoField {
  key: string
  label: string
  placeholder: string
}

export interface ExtraPromptData {
  message: string
  fields: ExtraInfoField[]
  profile: Partial<TravelProfile>
}

export interface InfoSubmitPayload {
  profile: TravelProfile
  extraInfo: Record<string, string>
}

export interface ChatOptions {
  profile?: TravelProfile
  mode?: 'chat' | 'form' | 'refine'
}

export interface ChatRequest extends ChatOptions {
  message: string
}

/** 反思对比卡数据，对应后端 nodes.py 的 reflection 事件。 */
export interface PlanBrief {
  title: string
  days: number
  total_estimated_cost: number
  currency: string
  item_count: number
  highlights: string[]
}

export interface PlanChange {
  field: string
  from: string
  to: string
}

export interface PlanComparison {
  winner: 'new' | 'previous'
  reason: string
  improvements: string[]
  tradeoffs: string[]
  advice: string[]
  changes: PlanChange[]
  previous: PlanBrief
  current: PlanBrief
  budget: string
  previous_total: number
  current_total: number
}

export interface ChatResponse {
  session_id: string
  status: string // clarifying | done
  reply: string
  clarification: string | null
  missing_fields: string[]
  travel_params: Record<string, unknown>
  destination: string
  plan: TravelPlan | null
  reflection?: PlanComparison | null
  agent_metrics?: AgentMetrics | null
  tool_trace?: ToolTraceItem[]
}

export interface PlanResponse {
  session_id: string
  plan: TravelPlan | null
  updated_at: string
}

export interface HistoryMessage {
  role: string
  content: string
  created_at: string
}

export interface HistoryResponse {
  session_id: string
  messages: HistoryMessage[]
  total: number
}

/** 后端统一错误响应：app/main.py 的 _error_response */
export interface ApiError {
  code: string
  message: string
  data: unknown
  request_id: string | null
}

/** GraphRAG：本轮规划前命中的攻略图谱子图与地铁换乘信息。 */
export interface GraphEntity {
  name: string
  type: string
}

export interface GraphRelation {
  source: string
  relation: string
  target: string
}

export interface GraphContext {
  destination: string
  entity_count: number
  relation_count: number
  entities: GraphEntity[]
  relations: GraphRelation[]
  subway_lines: string[]
  sources?: string[]
}

/** ReAct function calling：本轮工具轨迹与调用统计（对应后端 tool_call / tool_result / agent_metrics 事件）。 */
export interface ToolTraceItem {
  round: number
  id: string
  name: string
  label: string
  arguments: Record<string, unknown>
  cache?: string // miss | hit | stale
  summary?: string
}

export interface AgentMetrics {
  strategy: string
  mode?: string // conversation_hit | incremental | cache | full
  reused_tools?: string[]
  tool_calls: number
  cache_hits: number
  stale: number
  react_rounds: number
  llm_rounds: number
  context_messages: number
  tools: string[]
  cache_enabled: boolean
}

/** 前端聊天消息模型（在后端历史消息基础上扩展展示字段）。 */
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  createdAt?: string
  plan?: TravelPlan | null
  status?: string
  missingFields?: string[]
  streaming?: boolean
  progress?: string
  comparison?: PlanComparison | null
  kind?: 'info-form'
  infoProfile?: TravelProfile
  infoFields?: ExtraInfoField[]
  infoDisabled?: boolean
  graphContext?: GraphContext | null
  toolTrace?: ToolTraceItem[]
  agentMetrics?: AgentMetrics | null
}
