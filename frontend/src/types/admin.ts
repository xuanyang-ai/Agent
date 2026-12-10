/** 用户管理、模型平台、攻略库与知识图谱的类型，与 app/schemas/admin.py 对齐。 */
import type { TravelPlan } from './travel'

/** 省分组下的单个城市；is_capital 标记省会 / 首府（排在省内首位）。 */
export interface ProvinceCityOption {
  value: string
  label: string
  is_capital?: boolean
}

/** 同一首字母下的一个省级行政区及其城市列表。 */
export interface ProvinceGroupEntry {
  province: string
  type: string
  initial: string
  cities: ProvinceCityOption[]
}

/** 按省级行政区首字母聚合的下拉分组（字母索引只对应省 / 直辖市 / 港澳台）。 */
export interface ProvinceGroup {
  initial: string
  provinces: ProvinceGroupEntry[]
  city_count: number
}

export interface GuideChunk {
  index: number
  title: string
  topic: string
  content: string
  char_count: number
  entities: string[]
}

export interface StructuredDay {
  day: number
  title: string
  items: string[]
  attractions: string[]
  transport: string[]
}

export interface StructuredGuide {
  title: string
  destination: string
  days: number
  travelers: number
  budget: string
  preferences: string[]
  summary: string
  daily_plans: StructuredDay[]
  attractions: string[]
  hotels: string[]
  transport: string[]
  subway_lines: string[]
  food: string[]
  tips: string[]
  entity_count: number
}

export interface PromptTemplate {
  id: number
  name: string
  scene: string
  content: string
  enabled: boolean
  is_default: boolean
  updated_at: string
}

export interface PromptTemplatePayload {
  name: string
  scene?: string
  content?: string
  enabled?: boolean
  is_default?: boolean
}

export interface ItinerarySummary {
  id: number
  session_id: string
  title: string
  destination: string
  start_date: string
  days: number
  travelers: number
  budget: string
  status: string
  created_at: string
  updated_at: string
  item_count: number
  total_estimated_cost: number
}

export interface ItineraryDetail extends ItinerarySummary {
  plan: TravelPlan | null
}

export interface AdminRegion {
  province: string
  cities: string[]
}

export interface RegionOptions {
  provinces: string[]
  cities: string[]
  regions: AdminRegion[]
  total: number
}

export interface AdminUser {
  id: number
  username: string
  real_name: string
  phone: string
  email: string
  role: string
  status: string
  created_at: string
}

export interface AdminUserPayload {
  username: string
  real_name?: string
  phone?: string
  email?: string
  role?: string
  status?: string
  password?: string
}

export interface AdminUserQuery {
  username?: string
  real_name?: string
  role?: string
  status?: string
  page?: number
  page_size?: number
}

export interface AdminUserList {
  items: AdminUser[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface ModelPlatform {
  code: string
  name: string
  api_key_masked: string
  api_key_configured: boolean
  base_url: string
  model: string
  enabled: boolean
  remark: string
  updated_at: string
}

export interface ModelPlatformPayload {
  name?: string
  api_key?: string
  base_url?: string
  model?: string
  enabled?: boolean
  remark?: string
}

export interface ModelPlatformList {
  items: ModelPlatform[]
  total: number
  llm_provider: string
  llm_model: string
}

export interface ModelTestResult {
  success: boolean
  message: string
  latency_ms: number
}

export interface ActionResult {
  success: boolean
  message: string
  data?: Record<string, unknown> | null
}

export interface GuideCategory {
  id: number
  name: string
  parent_id: number
  count: number
}

export interface GuideDoc {
  id: number
  category_id: number
  category_name: string
  title: string
  file_name: string
  file_type: string
  size_kb: number
  content: string
  author: string
  created_at: string
  status: string
  graph_built: boolean
  keyword_count: number
  entity_count: number
  relation_count: number
  source: string
}

export interface GuideDocList {
  items: GuideDoc[]
  total: number
}

export interface GuideStats {
  total: number
  by_type: Record<string, number>
  built: number
  unbuilt: number
  invalid: number
  categories: number
}

export interface GuideUploadPayload {
  title: string
  file_name: string
  file_type: string
  content_base64: string
  category_id: number
  author?: string
}

export interface GraphNode {
  id: string
  name: string
  type: string
  brief: string
  x: number
  y: number
  size: number
}

export interface GraphEdge {
  id: string
  source: string
  target: string
  relation: string
}

export interface GuideGraph {
  doc_id: number
  nodes: GraphNode[]
  edges: GraphEdge[]
  backend: string
  cypher: string
}

export interface GraphNodeDetail {
  id: string
  name: string
  type: string
  brief: string
  properties: Record<string, string>
  neighbors: { name: string; type: string; relation: string }[]
}

/** GraphRAG：按目的地检索到的图谱上下文（供规划 Agent 参考）。 */
export interface TravelGraphContext {
  destination: string
  entity_count: number
  relation_count: number
  entities: { name: string; type: string }[]
  relations: { source: string; relation: string; target: string }[]
  subway_lines: string[]
  routes: string[]
  sources: string[]
  text: string
}

export interface TransportSyncResult {
  provider: string
  source: string
  synced_at: string
  count: number
  fallback: boolean
  message: string
  dates: string[]
}
