<script setup lang="ts">
import { computed, ref } from 'vue'
import { NIcon } from 'naive-ui'
import { attractionImage } from '../utils/attractionImage'
import type { AttractionItem } from '../types/attraction'
import {
  CalendarOutline,
  CarSportOutline,
  CheckmarkCircleOutline,
  CompassOutline,
  InformationCircleOutline,
  LeafOutline,
  LocationOutline,
  PeopleOutline,
  RestaurantOutline,
  WalletOutline,
} from '@vicons/ionicons5'
import type { DestinationWorkspace, SessionContext } from '../types/travel'

const props = defineProps<{
  workspace: DestinationWorkspace | null
  context: SessionContext | null
  loading?: boolean
}>()

const paramFields: { key: string; label: string }[] = [
  { key: 'destination', label: '目的地' },
  { key: 'start_date', label: '出发日期' },
  { key: 'days', label: '天数' },
  { key: 'travelers', label: '人数' },
  { key: 'budget', label: '预算' },
  { key: 'preferences', label: '偏好' },
]

const fieldLabels: Record<string, string> = {
  destination: '目的地',
  start_date: '出发日期',
  days: '出行天数',
  travelers: '出行人数',
  budget: '预算',
  preferences: '偏好',
}

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === '' || value === 0) return ''
  if (Array.isArray(value)) return value.map(String).join('、')
  return String(value)
}

const paramRows = computed(() =>
  paramFields
    .map((field) => ({
      label: field.label,
      value: displayValue(props.context?.travel_params?.[field.key]),
    }))
    .filter((row) => row.value),
)

const missingLabels = computed(() =>
  (props.context?.missing_fields ?? []).map((key) => fieldLabels[key] ?? key),
)

const weatherText = computed(() => {
  const weather = props.workspace?.weather
  if (!weather || !weather.weather) return ''
  const parts = [weather.weather]
  if (weather.temperature) parts.push(`${weather.temperature}°C`)
  if (weather.winddirection) parts.push(weather.winddirection)
  return parts.join(' · ')
})

const activePanel = ref<'context' | 'budget' | null>(null)

const budgetText = computed(() => {
  const value = props.context?.travel_params?.budget
  return value ? String(value) : '尚未设置预算'
})

/** 工作台景点卡：没有在线图时按名称生成一张专属代表图。 */
function highlightImage(name: string, category: string): string {
  const item: AttractionItem = {
    id: name, city: '', name, type: category, rating: 0,
    intro: '', route: '', hours: '', best_time: '', detail: '',
    highlights: [], tips: [], image: null, image_source: 'none',
  }
  return attractionImage(item)
}
</script>

