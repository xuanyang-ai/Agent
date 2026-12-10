<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ApiClientError } from '../api/http'
import {
  buildGuideGraph,
  deleteGuideDoc,
  extractGuideDoc,
  getGraphNode,
  getGuideGraph,
  getGuideStats,
  listGuideCategories,
  listGuideDocs,
  getTravelGraphContext,
  segmentGuideDoc,
  uploadGuideDoc,
} from '../api/admin'
import type {
  GraphEdge,
  GraphNode,
  GraphNodeDetail,
  GuideCategory,
  GuideChunk,
  GuideDoc,
  GuideGraph,
  GuideStats,
  StructuredGuide,
  TravelGraphContext,
} from '../types/admin'

const emit = defineEmits<{ back: [] }>()

const TYPE_COLORS: Record<string, string> = {
  城市: '#2f8f84', 目的地: '#f2763b', 景点: '#4b86c8',
  酒店: '#d9534f', 交通站点: '#3f7f9d', 交通线路: '#896ac4',
  地铁线路: '#6c4ba6', 地铁站: '#3f7f9d', 餐饮: '#d3942a', 旅行主题: '#3f9d6d',
}
const TYPE_KEYS = Object.keys(TYPE_COLORS)
const FILE_TYPES = ['PDF', 'WORD', 'EXCEL', 'TXT'] as const

/** 攻略库为空时的推荐主题：仅作上传引导，不写入数据库。 */
const RECOMMENDED_GUIDES = [
  { title: '成都 3 天美食慢游攻略', tag: '美食 · 慢游' },
  { title: '上海城市深度五日攻略', tag: '城市 · 深度' },
  { title: '杭州西湖两日游路线', tag: '路线 · 短途' },
  { title: '云南大理自然风光四日行程', tag: '自然风光' },
  { title: '西安历史文化三日游', tag: '人文 · 历史' },
  { title: '旅行安全与行前准备指南', tag: '行前准备' },
]

const categories = ref<GuideCategory[]>([])
const docs = ref<GuideDoc[]>([])
const stats = ref<GuideStats>({ total: 0, by_type: {}, built: 0, unbuilt: 0, invalid: 0, categories: 0 })
const activeCategory = ref(0)
const activeType = ref('')
const activeStatus = ref('')
const graphDestination = ref('')
const travelContext = ref<TravelGraphContext | null>(null)
const contextLoading = ref(false)
const keyword = ref('')
const selectedId = ref(0)
const selectedDoc = ref<GuideDoc | null>(null)
const viewMode = ref<'content' | 'graph'>('content')
const graph = ref<GuideGraph | null>(null)
const nodeDetail = ref<GraphNodeDetail | null>(null)
const extractedKeywords = ref<string[]>([])
const contentPreview = ref('')
const structuredGuide = ref<StructuredGuide | null>(null)
const guideChunks = ref<GuideChunk[]>([])
const segmentLoading = ref(false)
const loading = ref(false)
const graphLoading = ref(false)
const uploading = ref(false)
const fullscreen = ref(false)
const notice = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

/** 内置示例攻略仅用于离线 GraphRAG 演示，不在攻略库界面呈现。 */
const userDocs = computed(() => docs.value.filter((doc) => doc.source === 'upload'))
const userStats = computed(() => {
  const list = userDocs.value
  const byType: Record<string, number> = {}
  for (const doc of list) byType[doc.file_type] = (byType[doc.file_type] || 0) + 1
  return {
    total: list.length,
    by_type: byType,
    built: list.filter((doc) => doc.status === '已构建').length,
    unbuilt: list.filter((doc) => doc.status === '未构建').length,
    invalid: list.filter((doc) => doc.status === '无有效知识').length,
  }
})

// 图谱节点可拖拽：复制一份可写坐标，边实时跟随
const graphNodes = ref<GraphNode[]>([])
const zoom = ref(1)
const MIN_ZOOM = 0.5
const MAX_ZOOM = 3
const viewBox = computed(() => {
  const width = 1000 / zoom.value
  const height = 640 / zoom.value
  return `${(1000 - width) / 2} ${(640 - height) / 2} ${width} ${height}`
})

function zoomBy(delta: number): void {
  zoom.value = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round((zoom.value + delta) * 10) / 10))
}

function onWheel(event: WheelEvent): void {
  zoomBy(event.deltaY < 0 ? 0.1 : -0.1)
}

const draggingId = ref<string | null>(null)
const svgRef = ref<SVGSVGElement | null>(null)
let dragStart = { x: 0, y: 0, moved: false }
let noticeTimer: number | undefined

function syncGraphNodes(): void {
  graphNodes.value = (graph.value?.nodes || []).map((node) => ({ ...node }))
}

/** 用 SVG 的 CTM 逆矩阵换算坐标，缩放 viewBox 后拖拽仍然准确。 */
function svgCoords(event: MouseEvent): { x: number; y: number } {
  const svg = svgRef.value
  const matrix = svg?.getScreenCTM()
  if (!svg || !matrix) return { x: 0, y: 0 }
  const point = svg.createSVGPoint()
  point.x = event.clientX
  point.y = event.clientY
  const local = point.matrixTransform(matrix.inverse())
  return { x: local.x, y: local.y }
}

function onNodeDown(event: MouseEvent, node: GraphNode): void {
  draggingId.value = node.id
  const position = svgCoords(event)
  dragStart = { x: position.x, y: position.y, moved: false }
}

function onSvgMove(event: MouseEvent): void {
  if (!draggingId.value) return
  const position = svgCoords(event)
  if (Math.abs(position.x - dragStart.x) + Math.abs(position.y - dragStart.y) > 4) {
    dragStart.moved = true
  }
  const node = graphNodes.value.find((item) => item.id === draggingId.value)
  if (!node) return
  node.x = Math.max(0, Math.min(100, (position.x - 50) / 9))
  node.y = Math.max(0, Math.min(100, (position.y - 30) / 5.7))
}

