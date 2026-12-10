<script setup lang="ts">
import { computed, ref, type Component } from 'vue'
import {
  NButton,
  NCard,
  NCollapse,
  NCollapseItem,
  NIcon,
  NTag,
  NTimeline,
  NTimelineItem,
} from 'naive-ui'
import {
  CalendarOutline,
  CarSportOutline,
  CheckmarkCircleOutline,
  CompassOutline,
  InformationCircleOutline,
  LocationOutline,
  PeopleOutline,
  RestaurantOutline,
  WalletOutline,
} from '@vicons/ionicons5'
import type { TravelPlan } from '../types/travel'
import { downloadMarkdown, exportFilename, planToMarkdown } from '../utils/export'

const props = defineProps<{ plan: TravelPlan }>()

const itemIcons: Record<string, Component> = {
  attraction: LocationOutline,
  meal: RestaurantOutline,
  transport: CarSportOutline,
  note: InformationCircleOutline,
}

const typeLabels: Record<string, string> = {
  attraction: '景点',
  meal: '餐饮',
  transport: '交通',
  note: '提示',
}

const defaultExpanded = ['day-1']
const copied = ref(false)
const itemCount = computed(() =>
  props.plan.days_plan.reduce((total, day) => total + day.items.length, 0),
)

function iconFor(type: string): Component {
  return itemIcons[type] ?? LocationOutline
}

function typeLabel(type: string): string {
  return typeLabels[type] ?? '安排'
}

/** 景点 / 餐饮 / 交通 / 提示分别使用不同浅色小标识。 */
function badgeClass(type: string): string {
  const key = ['attraction', 'meal', 'transport', 'note'].includes(type)
    ? type
    : 'note'
  return `badge-${key}`
}

function formatAmount(value: number): string {
  return new Intl.NumberFormat('zh-CN').format(value || 0)
}

function exportMarkdown(): void {
  downloadMarkdown(
    exportFilename(props.plan.title || '旅行行程'),
    planToMarkdown(props.plan),
  )
}

async function copySummary(): Promise<void> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(planToMarkdown(props.plan))
      copied.value = true
      window.setTimeout(() => {
        copied.value = false
      }, 1800)
    }
  } catch {
    copied.value = false
  }
}
</script>

<template>
  <NCard class="plan-card" :bordered="false" size="small">
    <template #header>
      <div class="plan-head">
        <div class="plan-head-main">
          <span class="eyebrow">
            <NIcon :size="13"><CompassOutline /></NIcon>
            为你定制
          </span>
          <h3>{{ props.plan.title || '旅行行程' }}</h3>
        </div>
        <NTag round :bordered="false" class="plan-tag">{{ props.plan.days }} 天</NTag>
      </div>
    </template>

    <div class="plan-actions">
      <NButton size="tiny" quaternary class="action-btn" @click="exportMarkdown">
        导出 Markdown
      </NButton>
      <NButton size="tiny" quaternary class="action-btn action-green" @click="copySummary">
        {{ copied ? '已复制' : '复制行程' }}
      </NButton>
    </div>

    <div class="meta-row">
      <span><NIcon :size="14"><LocationOutline /></NIcon>{{ props.plan.destination || '目的地待定' }}</span>
      <span><NIcon :size="14"><CalendarOutline /></NIcon>{{ props.plan.start_date || '日期待定' }}</span>
      <span><NIcon :size="14"><PeopleOutline /></NIcon>{{ props.plan.travelers }} 人</span>
    </div>

    <div class="budget-grid">
      <div class="budget-cell">
        <span class="cell-label"><NIcon :size="13"><WalletOutline /></NIcon>预算</span>
        <strong>{{ props.plan.budget || '未设定' }}</strong>
      </div>
      <div class="budget-cell">
        <span class="cell-label">预估总花费</span>
        <strong>{{ formatAmount(props.plan.total_estimated_cost) }} {{ props.plan.currency }}</strong>
      </div>
      <div class="budget-cell">
        <span class="cell-label">行程容量</span>
        <strong>{{ props.plan.days_plan.length }} 天 / {{ itemCount }} 项</strong>
      </div>
    </div>

    <div class="thin-divider" />

    <NCollapse :default-expanded-names="defaultExpanded" class="day-collapse">
      <NCollapseItem
        v-for="day in props.plan.days_plan"
        :key="day.day"
        :name="`day-${day.day}`"
      >
        <template #header>
          <div class="day-header">
            <span class="day-index">DAY {{ String(day.day).padStart(2, '0') }}</span>
            <span class="day-theme">{{ day.theme || '精彩一日' }}</span>
          </div>
        </template>
        <template #header-extra>
          <span class="day-cost">
            约 {{ formatAmount(day.daily_estimated_cost) }} {{ props.plan.currency }}
          </span>
        </template>

        <div class="day-body">
          <div v-if="day.date" class="day-date">
            <NIcon :size="13"><CalendarOutline /></NIcon>{{ day.date }}
          </div>
          <NTimeline class="day-timeline">
            <NTimelineItem
              v-for="(item, index) in day.items"
              :key="index"
              type="default"
              :title="item.name"
              :time="item.time || '待定'"
            >
              <div class="timeline-content">
                <span class="item-badge" :class="badgeClass(item.type)">
                  <NIcon :size="13"><component :is="iconFor(item.type)" /></NIcon>
                  {{ typeLabel(item.type) }}
                </span>
                <p v-if="item.description" class="item-desc">{{ item.description }}</p>
                <p v-if="item.address" class="item-address">{{ item.address }}</p>
                <p v-if="item.tips" class="item-tips">提示：{{ item.tips }}</p>
                <span v-if="item.estimated_cost > 0" class="item-cost">
                  约 {{ formatAmount(item.estimated_cost) }} {{ props.plan.currency }}
                </span>
              </div>
            </NTimelineItem>
          </NTimeline>
        </div>
      </NCollapseItem>
    </NCollapse>

    <template #footer>
      <div v-if="props.plan.transport_summary" class="transport">
        <NIcon :size="14"><CarSportOutline /></NIcon>
        <span>交通：{{ props.plan.transport_summary }}</span>
      </div>
      <div v-if="props.plan.notes?.length" class="notes">
        <div class="notes-title">
          <NIcon :size="14"><CheckmarkCircleOutline /></NIcon>出行小贴士
        </div>
        <ul>
          <li v-for="(note, index) in props.plan.notes" :key="index">{{ note }}</li>
        </ul>
      </div>
    </template>
  </NCard>