<template>
  <aside class="workspace-panel panel">
    <div class="ws-head">
      <div>
        <div class="section-title">AGENT WORKSPACE</div>
        <h2>Agent 工作台</h2>
      </div>
      <span class="ws-state">
        <span class="ws-dot" />
        {{ props.workspace ? '目的地已锁定' : '等待识别目的地' }}
      </span>
    </div>

    <div class="ws-scroll">
      <div v-if="activePanel" class="ws-popover">
        <div class="popover-head">
          <strong>{{ activePanel === 'context' ? '任务上下文' : '预算参考' }}</strong>
          <button type="button" @click="activePanel = null">×</button>
        </div>
        <template v-if="activePanel === 'context'">
          <p>任务：{{ props.context?.title || '旅行规划任务' }}</p>
          <p>状态：{{ props.context?.status === 'done' ? '方案已生成' : props.context?.status === 'clarifying' ? '信息待补充' : '收集中' }}</p>
          <div v-for="row in paramRows" :key="row.label" class="popover-row">
            <span>{{ row.label }}</span><strong>{{ row.value }}</strong>
          </div>
          <p v-if="missingLabels.length" class="popover-missing">待补充：{{ missingLabels.join('、') }}</p>
        </template>
        <template v-else>
          <div class="popover-row"><span>当前预算</span><strong>{{ budgetText }}</strong></div>
          <p>{{ props.context?.has_plan ? '已生成行程方案，预估总花费可在中间栏行程卡查看。' : '尚未生成方案，补齐 6 项必填信息后即可预估花费。' }}</p>
          <p class="popover-tip">预算参考来自任务参数与方案预估，实际价格以预订平台为准。</p>
        </template>
      </div>

      <div v-if="props.loading" class="ws-placeholder">
        <span class="mini-dots"><i /><i /><i /></span>
        <span>正在整理目的地资料…</span>
      </div>

      <div v-else-if="!props.workspace" class="ws-placeholder">
        <div class="placeholder-icon">
          <NIcon :size="26"><CompassOutline /></NIcon>
        </div>
        <strong>工作台待命中</strong>
        <p>
          在中间栏提交任务并确定旅游地点后，这里会展示目的地信息、景点概况、酒店与交通建议。
        </p>
        <ol>
          <li>提交任务，说明想去哪里</li>
          <li>Agent 识别目的地并主动追问</li>
          <li>工作台自动加载目的地简报</li>
        </ol>
      </div>

      <template v-else>
        <section class="ws-block">
          <div class="block-title">
            <NIcon :size="14"><CalendarOutline /></NIcon>当前任务
          </div>
          <div class="task-title-row">
            <strong>{{ props.context?.title || '旅行规划任务' }}</strong>
            <span class="chip">{{ props.context?.status === 'done' ? '方案已生成' : '收集中' }}</span>
          </div>
          <div v-if="paramRows.length" class="param-grid">
            <div v-for="row in paramRows" :key="row.label" class="param-cell">
              <span>{{ row.label }}</span>
              <strong>{{ row.value }}</strong>
            </div>
          </div>
          <div v-if="missingLabels.length" class="missing-line">
            待补充：{{ missingLabels.join('、') }}
          </div>
        </section>

        <section class="ws-block">
          <div class="block-title">
            <NIcon :size="14"><LocationOutline /></NIcon>目的地信息
          </div>
          <h3 class="dest-name">{{ props.workspace.destination }}</h3>
          <p class="tagline">{{ props.workspace.tagline }}</p>
          <p class="ws-text">{{ props.workspace.summary }}</p>
          <div class="fact-row">
            <span><NIcon :size="13"><LeafOutline /></NIcon>{{ props.workspace.best_season }}</span>
            <span v-if="weatherText"><NIcon :size="13"><InformationCircleOutline /></NIcon>{{ weatherText }}</span>
          </div>
          <p class="ws-text dim">{{ props.workspace.climate }}</p>
        </section>

        <section class="ws-block">
          <div class="block-title">
            <NIcon :size="14"><CompassOutline /></NIcon>景点概况
            <span class="chip">{{ props.workspace.highlights.length }} 处</span>
          </div>
          <div v-for="item in props.workspace.highlights" :key="item.name" class="ws-card">
            <img class="ws-thumb" :src="highlightImage(item.name, item.category)" :alt="item.name" />
            <div class="card-head">
              <strong>{{ item.name }}</strong>
              <span class="chip">{{ item.category }}</span>
            </div>
            <p class="ws-text">{{ item.description }}</p>
            <p v-if="item.area" class="ws-text dim">位置：{{ item.area }}</p>
            <p v-if="item.tips" class="ws-text dim">提示：{{ item.tips }}</p>
          </div>
        </section>

        <section class="ws-block">
          <div class="block-title">
            <NIcon :size="14"><InformationCircleOutline /></NIcon>酒店建议
          </div>
          <div v-for="hotel in props.workspace.hotels" :key="hotel.area" class="ws-card">
            <div class="card-head">
              <strong>{{ hotel.area }}</strong>
              <span class="chip">{{ hotel.price_level || '参考' }}</span>
            </div>
            <p class="ws-text">{{ hotel.type }}</p>
            <p v-if="hotel.tips" class="ws-text dim">{{ hotel.tips }}</p>
          </div>
        </section>

        <section class="ws-block">
          <div class="block-title">
            <NIcon :size="14"><CarSportOutline /></NIcon>交通
          </div>
          <div class="ws-card">
            <p class="ws-text"><strong>抵达：</strong>{{ props.workspace.transport.arrival }}</p>
            <p class="ws-text"><strong>市内：</strong>{{ props.workspace.transport.local }}</p>
            <ul v-if="props.workspace.transport.tips.length" class="ws-list">
              <li v-for="(tip, index) in props.workspace.transport.tips" :key="index">{{ tip }}</li>
            </ul>
          </div>
        </section>

        <section v-if="props.workspace.food.length || props.workspace.notes.length" class="ws-block">
          <div class="block-title">
            <NIcon :size="14"><RestaurantOutline /></NIcon>美食与贴士
          </div>
          <div v-if="props.workspace.food.length" class="tag-row">
            <span v-for="food in props.workspace.food" :key="food" class="chip">{{ food }}</span>
          </div>
          <ul v-if="props.workspace.notes.length" class="ws-list">
            <li v-for="(note, index) in props.workspace.notes" :key="index">{{ note }}</li>
          </ul>
        </section>

        <section class="ws-block ws-source">
          <div class="block-title">
            <NIcon :size="14"><CheckmarkCircleOutline /></NIcon>数据来源
          </div>
          <p class="ws-text dim">{{ props.workspace.source }}</p>
          <p class="ws-text dim">{{ props.workspace.disclaimer }}</p>
        </section>
      </template>
    </div>

    <div class="ws-foot">
      <button
        type="button"
        :class="{ active: activePanel === 'context' }"
        @click="activePanel = activePanel === 'context' ? null : 'context'"
      >
        <NIcon :size="13"><PeopleOutline /></NIcon>任务上下文
      </button>
      <button
        type="button"
        :class="{ active: activePanel === 'budget' }"
        @click="activePanel = activePanel === 'budget' ? null : 'budget'"
      >
        <NIcon :size="13"><WalletOutline /></NIcon>预算参考
      </button>
    </div>
  </aside>