function onSvgUp(): void {
  const id = draggingId.value
  draggingId.value = null
  if (id && !dragStart.moved) void pickNode(id)
}

function resetLayout(): void {
  syncGraphNodes()
  zoom.value = 1
  showNotice('已恢复初始图谱布局与 100% 缩放')
}

function showNotice(text: string): void {
  notice.value = text
  if (noticeTimer) window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => {
    notice.value = ''
  }, 3000)
}

function friendlyError(error: unknown): string {
  return error instanceof ApiClientError ? error.message : '操作失败，请稍后重试'
}

const filteredDocs = computed(() => userDocs.value.filter((doc) => {
  if (activeCategory.value && doc.category_id !== activeCategory.value) return false
  if (activeType.value && doc.file_type !== activeType.value) return false
  if (activeStatus.value === 'built' && doc.status !== '已构建') return false
  if (activeStatus.value === 'unbuilt' && doc.status !== '未构建') return false
  if (activeStatus.value === 'invalid' && doc.status !== '无有效知识') return false
  return true
}))

/** 上传文档后按真实分类归组展示。 */
const userGroups = computed(() => {
  const map = new Map<string, GuideDoc[]>()
  for (const doc of filteredDocs.value) {
    const name = doc.category_name || '未分类'
    if (!map.has(name)) map.set(name, [])
    map.get(name)!.push(doc)
  }
  return [...map.entries()].map(([name, items]) => ({ name, items }))
})

/** 统计条按钮：点击按文件类型 / 构建状态筛选，再次点击取消。 */
function applyStatFilter(type = '', status = ''): void {
  if (!type && !status) {
    activeType.value = ''
    activeStatus.value = ''
    activeCategory.value = 0
    return
  }
  const same = (type && activeType.value === type) || (status && activeStatus.value === status)
  activeType.value = same ? '' : type
  activeStatus.value = same ? '' : status
}

function setGraphDestinationFromNodes(): void {
  if (graphDestination.value.trim()) return
  const city = graph.value?.nodes.find((node) => node.type === '城市' || node.type === '目的地')
  if (city) graphDestination.value = city.name
}

/** 与 Agent 规划使用的是同一个 GraphRAG 检索接口。 */
async function loadTravelContext(): Promise<void> {
  if (!graphDestination.value.trim()) {
    showNotice('请先填写要检索的目的地')
    return
  }
  contextLoading.value = true
  try {
    travelContext.value = await getTravelGraphContext(graphDestination.value.trim())
    showNotice(`GraphRAG 命中 ${travelContext.value.entity_count} 个实体 / ${travelContext.value.relation_count} 条关系`)
  } catch (error) {
    showNotice(friendlyError(error))
  } finally {
    contextLoading.value = false
  }
}

const nodeMap = computed(() => {
  const map = new Map<string, GraphNode>()
  for (const node of graphNodes.value) map.set(node.id, node)
  return map
})

function point(node: GraphNode | undefined): { x: number; y: number } {
  if (!node) return { x: 0, y: 0 }
  return { x: 50 + node.x * 9, y: 30 + node.y * 5.7 }
}

function edgeLine(edge: GraphEdge): { x1: number; y1: number; x2: number; y2: number; mx: number; my: number } {
  const from = point(nodeMap.value.get(edge.source))
  const to = point(nodeMap.value.get(edge.target))
  return { x1: from.x, y1: from.y, x2: to.x, y2: to.y, mx: (from.x + to.x) / 2, my: (from.y + to.y) / 2 }
}

function colorOf(type: string): string {
  return TYPE_COLORS[type] || '#8d8378'
}

function fileIcon(type: string): string {
  return { PDF: '▤', WORD: '▦', EXCEL: '▥', TXT: '▧' }[type] || '▧'
}

async function loadAll(): Promise<void> {
  loading.value = true
  try {
    const [categoryData, docData, statData] = await Promise.all([
      listGuideCategories(), listGuideDocs(), getGuideStats(),
    ])
    categories.value = categoryData
    docs.value = docData.items
    stats.value = statData
    if (!userDocs.value.some((doc) => doc.id === selectedId.value)) {
      selectedId.value = userDocs.value[0]?.id || 0
    }
    await selectDoc(selectedId.value, false)
  } catch (error) {
    showNotice(friendlyError(error))
  } finally {
    loading.value = false
  }
}

async function selectDoc(id: number, loadGraphToo = true): Promise<void> {
  if (!id) {
    selectedDoc.value = null
    graph.value = null
    return
  }
  selectedId.value = id
  const found = docs.value.find((doc) => doc.id === id)
  selectedDoc.value = found || null
  contentPreview.value = found?.content || ''
  extractedKeywords.value = []
  structuredGuide.value = null
  guideChunks.value = []
  nodeDetail.value = null
  travelContext.value = null
  graphDestination.value = ''
  if (loadGraphToo && viewMode.value === 'graph') await loadGraph()
}

