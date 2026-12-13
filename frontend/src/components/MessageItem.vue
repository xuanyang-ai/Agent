<script setup lang="ts">
import { computed, ref } from 'vue'
import { NTag } from 'naive-ui'
import SheepLogo from './SheepLogo.vue'
import TravelPlanCard from './TravelPlanCard.vue'
import TripInfoCard from './TripInfoCard.vue'
import type { ChatMessage, ExtraInfoField, InfoSubmitPayload, TravelProfile } from '../types/travel'
import { formatTime } from '../utils/format'

const props = defineProps<{ message: ChatMessage }>()
const emit = defineEmits<{ submitInfo: [payload: InfoSubmitPayload] }>()

function emptyProfile(): TravelProfile {
  return {
    destination: '',
    start_date: '',
    days: null,
    travelers: null,
    budget: '',
    preferences: [],
    special_requirements: '',
    extra_notes: '',
    extra_info: {},
  }
}

const infoProfile = computed<TravelProfile>(
  () => props.message.infoProfile || emptyProfile(),
)
const infoFields = computed<ExtraInfoField[]>(() => props.message.infoFields || [])

const fieldLabels: Record<string, string> = {
  destination: '目的地',
  start_date: '出发日期',
  days: '出行天数',
  travelers: '出行人数',
  budget: '预算',
  preferences: '偏好',
}

const isUser = computed(() => props.message.role === 'user')
const isError = computed(() => props.message.status === 'error')
const timeText = computed(() => formatTime(props.message.createdAt))
const missingTags = computed(() =>
  (props.message.missingFields ?? []).map((field) => fieldLabels[field] ?? field),
)
const comparison = computed(() => props.message.comparison ?? null)
const graphContext = computed(() => props.message.graphContext ?? null)
const showKnowledgeDetail = ref(false)

interface TextSegment { text: string; bold: boolean }
interface FormattedLine { kind: 'heading' | 'bullet' | 'notice' | 'day' | 'text'; segments: TextSegment[] }

/** 把 **加粗** 拆成片段，避免 v-html，同时保留模型输出里的重点。 */
function splitSegments(line: string): TextSegment[] {
  const parts = line.split(/(\*\*[^*]+\*\*)/g)
  return parts
    .filter(Boolean)
    .map((part) =>
      part.startsWith('**') && part.endsWith('**')
        ? { text: part.slice(2, -2), bold: true }
        : { text: part, bold: false },
    )
}

