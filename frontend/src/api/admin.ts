import http from './http'
import type {
  ActionResult,
  GuideChunk,
  ItineraryDetail,
  ItinerarySummary,
  PromptTemplate,
  PromptTemplatePayload,
  StructuredGuide,
  AdminUser,
  AdminUserList,
  AdminUserPayload,
  AdminUserQuery,
  GraphNodeDetail,
  GuideCategory,
  GuideDoc,
  GuideDocList,
  GuideGraph,
  GuideStats,
  GuideUploadPayload,
  ModelPlatform,
  ModelPlatformList,
  ModelPlatformPayload,
  ModelTestResult,
  RegionOptions,
  TravelGraphContext,
} from '../types/admin'

/** 管理模块接口，路径相对 VITE_API_BASE_URL（已包含 /api/v1）。 */

export async function getRegions(): Promise<RegionOptions> {
  const { data } = await http.get<RegionOptions>('/admin/regions')
  return data
}

// ---------------- 用户管理 ----------------
export async function listUsers(query: AdminUserQuery = {}): Promise<AdminUserList> {
  const { data } = await http.get<AdminUserList>('/admin/users', { params: query })
  return data
}

export async function createUser(payload: AdminUserPayload): Promise<AdminUser> {
  const { data } = await http.post<AdminUser>('/admin/users', payload)
  return data
}

export async function updateUser(id: number, payload: AdminUserPayload): Promise<AdminUser> {
  const { data } = await http.patch<AdminUser>(`/admin/users/${id}`, payload)
  return data
}

export async function deleteUser(id: number): Promise<ActionResult> {
  const { data } = await http.delete<ActionResult>(`/admin/users/${id}`)
  return data
}

export async function resetUserPassword(id: number, password = '123456'): Promise<ActionResult> {
  const { data } = await http.post<ActionResult>(`/admin/users/${id}/reset-password`, { password })
  return data
}

export async function toggleUser(id: number): Promise<AdminUser> {
  const { data } = await http.post<AdminUser>(`/admin/users/${id}/toggle`)
  return data
}

// ---------------- 模型 / API 平台 ----------------
export async function listModelPlatforms(): Promise<ModelPlatformList> {
  const { data } = await http.get<ModelPlatformList>('/admin/model-platforms')
  return data
}

export async function refreshModelPlatforms(): Promise<ModelPlatformList> {
  const { data } = await http.post<ModelPlatformList>('/admin/model-platforms/refresh')
  return data
}

export async function updateModelPlatform(
  code: string,
  payload: ModelPlatformPayload,
): Promise<ModelPlatform> {
  const { data } = await http.patch<ModelPlatform>(`/admin/model-platforms/${code}`, payload)
  return data
}

export async function testModelPlatform(code: string): Promise<ModelTestResult> {
  const { data } = await http.post<ModelTestResult>(`/admin/model-platforms/${code}/test`)
  return data
}

// ---------------- 攻略库与知识图谱 ----------------
export async function listGuideCategories(): Promise<GuideCategory[]> {
  const { data } = await http.get<GuideCategory[]>('/admin/guide/categories')
  return data
}

export async function listGuideDocs(
  categoryId = 0,
  keyword = '',
): Promise<GuideDocList> {
  const { data } = await http.get<GuideDocList>('/admin/guide/docs', {
    params: { category_id: categoryId || undefined, keyword: keyword || undefined },
  })
  return data
}

export async function getGuideDoc(id: number): Promise<GuideDoc> {
  const { data } = await http.get<GuideDoc>(`/admin/guide/docs/${id}`)
  return data
}

export async function getGuideStats(): Promise<GuideStats> {
  const { data } = await http.get<GuideStats>('/admin/guide/stats')
  return data
}

export async function uploadGuideDoc(payload: GuideUploadPayload): Promise<GuideDoc> {
  const { data } = await http.post<GuideDoc>('/admin/guide/docs', payload)
  return data
}

export async function deleteGuideDoc(id: number): Promise<ActionResult> {
  const { data } = await http.delete<ActionResult>(`/admin/guide/docs/${id}`)
  return data
}

export async function extractGuideDoc(id: number): Promise<ActionResult> {
  const { data } = await http.post<ActionResult>(`/admin/guide/docs/${id}/extract`)
  return data
}