</template>

<style scoped>
.workspace-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.ws-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 16px 16px 12px;
  border-bottom: 1px solid var(--line);
  background: var(--surface-soft);
  border-radius: var(--radius-lg) var(--radius-lg) 0 0;
}

.ws-head h2 {
  margin: 4px 0 0;
  font-size: 15px;
  font-weight: 750;
}

.ws-head .section-title {
  color: var(--green);
}

.ws-state {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--green-soft);
  color: var(--green);
  font-size: 10px;
  white-space: nowrap;
}

.ws-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--green);
}

.ws-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 4px 16px 16px;
}

.ws-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 40px 12px;
  font-size: 12px;
  text-align: center;
}

.ws-placeholder p {
  margin: 0;
  line-height: 1.8;
}

.ws-placeholder ol {
  margin: 8px 0 0;
  padding-left: 18px;
  text-align: left;
  line-height: 1.9;
}

.placeholder-icon {
  width: 48px;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--line-strong);
  border-radius: 14px;
}

.mini-dots {
  display: inline-flex;
  gap: 4px;
}

.mini-dots i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--brand);
  animation: dot-pulse 1.1s ease-in-out infinite;
}

.mini-dots i:nth-child(2) {
  animation-delay: 0.16s;
}

.mini-dots i:nth-child(3) {
  animation-delay: 0.32s;
}

.ws-block {
  padding: 14px 0;
  border-bottom: 1px dashed var(--line);
}

.ws-block:last-child {
  border-bottom: none;
}

.block-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
  font-size: 12px;
  font-weight: 750;
}

.block-title :deep(svg) {
  color: var(--brand);
}

/* 工作台标签按板块填充不同浅色 */
.ws-block .chip {
  background: var(--brand-soft);
  border-color: var(--brand-border);
  color: var(--brand-deep);
}

.ws-block:nth-of-type(1) .chip {
  background: var(--green-soft);
  border-color: var(--green-border);
  color: var(--green);
}

.ws-block:nth-of-type(3) .chip {
  background: var(--blue-soft);
  border-color: var(--blue-border);
  color: var(--blue);
}

.ws-block:nth-of-type(5) .block-title :deep(svg) {
  color: var(--green);
}

.ws-block:nth-of-type(6) .chip {
  background: var(--amber-soft);
  border-color: var(--amber-border);
  color: var(--amber);
}

.task-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 13px;
}

.param-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  margin-top: 10px;
}

.param-cell {
  padding: 8px;
  border: 1px solid var(--brand-border);
  border-radius: 9px;
  background: var(--surface-warm);
}

.param-cell span {
  display: block;
  font-size: 10px;
}

.param-cell strong {
  display: block;
  margin-top: 3px;
  font-size: 12px;
  word-break: break-word;
}

.missing-line {
  margin-top: 8px;
  font-size: 11px;
}

.dest-name {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
}

.tagline {
  margin: 4px 0 8px;
  font-size: 12px;
  font-weight: 650;
}

.ws-text {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.7;
}

.ws-text.dim {
  font-size: 11px;
  opacity: 0.85;
}

.fact-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}

.fact-row span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 8px;
  border: 1px solid var(--line);
  border-radius: 8px;
  font-size: 11px;
}

.ws-card {
  padding: 10px 11px;
  margin-bottom: 8px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #ffffff;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
}

.ws-list {
  margin: 8px 0 0;
  padding-left: 16px;
  font-size: 11px;
  line-height: 1.8;
}

.tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.ws-source {
  border-top: 1px solid var(--line);
  border-bottom: none;
}

.ws-foot {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 14px;
  border-top: 1px solid var(--line);
  font-size: 10px;
}

.ws-foot span,
.ws-foot button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.ws-foot button {
  border: 0;
  background: none;
  color: var(--ink-soft);
  font-size: 10px;
  padding: 4px 6px;
  border-radius: 6px;
}

.ws-foot button:hover,
.ws-foot button.active {
  background: var(--brand-soft);
  color: var(--brand-deep);
}

.ws-thumb {
  display: block;
  width: 100%;
  height: 92px;
  object-fit: cover;
  border-radius: 8px;
  margin-bottom: 8px;
  background: var(--surface-soft);
}

.ws-popover {
  margin-bottom: 12px;
  padding: 11px 12px;
  border: 1px solid var(--brand-border);
  border-radius: 10px;
  background: linear-gradient(180deg, #fff8f2, #fff);
  font-size: 11px;
  color: var(--ink-soft);
}

.popover-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--ink);
}

.popover-head button {
  border: 0;
  background: none;
  color: var(--muted);
  font-size: 16px;
}

.ws-popover p {
  margin: 4px 0;
  line-height: 1.6;
}

.popover-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 5px 8px;
  margin-top: 4px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: #fff;
}

.popover-row strong {
  color: var(--ink);
}

.popover-missing {
  color: var(--amber-strong);
}

.popover-tip {
  color: var(--muted);
}
</style>