async function searchDocs(): Promise<void> {
  try {
    const result = await listGuideDocs(activeCategory.value, keyword.value.trim())
    docs.value = result.items
    const mine = userDocs.value
    if (mine.length) await selectDoc(mine[0].id)
    else {
      selectedId.value = 0
      await selectDoc(0)
      showNotice('没有匹配的用户攻略文档')
    }
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

async function loadGraph(): Promise<void> {
  if (!selectedId.value) return
  graphLoading.value = true
  try {
    graph.value = await getGuideGraph(selectedId.value)
    nodeDetail.value = null
    syncGraphNodes()
    setGraphDestinationFromNodes()
    showNotice(`图谱已加载：${graph.value.nodes.length} 个实体 / ${graph.value.edges.length} 条关系（${graph.value.backend}）`)
    await loadAllStats()
    if (graphDestination.value.trim()) await loadTravelContext()
  } catch (error) {
    showNotice(friendlyError(error))
  } finally {
    graphLoading.value = false
  }
}

async function rebuildGraph(): Promise<void> {
  if (!selectedId.value) return
  graphLoading.value = true
  try {
    graph.value = await buildGuideGraph(selectedId.value)
    viewMode.value = 'graph'
    nodeDetail.value = null
    syncGraphNodes()
    setGraphDestinationFromNodes()
    showNotice(`实体与关系解析完成：${graph.value.nodes.length} 个节点 / ${graph.value.edges.length} 条关系`)
    await loadAllStats()
    docs.value = (await listGuideDocs()).items
    if (graphDestination.value.trim()) await loadTravelContext()
  } catch (error) {
    showNotice(friendlyError(error))
  } finally {
    graphLoading.value = false
  }
}

async function loadAllStats(): Promise<void> {
  try {
    stats.value = await getGuideStats()
  } catch {
    // 统计刷新失败不阻断图谱展示
  }
}

async function showGraph(): Promise<void> {
  viewMode.value = 'graph'
  if (!graph.value || graph.value.doc_id !== selectedId.value) await loadGraph()
}

async function pickNode(nodeId: string): Promise<void> {
  try {
    nodeDetail.value = await getGraphNode(selectedId.value, nodeId)
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

async function extractContent(): Promise<void> {
  if (!selectedId.value) return
  try {
    const result = await extractGuideDoc(selectedId.value)
    const data = (result.data || {}) as {
      keywords?: string[]; content?: string; structured?: StructuredGuide
    }
    extractedKeywords.value = data.keywords || []
    contentPreview.value = data.content || selectedDoc.value?.content || ''
    structuredGuide.value = data.structured || null
    viewMode.value = 'content'
    showNotice(result.message || '内容已提取')
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

/** 语义切分：把攻略按行程标题 / 主题切成可检索的块。 */
async function segmentGuide(): Promise<void> {
  if (!selectedId.value || segmentLoading.value) return
  segmentLoading.value = true
  try {
    guideChunks.value = await segmentGuideDoc(selectedId.value)
    viewMode.value = 'content'
    showNotice(`已完成语义切分：${guideChunks.value.length} 个语义块`)
  } catch (error) {
    showNotice(friendlyError(error))
  } finally {
    segmentLoading.value = false
  }
}

function downloadDoc(): void {
  if (!selectedDoc.value) return
  const doc = selectedDoc.value
  const text = `# ${doc.title}\n\n文件名：${doc.file_name}\n作者：${doc.author}\n时间：${doc.created_at}\n\n${doc.content}`
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `${doc.title}.md`
  link.click()
  URL.revokeObjectURL(url)
}

async function removeDoc(): Promise<void> {
  if (!selectedDoc.value || !window.confirm(`确认删除《${selectedDoc.value.title}》及其图谱？`)) return
  try {
    await deleteGuideDoc(selectedDoc.value.id)
    showNotice('文档与图谱已删除')
    graph.value = null
    selectedId.value = 0
    await loadAll()
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

function openUpload(): void {
  fileInput.value?.click()
}

async function onFileChange(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const ext = file.name.split('.').pop()?.toLowerCase() || 'txt'
  const fileType = ext === 'pdf' ? 'PDF' : ['doc', 'docx'].includes(ext) ? 'WORD'
    : ['xls', 'xlsx', 'csv'].includes(ext) ? 'EXCEL' : 'TXT'
  uploading.value = true
  try {
    const dataUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result || ''))
      reader.onerror = () => reject(new Error('文件读取失败'))
      reader.readAsDataURL(file)
    })
    const created = await uploadGuideDoc({
      title: file.name.replace(/\.[^.]+$/, ''),
      file_name: file.name,
      file_type: fileType,
      content_base64: dataUrl.split(',')[1] || '',
      category_id: activeCategory.value || 1,
    })
    showNotice(`《${created.title}》已上传，正在解析实体与关系…`)
    await loadAll()
    await selectDoc(created.id, false)
    // 上传后立即构图，保证首页 Agent 的 GraphRAG 能检索到这篇文档
    graph.value = await buildGuideGraph(created.id)
    viewMode.value = 'content'
    nodeDetail.value = null
    syncGraphNodes()
    travelContext.value = null
    graphDestination.value = ''
    setGraphDestinationFromNodes()
    await loadAllStats()
    docs.value = (await listGuideDocs()).items
    showNotice(`《${created.title}》已上传并构图，可点击「语义切分 / 提取内容 / 知识图谱」继续处理`)
    if (graphDestination.value.trim()) await loadTravelContext()
  } catch (error) {
    showNotice(error instanceof Error ? error.message : friendlyError(error))
  } finally {
    uploading.value = false
    input.value = ''
  }
}

onMounted(() => {
  void loadAll()
})
</script>

<template>
  <section class="guide-page panel" :class="{ fullscreen }">
    <div class="page-head">
      <div>
        <div class="section-title">GUIDE LIBRARY</div>
        <h2><span class="head-mark" />攻略库</h2>
        <p class="subtitle">攻略分类、内容预览与旅游图谱构建 · 城市 / 酒店 / 景点 / 交通实体关系</p>
      </div>
      <div class="head-right">
        <span v-if="notice" class="notice">{{ notice }}</span>
        <input ref="fileInput" type="file" accept=".txt,.md,.pdf,.doc,.docx,.xls,.xlsx,.csv" hidden @change="onFileChange" />
        <button type="button" class="primary-btn" :disabled="uploading" @click="openUpload">{{ uploading ? '上传中…' : '＋ 上传攻略' }}</button>
        <button type="button" class="plain-btn" @click="emit('back')">返回对话</button>
      </div>
    </div>

    <div class="stats-bar">
      <button
        type="button"
        class="stat-chip"
        :class="{ active: !activeCategory && !activeType && !activeStatus }"
        @click="applyStatFilter()"
      >我的攻略 {{ userStats.total }}</button>
      <span class="stat-chip static">已上传 {{ userStats.total }} 篇</span>
      <button
        v-for="type in FILE_TYPES"
        :key="type"
        type="button"
        class="stat-chip"
        :class="{ active: activeType === type }"
        @click="applyStatFilter(type)"
      >{{ type }} {{ userStats.by_type[type] || 0 }}</button>
      <span class="stat-divider" />
      <button
        type="button"
        class="stat-chip built"
        :class="{ active: activeStatus === 'built' }"
        @click="applyStatFilter('', 'built')"
      >已构建 {{ userStats.built }}</button>
      <button
        type="button"
        class="stat-chip"
        :class="{ active: activeStatus === 'unbuilt' }"
        @click="applyStatFilter('', 'unbuilt')"
      >未构建 {{ userStats.unbuilt }}</button>
      <button
        type="button"
        class="stat-chip"
        :class="{ active: activeStatus === 'invalid' }"
        @click="applyStatFilter('', 'invalid')"
      >无有效知识 {{ userStats.invalid }}</button>
      <span class="filter-hint">点击统计项筛选 · 当前 {{ filteredDocs.length }} 条</span>
    </div>

    <div class="guide-body">
      <aside class="side-panel">
        <div class="side-search">
          <input v-model="keyword" placeholder="搜索标题、摘要、文件名" @keydown.enter="searchDocs" />
          <button type="button" @click="searchDocs">搜索</button>
        </div>
        <div class="tree">
          <div class="tree-root">我的攻略 · {{ userGroups.length }} 个分类</div>

          <template v-if="userDocs.length">
            <div v-for="group in userGroups" :key="group.name" class="tree-group">
              <div class="tree-cat static">
                <span class="tree-caret">▾</span>
                {{ group.name }}
                <span class="tree-count">{{ group.items.length }}</span>
              </div>
              <button
                v-for="doc in group.items"
                :key="doc.id"
                type="button"
                class="tree-doc"
                :class="{ active: selectedId === doc.id }"
                :title="doc.title"
                @click="selectDoc(doc.id)"
              >
                <span class="doc-icon" :class="`ft-${doc.file_type.toLowerCase()}`">{{ fileIcon(doc.file_type) }}</span>
                <span class="doc-name">{{ doc.title }}</span>
                <span class="doc-state" :class="{ built: doc.status === '已构建' }" />
              </button>
            </div>
          </template>

          <template v-else>
            <div class="recommend-head">
              <strong>还没有上传攻略</strong>
              <p>上传真实文档后会自动归类，可继续进行语义切分、内容提取与知识图谱构建。</p>
            </div>
            <div class="tree-root recommend-title">推荐攻略主题</div>
            <button
              v-for="item in RECOMMENDED_GUIDES"
              :key="item.title"
              type="button"
              class="recommend-item"
              @click="openUpload"
            >
              <span class="doc-icon">▧</span>
              <span class="recommend-text">
                <span class="doc-name">{{ item.title }}</span>
                <em>{{ item.tag }}</em>
              </span>
              <span class="recommend-plus">＋</span>
            </button>
          </template>
        </div>
      </aside>

      <main class="main-panel">
        <template v-if="selectedDoc">
          <div class="doc-head">
            <div class="doc-title-row">
              <h3>{{ selectedDoc.title }}</h3>
              <span class="tag xlsx">{{ selectedDoc.file_type }}</span>
              <span class="tag" :class="{ done: selectedDoc.status === '已构建' }">{{ selectedDoc.status === '已构建' ? '已构建图谱' : selectedDoc.status }}</span>
            </div>
            <p class="doc-meta">
              文件名 {{ selectedDoc.file_name }} · 大小 {{ selectedDoc.size_kb }} KB · 作者 {{ selectedDoc.author }}
              · 时间 {{ selectedDoc.created_at }} · 字数 {{ selectedDoc.content.length }}
              <template v-if="selectedDoc.entity_count"> · 实体 {{ selectedDoc.entity_count }} / 关系 {{ selectedDoc.relation_count }}</template>
            </p>
            <div class="doc-actions">
              <button type="button" class="plain-btn" :disabled="graphLoading" @click="rebuildGraph">重建图谱</button>
              <button type="button" class="plain-btn" @click="downloadDoc">下载</button>
              <button type="button" class="plain-btn" @click="fullscreen = !fullscreen">{{ fullscreen ? '退出全屏' : '全屏' }}</button>
              <button type="button" class="plain-btn danger-btn" @click="removeDoc">删除</button>
              <span class="action-spacer" />
              <button type="button" class="plain-btn" :disabled="segmentLoading" @click="segmentGuide">
                {{ segmentLoading ? '切分中…' : '语义切分' }}
              </button>
              <button type="button" class="plain-btn" @click="extractContent">提取内容</button>
              <button type="button" class="graph-btn" :disabled="graphLoading" @click="showGraph">知识图谱</button>
            </div>
          </div>

          <div class="view-tabs">
            <button type="button" :class="{ active: viewMode === 'content' }" @click="viewMode = 'content'">内容预览</button>
            <button type="button" :class="{ active: viewMode === 'graph' }" @click="showGraph">知识图谱</button>
            <span v-if="graph" class="backend-note">图存储：{{ graph.backend }} · {{ graph.nodes.length }} 节点 / {{ graph.edges.length }} 关系</span>
          </div>

          <div v-if="viewMode === 'content'" class="content-view">
            <div v-if="extractedKeywords.length" class="keyword-block">
              <strong>解析关键词（{{ extractedKeywords.length }}）</strong>
              <div class="keyword-row"><span v-for="word in extractedKeywords" :key="word" class="keyword-chip">{{ word }}</span></div>
            </div>
            <div v-if="structuredGuide" class="structured-card">
              <div class="structured-head">
                <strong>结构化旅游攻略</strong>
                <span>{{ structuredGuide.summary }}</span>
              </div>
              <div class="structured-facts">
                <span>目的地 {{ structuredGuide.destination || '未识别' }}</span>
                <span>{{ structuredGuide.days || '—' }} 天</span>
                <span>{{ structuredGuide.travelers || '—' }} 人</span>
                <span>预算 {{ structuredGuide.budget || '—' }}</span>
                <span>偏好 {{ structuredGuide.preferences.join('、') || '—' }}</span>
              </div>
              <div v-if="structuredGuide.daily_plans.length" class="structured-days">
                <div v-for="day in structuredGuide.daily_plans" :key="day.day" class="structured-day">
                  <strong>{{ day.title }}</strong>
                  <span>{{ day.items.slice(0, 2).join('；') || '详见原文' }}</span>
                </div>
              </div>
              <div class="structured-tags">
                <span v-for="name in structuredGuide.attractions.slice(0, 8)" :key="`sa-${name}`">景点 · {{ name }}</span>
                <span v-for="name in structuredGuide.subway_lines.slice(0, 4)" :key="`sl-${name}`">地铁 · {{ name }}</span>
                <span v-for="name in structuredGuide.hotels.slice(0, 4)" :key="`sh-${name}`">住宿 · {{ name }}</span>
                <span v-for="name in structuredGuide.food.slice(0, 4)" :key="`sf-${name}`">美食 · {{ name }}</span>
              </div>
              <p v-if="structuredGuide.tips.length" class="structured-tips">贴士：{{ structuredGuide.tips.slice(0, 2).join('；') }}</p>
            </div>

            <div v-if="guideChunks.length" class="chunks-block">
              <strong>语义切分结果（{{ guideChunks.length }} 块 · 按行程标题与主题聚合）</strong>
              <div v-for="chunk in guideChunks" :key="chunk.index" class="chunk-card">
                <div class="chunk-head">
                  <span class="chunk-topic">{{ chunk.topic }}</span>
                  <strong>{{ chunk.title }}</strong>
                  <span>{{ chunk.char_count }} 字</span>
                </div>
                <p>{{ chunk.content }}</p>
                <div v-if="chunk.entities.length" class="chunk-entities">
                  <span v-for="entity in chunk.entities" :key="entity">{{ entity }}</span>
                </div>
              </div>
            </div>

            <pre class="doc-content">{{ contentPreview || '（暂无可提取的文本内容）' }}</pre>
          </div>

          <div v-else class="graph-view">
            <div v-if="graphLoading" class="graph-empty">正在解析实体与关系…</div>
            <template v-else-if="graph && graph.nodes.length">
              <div class="rag-panel">
                <div class="rag-bar">
                  <strong>当前文档图谱</strong>
                  <span class="rag-hint">拖动节点调整布局 · 点击节点看简信息</span>
                  <input v-model="graphDestination" placeholder="跨文档检索目的地" @keydown.enter="loadTravelContext" />
                  <button type="button" :disabled="contextLoading" @click="loadTravelContext">
                    {{ contextLoading ? '检索中…' : 'GraphRAG 检索' }}
                  </button>
                  <div class="zoom-controls">
                    <button type="button" class="zoom-btn" :disabled="zoom >= MAX_ZOOM" @click="zoomBy(0.2)">＋</button>
                    <span class="zoom-value">{{ Math.round(zoom * 100) }}%</span>
                    <button type="button" class="zoom-btn" :disabled="zoom <= MIN_ZOOM" @click="zoomBy(-0.2)">－</button>
                  </div>
                  <button type="button" class="reset-btn" @click="resetLayout">重置</button>
                </div>
                <div v-if="travelContext" class="rag-result">
                  <div class="rag-count">
                    {{ travelContext.destination }} · {{ travelContext.entity_count }} 实体 / {{ travelContext.relation_count }} 关系
                  </div>
                  <div v-if="travelContext.sources?.length" class="rag-sources">
                    参考攻略：{{ travelContext.sources.join('、') }}
                  </div>
                  <p>{{ travelContext.text || '当前图谱未命中该目的地，上传相关攻略后即可检索到关系。' }}</p>
                  <div v-if="travelContext.subway_lines.length" class="rag-subway">
                    <span v-for="line in travelContext.subway_lines.slice(0, 6)" :key="line">{{ line }}</span>
                  </div>
                </div>
              </div>
              <svg
                ref="svgRef"
                class="graph-svg"
                :viewBox="viewBox"
                preserveAspectRatio="xMidYMid meet"
                @wheel.prevent="onWheel"
                @mousemove="onSvgMove"
                @mouseup="onSvgUp"
                @mouseleave="onSvgUp"
              >
                <g v-for="edge in graph.edges" :key="edge.id">
                  <line
                    class="graph-edge"
                    :x1="edgeLine(edge).x1" :y1="edgeLine(edge).y1"
                    :x2="edgeLine(edge).x2" :y2="edgeLine(edge).y2"
                    stroke-width="1.4"
                  />
                  <text :x="edgeLine(edge).mx" :y="edgeLine(edge).my - 3" class="edge-label">{{ edge.relation }}</text>
                </g>
                <g
                  v-for="node in graphNodes"
                  :key="node.id"
                  class="graph-node"
                  :class="{ dragging: draggingId === node.id, selected: nodeDetail?.id === node.id }"
                  @mousedown="onNodeDown($event, node)"
                >
                  <circle
                    :cx="point(node).x" :cy="point(node).y" :r="Math.max(11, node.size / 2)"
                    :fill="colorOf(node.type)" fill-opacity="0.88" stroke="#fff" stroke-width="2"
                  />
                  <text :x="point(node).x" :y="point(node).y + 4" class="node-initial">{{ node.name.slice(0, 1) }}</text>
                  <text :x="point(node).x" :y="point(node).y + Math.max(11, node.size / 2) + 14" class="node-label">{{ node.name }}</text>
                </g>
              </svg>
              <div class="legend">
                <strong>图例</strong>
                <div v-for="type in TYPE_KEYS" :key="type" class="legend-row">
                  <i :style="{ background: colorOf(type) }" />{{ type }}
                </div>
              </div>
              <div v-if="nodeDetail" class="node-card">
                <div class="node-card-head">
                  <strong>{{ nodeDetail.name }}</strong>
                  <button type="button" @click="nodeDetail = null">×</button>
                </div>
                <span class="node-type" :style="{ background: colorOf(nodeDetail.type) }">{{ nodeDetail.type }}</span>
                <p>{{ nodeDetail.brief }}</p>
                <div v-if="nodeDetail.neighbors.length" class="neighbors">
                  <strong>关联节点</strong>
                  <div v-for="(item, index) in nodeDetail.neighbors.slice(0, 6)" :key="index" class="neighbor-row">
                    <span class="relation">{{ item.relation }}</span>{{ item.name }}
                  </div>
                </div>
              </div>
              <div class="cypher-note">Cypher 示例：{{ graph.cypher }}</div>
            </template>
            <div v-else class="graph-empty">暂无图谱，点击「重建图谱」解析文档实体与关系</div>
          </div>
        </template>
        <div v-else class="doc-empty">从左侧选择一个攻略文档，查看内容与知识图谱</div>
      </main>
    </div>
  </section>
</template>

<style scoped>
.guide-page { display: flex; flex-direction: column; height: calc(100dvh - 34px); min-height: 0; margin: 16px 20px 18px; overflow: hidden; background: #fff; }
.guide-page.fullscreen { position: fixed; inset: 0; z-index: 90; margin: 0; height: 100dvh; border-radius: 0; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 14px 20px 12px; border-bottom: 1px solid var(--line); }
.section-title { color: var(--brand-deep); font-size: 10px; font-weight: 800; letter-spacing: 0.14em; }
.page-head h2 { display: flex; align-items: center; gap: 8px; margin: 3px 0 2px; font-size: 18px; font-weight: 700; }
.head-mark { width: 3px; height: 17px; border-radius: 2px; background: var(--brand); }
.subtitle { margin: 0; color: var(--muted); font-size: 12px; }
.head-right { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: flex-end; }
.notice { padding: 5px 10px; border: 1px solid var(--brand-border); border-radius: 8px; background: var(--brand-soft); color: var(--ink); font-size: 11px; }
.plain-btn, .primary-btn, .graph-btn { padding: 7px 14px; min-height: 34px; border: 1px solid var(--line-strong); border-radius: 8px; background: #fff; color: var(--ink-soft); font-size: 12px; font-weight: 600; white-space: nowrap; }
.plain-btn:hover { border-color: var(--brand); color: var(--brand-deep); }
.primary-btn, .graph-btn { border-color: var(--brand); background: linear-gradient(135deg, #ff9457, #f2662e); color: #fff; }
.danger-btn { color: #c2544a; border-color: #f0cbc4; }
.stats-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 10px 20px; border-bottom: 1px solid var(--line); background: var(--surface-soft); }
.stat-chip { padding: 4px 10px; border: 1px solid var(--line); border-radius: 6px; background: #fff; color: var(--ink-soft); font-size: 11px; }
button.stat-chip { cursor: pointer; }
.stat-chip.active { border-color: var(--brand); color: var(--brand-deep); font-weight: 700; }
.stat-chip.static { cursor: default; }
.stat-chip.built { color: var(--green); border-color: var(--green-border); background: var(--green-soft); }
.stat-divider { width: 1px; height: 18px; background: var(--line-strong); margin: 0 4px; }
.guide-body { flex: 1; min-height: 0; display: grid; grid-template-columns: 250px minmax(0, 1fr); }
.side-panel { display: flex; flex-direction: column; min-height: 0; border-right: 1px solid var(--line); background: var(--surface-soft); }
.side-search { display: flex; gap: 6px; padding: 12px; }
.side-search input { flex: 1; min-width: 0; height: 32px; padding: 0 8px; border: 1px solid var(--line-strong); border-radius: 6px; background: #fff; color: var(--ink); font-size: 11px; }
.side-search button { border: 1px solid var(--brand); border-radius: 6px; background: var(--brand); color: #fff; font-size: 11px; padding: 0 10px; }
.tree { flex: 1; min-height: 0; overflow: auto; padding: 4px 8px 14px; }
.tree-root { padding: 6px 8px; color: var(--muted); font-size: 11px; font-weight: 700; }
.tree-group { margin-bottom: 6px; }
.tree-cat { display: flex; align-items: center; gap: 6px; width: 100%; padding: 7px 8px; border: 0; border-radius: 6px; background: none; color: var(--ink); font-size: 12px; font-weight: 700; text-align: left; }
.tree-cat:hover, .tree-cat.active { background: var(--brand-soft); color: var(--brand-deep); }
.tree-caret { color: var(--muted); }
.tree-count { margin-left: auto; padding: 1px 7px; border-radius: 999px; background: #fff; border: 1px solid var(--line); color: var(--muted); font-size: 10px; }
.tree-doc { display: flex; align-items: center; gap: 6px; width: 100%; padding: 6px 8px 6px 18px; border: 0; border-radius: 6px; background: none; color: var(--ink-soft); font-size: 11px; text-align: left; }
.tree-doc:hover { background: #fff; }
.tree-doc.active { background: #fff; color: var(--brand-deep); box-shadow: var(--shadow-sm); }
.doc-icon { color: var(--blue); font-size: 12px; }
.doc-icon.ft-pdf { color: #c2544a; }
.doc-icon.ft-excel { color: var(--green); }
.doc-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.doc-state { width: 6px; height: 6px; border-radius: 50%; background: var(--line-strong); }
.doc-state.built { background: var(--green); }
.main-panel { display: flex; flex-direction: column; min-width: 0; min-height: 0; }
.doc-head { padding: 16px 20px 12px; border-bottom: 1px solid var(--line); }
.doc-title-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.doc-title-row h3 { margin: 0; font-size: 17px; }
.tag { padding: 2px 8px; border-radius: 5px; border: 1px solid var(--line); background: var(--surface-soft); color: var(--ink-soft); font-size: 10px; }
.tag.xlsx { border-color: var(--green-border); background: var(--green-soft); color: var(--green); }
.tag.done { border-color: var(--brand-border); background: var(--brand-soft); color: var(--brand-deep); }
.doc-meta { margin: 8px 0 12px; color: var(--muted); font-size: 11px; line-height: 1.7; }
.doc-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.action-spacer { flex: 1; }
.view-tabs { display: flex; align-items: center; gap: 16px; padding: 0 20px; border-bottom: 1px solid var(--line); }
.view-tabs button { padding: 10px 0; border: 0; border-bottom: 2px solid transparent; background: none; color: var(--ink-soft); font-size: 12px; font-weight: 600; }
.view-tabs button.active { border-bottom-color: var(--brand); color: var(--brand-deep); }
.backend-note { margin-left: auto; color: var(--muted); font-size: 11px; }
.content-view { flex: 1; min-height: 0; overflow: auto; padding: 16px 20px; }
.keyword-block { margin-bottom: 14px; padding: 12px 14px; border: 1px solid var(--brand-border); border-radius: 10px; background: var(--surface-warm); font-size: 12px; }
.keyword-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.keyword-chip { padding: 2px 8px; border-radius: 999px; background: #fff; border: 1px solid var(--line); color: var(--ink-soft); font-size: 11px; }
.doc-content { margin: 0; white-space: pre-wrap; word-break: break-word; color: var(--ink-soft); font-size: 13px; line-height: 1.9; font-family: inherit; }
.graph-view { position: relative; flex: 1; min-height: 0; overflow: auto; background: radial-gradient(circle at 50% 40%, #fffdf9, #fbf8f3); }
.graph-svg { display: block; width: 100%; height: 100%; min-height: 460px; }
.edge-label { fill: #9d9184; font-size: 9px; text-anchor: middle; }
.graph-node { cursor: pointer; }
.graph-node:hover circle { fill-opacity: 1; stroke: var(--brand); }
.node-initial { fill: #fff; font-size: 11px; font-weight: 700; text-anchor: middle; }
.node-label { fill: #4a433c; font-size: 10px; text-anchor: middle; }
.legend { position: absolute; top: 14px; right: 16px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 10px; background: rgba(255,255,255,0.94); font-size: 11px; }
.legend strong { display: block; margin-bottom: 6px; }
.legend-row { display: flex; align-items: center; gap: 6px; margin-top: 4px; color: var(--ink-soft); }
.legend-row i { width: 9px; height: 9px; border-radius: 50%; }
.node-card { position: absolute; left: 16px; bottom: 16px; width: 250px; padding: 12px 14px; border: 1px solid var(--brand-border); border-radius: 12px; background: rgba(255,255,255,0.97); box-shadow: var(--shadow-lg); font-size: 11px; }
.node-card-head { display: flex; align-items: center; justify-content: space-between; font-size: 13px; }
.node-card-head button { border: 0; background: none; color: var(--muted); font-size: 16px; }
.node-type { display: inline-block; margin: 8px 0; padding: 2px 8px; border-radius: 999px; color: #fff; }
.node-card p { margin: 6px 0; color: var(--ink-soft); line-height: 1.7; }
.neighbors { border-top: 1px dashed var(--line); padding-top: 8px; margin-top: 8px; }
.neighbor-row { margin-top: 5px; color: var(--ink-soft); }
.relation { display: inline-block; margin-right: 6px; padding: 1px 6px; border-radius: 4px; background: var(--surface-soft); color: var(--muted); }
.cypher-note { position: absolute; right: 16px; bottom: 14px; max-width: 46%; padding: 6px 10px; border-radius: 8px; background: rgba(255,255,255,0.9); color: var(--muted); font-size: 10px; word-break: break-all; }
.graph-empty, .doc-empty { display: flex; align-items: center; justify-content: center; height: 100%; color: var(--muted); font-size: 13px; }
@media (max-width: 900px) { .guide-body { grid-template-columns: 190px minmax(0, 1fr); } .legend { display: none; } }

.filter-hint { margin-left: auto; color: var(--muted); font-size: 10px; }
button.stat-chip:hover { border-color: var(--brand); color: var(--brand-deep); }
button.stat-chip.built { color: var(--green); border-color: var(--green-border); background: var(--green-soft); }
button.stat-chip.active { border-color: var(--brand); background: var(--brand-soft); color: var(--brand-deep); font-weight: 700; }

.rag-panel {
  position: absolute;
  top: 12px;
  left: 12px;
  z-index: 3;
  width: min(370px, 48%);
  padding: 10px 12px;
  border: 1px solid var(--brand-border);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.96);
  box-shadow: var(--shadow-sm);
}
.rag-bar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.rag-bar strong { color: var(--brand-deep); font-size: 11px; white-space: nowrap; }
.rag-bar input { flex: 1; min-width: 90px; height: 28px; padding: 0 8px; border: 1px solid var(--line-strong); border-radius: 6px; font-size: 11px; color: var(--ink); background: #fff; }
.rag-bar button { height: 28px; padding: 0 10px; border: 1px solid var(--brand); border-radius: 6px; background: var(--brand); color: #fff; font-size: 11px; font-weight: 700; }
.rag-result { margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--line); max-height: 170px; overflow: auto; }
.rag-count { color: var(--purple); font-size: 11px; font-weight: 700; }
.rag-result p { margin: 5px 0; color: var(--ink-soft); font-size: 10px; line-height: 1.6; }
.rag-subway { display: flex; flex-wrap: wrap; gap: 4px; }
.rag-subway span { padding: 2px 6px; border-radius: 999px; background: var(--purple-soft); color: var(--purple); font-size: 10px; }

/* 结构化攻略与语义切分 */
.structured-card { margin: 0 0 14px; padding: 14px 16px; border: 1px solid var(--brand-border); border-radius: 12px; background: linear-gradient(180deg, #fff9f3, #fff); }
.structured-head { display: flex; flex-direction: column; gap: 4px; }
.structured-head strong { color: var(--brand-deep); font-size: 14px; }
.structured-head span { color: var(--ink-soft); font-size: 12px; line-height: 1.7; }
.structured-facts { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 10px; }
.structured-facts span { padding: 3px 9px; border-radius: 6px; border: 1px solid var(--line); background: #fff; color: var(--ink-soft); font-size: 11px; }
.structured-days { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 8px; margin-top: 12px; }
.structured-day { display: flex; flex-direction: column; gap: 3px; padding: 8px 10px; border-left: 3px solid var(--brand); border-radius: 6px; background: #fff; }
.structured-day strong { color: var(--ink); font-size: 12px; }
.structured-day span { color: var(--muted); font-size: 11px; line-height: 1.6; }
.structured-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.structured-tags span { padding: 2px 8px; border-radius: 999px; background: var(--surface-soft); border: 1px solid var(--line); color: var(--ink-soft); font-size: 11px; }
.structured-tips { margin: 10px 0 0; color: var(--amber-strong); font-size: 11px; line-height: 1.7; }
.chunks-block { margin: 0 0 14px; }
.chunks-block > strong { display: block; margin-bottom: 8px; font-size: 13px; }
.chunk-card { margin-bottom: 8px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 9px; background: #fff; }
.chunk-head { display: flex; align-items: center; gap: 8px; font-size: 12px; }
.chunk-head strong { color: var(--ink); }
.chunk-head > span:last-child { margin-left: auto; color: var(--muted); font-size: 11px; }
.chunk-topic { padding: 2px 8px; border-radius: 999px; background: var(--purple-soft); color: var(--purple); font-size: 11px; }
.chunk-card p { margin: 6px 0; color: var(--ink-soft); font-size: 11px; line-height: 1.7; }
.chunk-entities { display: flex; flex-wrap: wrap; gap: 5px; }
.chunk-entities span { padding: 1px 6px; border-radius: 5px; background: var(--surface-soft); color: var(--muted); font-size: 10px; }

/* 图谱拖拽与动效 */
.rag-hint { color: var(--muted); font-size: 10px; white-space: nowrap; }
.reset-btn { height: 28px; padding: 0 9px; border: 1px solid var(--line-strong); border-radius: 6px; background: #fff; color: var(--ink-soft); font-size: 11px; }
.graph-svg { user-select: none; }
.graph-edge { stroke: #d8cdbd; stroke-dasharray: 6 6; animation: dash-flow 1.2s linear infinite; }
@keyframes dash-flow { to { stroke-dashoffset: -24; } }
.graph-node { cursor: grab; transform-box: fill-box; transform-origin: center; animation: node-in 0.45s ease-out both; }
@keyframes node-in { from { opacity: 0; transform: scale(0.55); } to { opacity: 1; transform: scale(1); } }
.graph-node.dragging { cursor: grabbing; }
.graph-node.selected circle { stroke: var(--brand); stroke-width: 3; animation: node-pulse 1.3s ease-in-out infinite; }
@keyframes node-pulse { 0%, 100% { filter: none; } 50% { filter: drop-shadow(0 0 6px rgba(242, 118, 59, 0.75)); } }
.tree-cat.static { cursor: default; }
.recommend-head { margin: 12px 10px 16px; padding: 13px; border: 1px dashed var(--brand-border); border-radius: 10px; background: var(--brand-soft); }
.recommend-head strong { color: var(--brand-deep); font-size: 12px; }
.recommend-head p { margin: 6px 0 0; color: var(--muted); font-size: 11px; line-height: 1.7; }
.recommend-title { border-top: 1px solid var(--line); padding-top: 12px; }
.recommend-item { display: flex; align-items: center; gap: 9px; width: 100%; padding: 8px 10px; border: 0; border-radius: 8px; background: transparent; text-align: left; cursor: pointer; }
.recommend-item:hover { background: var(--brand-soft); }
.recommend-text { flex: 1; min-width: 0; }
.recommend-text .doc-name { display: block; color: var(--ink-soft); font-size: 12px; }
.recommend-text em { display: block; margin-top: 2px; color: var(--muted); font-size: 10px; font-style: normal; }
.recommend-plus { color: var(--brand); font-size: 15px; }
.rag-sources { margin: 6px 0; padding: 5px 9px; border-radius: 7px; background: var(--surface-soft); color: var(--ink-soft); font-size: 11px; }
.zoom-controls { display: inline-flex; align-items: center; gap: 3px; padding: 2px; border: 1px solid var(--line-strong); border-radius: 8px; background: #fff; }
.zoom-btn { width: 24px; height: 24px; padding: 0; border: 0; border-radius: 6px; background: transparent; color: var(--brand-deep); font-size: 15px; font-weight: 700; line-height: 1; cursor: pointer; }
.zoom-btn:hover:not(:disabled) { background: var(--brand-soft); }
.zoom-btn:disabled { opacity: 0.35; cursor: not-allowed; }
.zoom-value { min-width: 40px; text-align: center; color: var(--ink-soft); font-size: 11px; font-weight: 700; }
.graph-svg { cursor: zoom-in; }
</style>