export async function buildGuideGraph(id: number): Promise<GuideGraph> {
  const { data } = await http.post<GuideGraph>(`/admin/guide/docs/${id}/graph/build`)
  return data
}

export async function getGuideGraph(id: number): Promise<GuideGraph> {
  const { data } = await http.get<GuideGraph>(`/admin/guide/docs/${id}/graph`)
  return data
}

export async function getGraphNode(id: number, nodeId: string): Promise<GraphNodeDetail> {
  const { data } = await http.get<GraphNodeDetail>(
    `/admin/guide/docs/${id}/graph/nodes/${encodeURIComponent(nodeId)}`,
  )
  return data
}

export async function getGraphBackend(): Promise<Record<string, unknown>> {
  const { data } = await http.get<Record<string, unknown>>('/admin/graph/backend')
  return data
}

/** GraphRAG：查看按目的地检索到的图谱关系（与 Agent 规划时使用的上下文一致）。 */
export async function getTravelGraphContext(destination: string): Promise<TravelGraphContext> {
  const { data } = await http.get<TravelGraphContext>('/admin/graph/travel-context', {
    params: { destination },
  })
  return data
}

// ---------------- 结构化攻略 / 语义切分 / 精选攻略 ----------------
export async function getStructuredGuide(id: number): Promise<StructuredGuide> {
  const { data } = await http.get<StructuredGuide>(`/admin/guide/docs/${id}/structured`)
  return data
}

export async function segmentGuideDoc(id: number): Promise<GuideChunk[]> {
  const { data } = await http.post<GuideChunk[]>(`/admin/guide/docs/${id}/segment`)
  return data
}

export async function getGuideSegments(id: number): Promise<GuideChunk[]> {
  const { data } = await http.get<GuideChunk[]>(`/admin/guide/docs/${id}/segments`)
  return data
}

export async function importCuratedGuides(): Promise<ActionResult> {
  const { data } = await http.post<ActionResult>('/admin/guide/curated/import')
  return data
}

// ---------------- Prompt 模板 ----------------
export async function listPromptTemplates(): Promise<PromptTemplate[]> {
  const { data } = await http.get<PromptTemplate[]>('/admin/prompt-templates')
  return data
}

export async function createPromptTemplate(payload: PromptTemplatePayload): Promise<PromptTemplate> {
  const { data } = await http.post<PromptTemplate>('/admin/prompt-templates', payload)
  return data
}

export async function updatePromptTemplate(
  id: number,
  payload: PromptTemplatePayload,
): Promise<PromptTemplate> {
  const { data } = await http.patch<PromptTemplate>(`/admin/prompt-templates/${id}`, payload)
  return data
}

export async function deletePromptTemplate(id: number): Promise<ActionResult> {
  const { data } = await http.delete<ActionResult>(`/admin/prompt-templates/${id}`)
  return data
}

export async function activatePromptTemplate(id: number): Promise<PromptTemplate> {
  const { data } = await http.post<PromptTemplate>(`/admin/prompt-templates/${id}/activate`)
  return data
}

export async function getActivePrompt(scene = 'itinerary'): Promise<{ scene: string; content: string }> {
  const { data } = await http.get<{ scene: string; content: string }>(
    '/admin/prompt-templates/active', { params: { scene } },
  )
  return data
}

// ---------------- 行程单 ----------------
export async function listItineraries(): Promise<ItinerarySummary[]> {
  const { data } = await http.get<ItinerarySummary[]>('/admin/itineraries')
  return data
}

export async function getItinerary(id: number): Promise<ItineraryDetail> {
  const { data } = await http.get<ItineraryDetail>(`/admin/itineraries/${id}`)
  return data
}

export async function deleteItinerary(id: number): Promise<ActionResult> {
  const { data } = await http.delete<ActionResult>(`/admin/itineraries/${id}`)
  return data
}

export async function batchDeleteItineraries(ids: number[]): Promise<ActionResult> {
  const { data } = await http.post<ActionResult>('/admin/itineraries/batch-delete', { ids })
  return data
}

export async function saveItineraryFromSession(sessionId: string): Promise<ItineraryDetail> {
  const { data } = await http.post<ItineraryDetail>(
    `/admin/itineraries/from-session/${encodeURIComponent(sessionId)}`,
  )
  return data
}