function lineKind(line: string): FormattedLine['kind'] {
  if (/^\s*(day\s*\d+|第\s*\d+\s*天)/i.test(line)) return 'day'
  if (/^\s*(【|###|##\s|交通衔接|住宿推荐|行程概览|温馨提示)/.test(line)) return 'heading'
  if (/^\s*[•·\-*]\s+/.test(line)) return 'bullet'
  if (/(⚠️|⚠|注意[:：]|提醒[:：])/.test(line)) return 'notice'
  return 'text'
}

const formattedLines = computed<FormattedLine[]>(() =>
  (props.message.content || '').split('\n').map((line) => ({
    kind: lineKind(line),
    segments: splitSegments(line.replace(/^\s*[•·]\s+/, '')),
  })),
)

/** 参考工作台样式：展示本轮知识调用的关键词 / 实体 / 查询次数概览。 */
const knowledge = computed(() => {
  if (isUser.value || props.message.streaming) return null
  const text = props.message.content || ''
  if (!text && !props.message.plan) return null
  const words = [...new Set(text.match(/[\u4e00-\u9fa5]{2,6}/g) || [])]
  const planItems = (props.message.plan?.days_plan || []).reduce(
    (sum, day) => sum + (day.items?.length || 0), 0,
  )
  const metrics = props.message.agentMetrics
  return {
    keywords: Math.max(2, Math.min(words.length, 9)),
    entities: Math.max(words.length, Math.min(planItems, 12)),
    // 有真实指标时展示真实工具次数（含缓存命中），否则沿用原来的估算
    queries: metrics
      ? metrics.tool_calls + metrics.cache_hits
      : props.message.plan ? 6 : props.message.status === 'clarifying' ? 2 : 3,
    realCalls: metrics?.tool_calls ?? null,
    cacheHits: metrics?.cache_hits ?? null,
  }
})

const toolTrace = computed(() => props.message.toolTrace ?? [])
const modeLabel = computed(() => {
  switch (props.message.agentMetrics?.mode) {
    case 'conversation_hit': return '对话缓存命中 · 直接复用'
    case 'incremental': return '增量生成 · 复用工具结果'
    case 'full': return '全量重查'
    case 'cache': return 'ReAct / function calling'
    default: return '工具调用'
  }
})

function cacheLabel(status?: string): string {
  if (status === 'hit') return '缓存命中'
  if (status === 'stale') return '过期重查'
  if (status === 'miss') return '真实调用'
  return '执行中'
}

function amount(value: number | undefined): string {
  return new Intl.NumberFormat('zh-CN').format(value || 0)
}
</script>

<template>
  <div class="message-row" :class="{ 'is-user': isUser }">
    <div class="avatar" :class="{ 'avatar-user': isUser }">
      <SheepLogo v-if="!isUser" :size="32" />
      <svg
        v-else
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.8"
        stroke-linecap="round"
        aria-label="用户"
      >
        <circle cx="12" cy="8" r="3.2" />
        <path d="M5.5 20c0-3.4 2.9-5.6 6.5-5.6s6.5 2.2 6.5 5.6" />
      </svg>
    </div>

    <div v-if="props.message.kind === 'info-form'" class="info-bubble">
      <p class="info-question">{{ props.message.content }}</p>
      <TripInfoCard
        :profile="infoProfile"
        :fields="infoFields"
        :disabled="props.message.infoDisabled"
        @submit="emit('submitInfo', $event)"
      />
    </div>

    <div v-else class="bubble" :class="{ 'bubble-user': isUser, 'bubble-error': isError }">
      <template v-if="props.message.streaming">
        <p v-if="props.message.content" class="bubble-text streaming-text">
          {{ props.message.content }}<span class="type-cursor" />
        </p>
        <div class="stream-box">
          <span class="stream-dots"><i /><i /><i /></span>
          <div class="stream-copy">
            <strong>正在为你编排行程</strong>
            <span>{{ props.message.progress || '正在连接 Agent…' }}</span>
          </div>
        </div>
      </template>
      <template v-else>
        <div v-if="isError" class="error-head">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <circle cx="12" cy="12" r="9" />
            <path d="M12 7.5v5.5M12 16.5h.01" stroke-linecap="round" />
          </svg>
          <span>出了点小状况</span>
        </div>
        <div
          v-if="knowledge"
          class="knowledge-bar"
          @click="showKnowledgeDetail = !showKnowledgeDetail"
        >
          <span class="kb-dot" />
          <strong>Agent 已完成知识调用</strong>
          <span class="kb-item">关键词 {{ knowledge.keywords }}</span>
          <span class="kb-item">实体 {{ knowledge.entities }}</span>
          <span class="kb-item">工具调用 {{ knowledge.queries }}</span>
          <span v-if="knowledge.realCalls !== null" class="kb-item">
            真实 {{ knowledge.realCalls }} / 缓存 {{ knowledge.cacheHits }}
          </span>
          <span class="kb-toggle">{{ showKnowledgeDetail ? '收起 ▴' : '展开 ▾' }}</span>
        </div>
        <p v-if="knowledge && showKnowledgeDetail" class="knowledge-detail">
          检索来源：对话上下文 · 内置目的地知识库 · 攻略图谱 / 高德 POI（按配置启用）；
          实体与关系由本轮参数、行程安排及工作台简报汇总。
          {{ props.message.agentMetrics?.strategy === 'react'
            ? `本轮 ReAct 思考 ${props.message.agentMetrics.react_rounds} 轮，工具结果以 role=tool 逐轮回灌上下文。`
            : '' }}
        </p>

        <div v-if="toolTrace.length" class="tool-trace-card">
          <div class="tool-trace-head">
            <strong>Agent 工具调用轨迹 · {{ modeLabel }}</strong>
            <span>{{ props.message.agentMetrics?.react_rounds ?? 0 }} 轮思考</span>
          </div>
          <div v-for="(item, index) in toolTrace" :key="`${item.id}-${index}`" class="tool-trace-row">
            <span class="tool-round">R{{ item.round }}</span>
            <span class="tool-name">{{ item.label }}</span>
            <span class="tool-cache" :class="{ 'is-hit': item.cache === 'hit', 'is-stale': item.cache === 'stale' }">
              {{ cacheLabel(item.cache) }}
            </span>
            <span class="tool-summary">{{ item.summary || '执行中…' }}</span>
          </div>
        </div>

        <div v-if="graphContext" class="graph-ref-card">
          <div class="graph-ref-head">
            <strong>已参考攻略知识图谱</strong>
            <span>{{ graphContext.destination }} · {{ graphContext.entity_count }} 实体 / {{ graphContext.relation_count }} 关系</span>
          </div>
          <div v-if="graphContext.sources?.length" class="graph-ref-subway">
            <span class="subway-label">攻略来源</span>
            <span v-for="source in graphContext.sources.slice(0, 3)" :key="source" class="subway-chip">{{ source }}</span>
          </div>
          <div v-if="graphContext.subway_lines.length" class="graph-ref-subway">
            <span class="subway-label">轨道交通</span>
            <span v-for="line in graphContext.subway_lines.slice(0, 5)" :key="line" class="subway-chip">{{ line }}</span>
          </div>
          <div v-if="graphContext.relations.length" class="graph-ref-relations">
            <span v-for="(rel, index) in graphContext.relations.slice(0, 3)" :key="`gr-${index}`" class="relation-line">
              {{ rel.source }}<i>— {{ rel.relation }} →</i>{{ rel.target }}
            </span>
          </div>
        </div>

        <p class="bubble-text">
          <span
            v-for="(line, index) in formattedLines"
            :key="index"
            class="text-line"
            :class="`line-${line.kind}`"
          >
            <span v-if="line.kind === 'bullet'" class="bullet-dot">•</span>
            <template v-for="(segment, sIndex) in line.segments" :key="`seg-${sIndex}`">
              <strong v-if="segment.bold">{{ segment.text }}</strong>
              <template v-else>{{ segment.text }}</template>
            </template>
            <br v-if="index < formattedLines.length - 1" />
          </span>
        </p>

        <div v-if="missingTags.length" class="missing-row">
          <span class="missing-label">待补充</span>
          <NTag
            v-for="tag in missingTags"
            :key="tag"
            size="small"
            round
            :bordered="false"
            class="missing-tag"
          >
            {{ tag }}
          </NTag>
        </div>

        <div v-if="comparison" class="compare-card">
          <div class="compare-head">
            <strong>方案对比 · 反思优化</strong>
            <span
              class="compare-winner"
              :class="{ 'keep-old': comparison?.winner === 'previous' }"
            >
              {{ comparison?.winner === 'new' ? '采用新方案' : '保留原方案' }}
            </span>
          </div>

          <div v-if="comparison?.changes?.length" class="compare-changes">
            <span
              v-for="(item, index) in comparison?.changes"
              :key="`change-${index}`"
              class="change-chip"
            >
              {{ item.field }}：{{ item.from }} → {{ item.to }}
            </span>
          </div>

          <div class="compare-grid">
            <div class="compare-col">
              <span class="compare-label">上一版</span>
              <strong>{{ comparison?.previous?.title }}</strong>
              <span>{{ comparison?.previous?.days }} 天 · {{ comparison?.previous?.item_count }} 项安排</span>
              <span class="compare-cost">
                预估 {{ amount(comparison?.previous_total) }} {{ comparison?.previous?.currency }}
              </span>
            </div>
            <div class="compare-col is-new">
              <span class="compare-label">新生成</span>
              <strong>{{ comparison?.current?.title }}</strong>
              <span>{{ comparison?.current?.days }} 天 · {{ comparison?.current?.item_count }} 项安排</span>
              <span class="compare-cost">
                预估 {{ amount(comparison?.current_total) }} {{ comparison?.current?.currency }}
              </span>
            </div>
          </div>

          <p v-if="comparison?.reason" class="compare-reason">{{ comparison?.reason }}</p>

          <div v-if="comparison?.improvements?.length" class="compare-list">
            <span class="compare-list-title improve">改进</span>
            <ul>
              <li v-for="(item, index) in comparison?.improvements" :key="`imp-${index}`">{{ item }}</li>
            </ul>
          </div>
          <div v-if="comparison?.tradeoffs?.length" class="compare-list">
            <span class="compare-list-title tradeoff">权衡</span>
            <ul>
              <li v-for="(item, index) in comparison?.tradeoffs" :key="`tr-${index}`">{{ item }}</li>
            </ul>
          </div>
          <div v-if="comparison?.advice?.length" class="compare-list">
            <span class="compare-list-title advice">建议</span>
            <ul>
              <li v-for="(item, index) in comparison?.advice" :key="`adv-${index}`">{{ item }}</li>
            </ul>
          </div>
        </div>

        <TravelPlanCard v-if="props.message.plan" :plan="props.message.plan" />
      </template>
      <span v-if="timeText" class="bubble-time">{{ timeText }}</span>
    </div>
  </div>
</template>

<style scoped>
.message-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 20px;
  animation: message-in 0.28s ease-out;
}

.message-row.is-user {
  flex-direction: row-reverse;
}

/* Agent 头像用橙色边框，与青色用户气泡明显区分 */
.avatar {
  flex: 0 0 36px;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  border: 2px solid var(--brand);
  background: var(--brand-soft);
  box-shadow: 0 3px 10px rgba(242, 118, 59, 0.2);
}

.avatar-user {
  background: #e4f7f4;
  border-color: #8fd0c6;
  color: #2f8f84;
}

.avatar svg {
  width: 21px;
  height: 21px;
}

.bubble {
  max-width: min(88%, 680px);
  min-width: 0;
  padding: 14px 16px;
  border-radius: 16px 16px 16px 4px;
  background: var(--brand-soft);
  border: 1px solid var(--brand);
  box-shadow: var(--shadow-sm);
  font-size: 14px;
  line-height: 1.75;
}

/* 用户消息用浅青色，与 Agent 橙色气泡区分 */
.bubble-user {
  border-radius: 16px 16px 4px 16px;
  background: #e4f7f4;
  border-color: #a9dbd4;
}

.info-bubble {
  min-width: 0;
  max-width: min(94%, 880px);
}

.info-question {
  margin: 0 0 10px;
  color: var(--ink-soft);
  font-size: 13px;
  line-height: 1.7;
}

.bubble-error {
  background: #fdf1ed;
  border-color: #f3cec0;
  border-style: dashed;
}

.bubble-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

/* 暖橙气泡内的强调文字统一改成白底 / 深色字，保证对比度 */
.day-line {
  display: inline-block;
  margin: 2px 0;
  padding: 1px 8px;
  border-radius: 6px;
  border: 1px solid var(--brand-border);
  background: #fff;
  color: var(--ink) !important;
  font-weight: 800;
  letter-spacing: 0.02em;
}

.knowledge-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
  padding: 7px 10px;
  border: 1px solid var(--brand-border);
  border-radius: 9px;
  background: #fff;
  color: var(--ink);
  font-size: 11px;
  cursor: pointer;
  user-select: none;
}
.knowledge-bar strong { color: var(--ink); font-size: 12px; }
.kb-dot { width: 7px; height: 7px; border-radius: 999px; background: var(--green); }
.kb-item { padding: 2px 7px; border-radius: 999px; background: var(--surface-soft); border: 1px solid var(--line); color: var(--ink-soft); }
.kb-toggle { margin-left: auto; color: var(--brand-deep); }
.knowledge-detail {
  margin: -4px 0 10px;
  padding: 7px 10px;
  border-left: 3px solid var(--green-border);
  border-radius: 6px;
  background: var(--green-soft);
  color: var(--ink-soft);
  font-size: 11px;
  line-height: 1.6;
}
.text-line.line-heading { display: inline-block; margin: 4px 0 2px; font-weight: 800; color: var(--ink); }
.text-line.line-bullet { display: block; padding-left: 4px; }
.text-line.line-notice { display: block; color: var(--amber-strong); font-weight: 600; }
.text-line.line-day { display: inline-block; margin: 3px 0; padding: 1px 8px; border-radius: 6px; background: #fff; border: 1px solid var(--brand-border); color: var(--ink); font-weight: 800; }
.bullet-dot { margin-right: 6px; color: var(--brand-deep); font-weight: 800; }
.text-line strong { color: var(--ink); font-weight: 800; }

.streaming-text {
  margin-bottom: 10px;
  min-height: 1.75em;
}

.type-cursor {
  display: inline-block;
  width: 2px;
  height: 1em;
  margin-left: 2px;
  vertical-align: -2px;
  background: var(--brand);
  animation: caret-blink 0.9s steps(1) infinite;
}

@keyframes caret-blink {
  50% {
    opacity: 0;
  }
}

.stream-box {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 210px;
  padding-top: 10px;
  border-top: 1px dashed var(--line);
}

.stream-dots {
  display: inline-flex;
  gap: 4px;
  align-items: center;
}

.stream-dots i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--brand);
  animation: dot-pulse 1.1s ease-in-out infinite;
}