</template>

<style scoped>
.plan-card {
  margin-top: 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: #ffffff;
  box-shadow: var(--shadow-sm);
  text-align: left;
}

.plan-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.plan-head-main h3 {
  margin: 4px 0 0;
  font-size: 17px;
  font-weight: 800;
}

.eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--brand-deep);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
}

.plan-tag {
  background: var(--brand-soft) !important;
  color: var(--brand-deep) !important;
}

.plan-actions {
  display: flex;
  gap: 6px;
  margin: 8px 0 10px;
}

.action-btn {
  border: 1px solid var(--brand-border) !important;
  background: var(--brand-soft) !important;
  color: var(--brand-deep) !important;
}

.action-green {
  border-color: var(--green-border) !important;
  background: var(--green-soft) !important;
  color: var(--green) !important;
}

.meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  font-size: 13px;
}

.meta-row span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.budget-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-top: 16px;
}

.budget-cell {
  padding: 12px;
  border-radius: 10px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
}

.budget-cell:nth-child(2) {
  background: var(--brand-soft);
  border-color: var(--brand-border);
}

.budget-cell:nth-child(3) {
  background: var(--blue-soft);
  border-color: var(--blue-border);
}

.cell-label {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
}

.budget-cell strong {
  display: block;
  margin-top: 6px;
  font-size: 14px;
  font-weight: 800;
  word-break: break-word;
}

.thin-divider {
  height: 1px;
  margin: 16px 0 6px;
  background: var(--line);
}

.day-header {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* Day1 / Day2 等天数标签加粗醒目 */
.day-index {
  padding: 3px 9px;
  border: 1px solid var(--brand-border);
  border-radius: 7px;
  background: var(--brand-soft);
  color: var(--brand-deep) !important;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.06em;
}

.day-theme {
  font-size: 13px;
  font-weight: 750;
}

.day-cost {
  color: var(--brand-deep);
  font-size: 12px;
  font-weight: 650;
}

.day-body {
  padding: 4px 0 2px;
}

.day-date {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 8px;
  font-size: 12px;
}

.timeline-content {
  font-size: 12px;
  line-height: 1.6;
}

.item-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 1px 8px;
  border: 1px solid var(--line);
  border-radius: 999px;
  font-size: 11px;
  font-weight: 650;
}

.item-badge.badge-attraction {
  background: var(--blue-soft);
  border-color: var(--blue-border);
  color: var(--blue) !important;
}

.item-badge.badge-meal {
  background: var(--amber-soft);
  border-color: var(--amber-border);
  color: var(--amber) !important;
}

.item-badge.badge-transport {
  background: var(--green-soft);
  border-color: var(--green-border);
  color: var(--green) !important;
}

.item-badge.badge-note {
  background: var(--purple-soft);
  border-color: var(--purple-border);
  color: var(--purple) !important;
}

.timeline-content p {
  margin: 5px 0 0;
}

.item-cost {
  display: inline-block;
  margin-top: 5px;
  font-weight: 800;
}

.transport {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
}

.notes {
  margin-top: 12px;
  padding: 10px 12px;
  border-left: 3px solid var(--brand);
  border-radius: 8px;
  background: var(--surface-warm);
}

.notes-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 700;
}

.notes ul {
  margin: 6px 0 0;
  padding-left: 18px;
  font-size: 12px;
  line-height: 1.7;
}

.day-collapse :deep(.n-collapse-item__content-wrapper__content) {
  padding-bottom: 8px;
}

@media (max-width: 720px) {
  .budget-grid {
    grid-template-columns: 1fr;
  }

  .meta-row {
    gap: 10px;
  }
}
</style>