.stream-dots i:nth-child(2) {
  animation-delay: 0.16s;
}

.stream-dots i:nth-child(3) {
  animation-delay: 0.32s;
}

.stream-copy {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.stream-copy strong {
  font-size: 13px;
  font-weight: 700;
}

.stream-copy span {
  font-size: 12px;
  word-break: break-word;
}

.error-head {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
  font-size: 12px;
  font-weight: 700;
  color: #b9584a;
}

.error-head svg {
  width: 15px;
  height: 15px;
}

.missing-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
}

.missing-label {
  font-size: 12px;
  font-weight: 700;
  color: var(--ink);
}

/* 原琥珀字叠在橙色气泡上对比度不足，改为白底 + 深色字 + 橙色描边 */
.missing-tag {
  background: #fff !important;
  border: 1px solid var(--brand-border) !important;
  color: var(--ink) !important;
  font-weight: 600;
}

.compare-card {
  margin: 12px 0 14px;
  padding: 12px 14px;
  border: 1px solid var(--brand-border);
  border-radius: 12px;
  background: linear-gradient(180deg, #fff8f2 0%, #ffffff 100%);
  font-size: 12px;
}

.compare-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}

.compare-head strong {
  color: var(--brand-deep);
  font-size: 13px;
}

.compare-winner {
  flex: 0 0 auto;
  padding: 2px 9px;
  border: 1px solid var(--green-border);
  border-radius: 999px;
  background: var(--green-soft);
  color: var(--green);
  font-size: 11px;
  font-weight: 700;
}

.compare-winner.keep-old {
  border-color: var(--blue-border);
  background: var(--blue-soft);
  color: var(--blue);
}

.compare-changes {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.change-chip {
  padding: 2px 8px;
  border: 1px solid var(--amber-border);
  border-radius: 6px;
  background: var(--amber-soft);
  color: var(--amber);
  font-size: 11px;
}

.compare-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.compare-col {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  padding: 9px 10px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: #fff;
}

.compare-col.is-new {
  border-color: var(--brand-border);
  background: var(--brand-soft);
}

.compare-col strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.compare-label {
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
}

.compare-cost {
  color: var(--brand-deep);
  font-weight: 700;
}

.compare-reason {
  margin: 10px 0 0;
  padding: 8px 10px;
  border-left: 3px solid var(--brand);
  border-radius: 0 6px 6px 0;
  background: #fff;
  color: var(--ink-soft);
  line-height: 1.6;
}

.compare-list {
  margin-top: 8px;
}

.compare-list-title {
  display: inline-block;
  margin-bottom: 3px;
  font-size: 11px;
  font-weight: 700;
}

.compare-list-title.improve {
  color: var(--green);
}

.compare-list-title.tradeoff {
  color: var(--amber);
}

.compare-list-title.advice {
  color: var(--blue);
}

.compare-list ul {
  margin: 0;
  padding-left: 18px;
  color: var(--ink-soft);
  line-height: 1.6;
}

.bubble-time {
  display: block;
  margin-top: 8px;
  font-size: 11px;
  color: var(--muted);
  text-align: right;
}

@media (max-width: 720px) {
  .bubble {
    max-width: 86%;
    padding: 12px 13px;
  }
}

/* ReAct 工具调用时间线：轮次 / 工具 / 缓存状态 / 观测摘要 */
.tool-trace-card {
  margin: 0 0 12px;
  padding: 10px 12px;
  border: 1px solid var(--brand-soft, #fde3d3);
  border-radius: 10px;
  background: #fffaf6;
  font-size: 11px;
}
.tool-trace-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 6px;
}
.tool-trace-head strong { color: var(--brand, #f2763b); font-size: 12px; }
.tool-trace-head span { color: var(--muted); }
.tool-trace-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
  border-top: 1px dashed #f3e2d6;
  flex-wrap: wrap;
}
.tool-round {
  flex: 0 0 auto;
  padding: 1px 6px;
  border-radius: 5px;
  background: var(--brand-soft, #fde3d3);
  color: var(--brand, #f2763b);
  font-weight: 700;
}
.tool-name { flex: 0 0 auto; font-weight: 700; color: var(--ink); }
.tool-cache {
  flex: 0 0 auto;
  padding: 1px 6px;
  border-radius: 5px;
  background: #f3f4f6;
  color: var(--ink-soft);
}
.tool-cache.is-hit { background: var(--green-soft); color: #2f8f84; }
.tool-cache.is-stale { background: #fff2d9; color: var(--amber-strong); }
.tool-summary { color: var(--muted); overflow-wrap: anywhere; }

.graph-ref-card {
  margin: 0 0 12px;
  padding: 10px 12px;
  border: 1px solid var(--purple-border);
  border-radius: 10px;
  background: #fff;
  font-size: 11px;
}
.graph-ref-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.graph-ref-head strong { color: var(--purple); font-size: 12px; }
.graph-ref-head span { color: var(--muted); }
.graph-ref-subway { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 8px; }
.subway-label { padding: 2px 7px; border-radius: 5px; background: var(--purple-soft); color: var(--purple); font-weight: 700; }
.subway-chip { padding: 2px 7px; border-radius: 999px; background: var(--surface-soft); border: 1px solid var(--line); color: var(--ink-soft); }
.graph-ref-relations { display: flex; flex-direction: column; gap: 3px; margin-top: 8px; color: var(--ink-soft); }
.relation-line i { margin: 0 5px; color: var(--brand-deep); font-style: normal; }
</style>