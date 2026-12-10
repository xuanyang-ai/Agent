<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { NPopconfirm } from 'naive-ui'
import { ApiClientError } from '../api/http'
import {
  batchDeleteItineraries,
  deleteItinerary,
  getItinerary,
  listItineraries,
} from '../api/admin'
import type { ItineraryDetail, ItinerarySummary } from '../types/admin'
import TravelPlanCard from '../components/TravelPlanCard.vue'

const emit = defineEmits<{ back: [] }>()

const rows = ref<ItinerarySummary[]>([])
const detail = ref<ItineraryDetail | null>(null)
const loading = ref(false)
const notice = ref('')
const selectedIds = ref<number[]>([])
let noticeTimer: number | undefined

function showNotice(text: string): void {
  notice.value = text
  if (noticeTimer) window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => {
    notice.value = ''
  }, 2800)
}

function friendlyError(error: unknown): string {
  return error instanceof ApiClientError ? error.message : '操作失败，请稍后重试'
}

const totals = computed(() => ({
  days: rows.value.reduce((sum, item) => sum + (item.days || 0), 0),
  cost: rows.value.reduce((sum, item) => sum + (item.total_estimated_cost || 0), 0),
  items: rows.value.reduce((sum, item) => sum + (item.item_count || 0), 0),
}))

const allSelected = computed(
  () => rows.value.length > 0 && selectedIds.value.length === rows.value.length,
)
const someSelected = computed(
  () => selectedIds.value.length > 0 && !allSelected.value,
)

function toggleAll(): void {
  selectedIds.value = allSelected.value ? [] : rows.value.map((item) => item.id)
}

function toggleOne(id: number): void {
  selectedIds.value = selectedIds.value.includes(id)
    ? selectedIds.value.filter((item) => item !== id)
    : [...selectedIds.value, id]
}

async function load(): Promise<void> {
  loading.value = true
  try {
    rows.value = await listItineraries()
    const alive = new Set(rows.value.map((item) => item.id))
    selectedIds.value = selectedIds.value.filter((id) => alive.has(id))
  } catch (error) {
    showNotice(friendlyError(error))
  } finally {
    loading.value = false
  }
}

async function openDetail(id: number): Promise<void> {
  try {
    detail.value = await getItinerary(id)
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

async function remove(id: number): Promise<void> {
  try {
    await deleteItinerary(id)
    if (detail.value?.id === id) detail.value = null
    selectedIds.value = selectedIds.value.filter((item) => item !== id)
    showNotice('行程单已删除')
    await load()
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

async function batchRemove(): Promise<void> {
  if (!selectedIds.value.length) return
  const ids = [...selectedIds.value]
  try {
    const result = await batchDeleteItineraries(ids)
    if (detail.value && ids.includes(detail.value.id)) detail.value = null
    selectedIds.value = []
    showNotice(result.message || `已删除 ${ids.length} 份行程单`)
    await load()
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

function amount(value: number): string {
  return new Intl.NumberFormat('zh-CN').format(value || 0)
}

onMounted(() => {
  void load()
})
</script>

<template>
  <section class="itinerary-page panel">
    <div class="page-head">
      <div>
        <div class="section-title">ITINERARY LIST</div>
        <h2><span class="head-mark" />行程单</h2>
        <p class="subtitle">自动记录每个任务最终确定的行程，支持查看历史行程与删除</p>
      </div>
      <div class="head-right">
        <span v-if="notice" class="notice">{{ notice }}</span>
        <button type="button" class="plain-btn" @click="load">刷新</button>
        <button type="button" class="plain-btn" @click="emit('back')">返回对话</button>
      </div>
    </div>

    <div class="summary-bar">
      <span class="summary-item"><strong>{{ rows.length }}</strong> 份行程单</span>
      <span class="summary-item"><strong>{{ totals.days }}</strong> 天总行程</span>
      <span class="summary-item"><strong>{{ totals.items }}</strong> 项安排</span>
      <span class="summary-item"><strong>{{ amount(totals.cost) }}</strong> 元预估总花费</span>
      <span class="summary-tip">方案每次优化都会同步更新对应的行程单</span>
    </div>

    <div class="batch-bar">
      <label class="check-all" @click.stop>
        <input type="checkbox" :checked="allSelected" @change="toggleAll" />
        <span>全选</span>
        <em v-if="someSelected">（部分选中）</em>
      </label>
      <span class="batch-hint">已选 {{ selectedIds.length }} / {{ rows.length }} 份</span>
      <NPopconfirm positive-text="确认删除" negative-text="取消" @positive-click="batchRemove">
        <template #trigger>
          <button type="button" class="batch-delete-btn" :disabled="!selectedIds.length">
            批量删除{{ selectedIds.length ? `（${selectedIds.length}）` : '' }}
          </button>
        </template>
        确认删除选中的 {{ selectedIds.length }} 份行程单？此操作不可撤销。
      </NPopconfirm>
    </div>

    <div class="body-grid">
      <div class="list-pane">
        <div v-if="loading" class="empty">正在加载行程单…</div>
        <div v-else-if="!rows.length" class="empty">
          还没有行程单。到「对话规划」里生成一份完整方案后，这里会自动出现。
        </div>
        <div v-else class="card-list">
          <div
            v-for="item in rows"
            :key="item.id"
            class="itinerary-card"
            :class="{ active: detail?.id === item.id, picked: selectedIds.includes(item.id) }"
            @click="openDetail(item.id)"
          >
            <div class="card-top">
              <label class="card-check" @click.stop>
                <input
                  type="checkbox"
                  :checked="selectedIds.includes(item.id)"
                  @change="toggleOne(item.id)"
                />
              </label>
              <strong>{{ item.title }}</strong>
              <span class="status-chip">{{ item.status }}</span>
            </div>
            <div class="card-meta">
              <span>📍 {{ item.destination || '目的地待定' }}</span>
              <span>🗓 {{ item.start_date || '日期待定' }}</span>
              <span>{{ item.days }} 天 · {{ item.travelers }} 人</span>
            </div>
            <div class="card-meta">
              <span>预算 {{ item.budget || '未设定' }}</span>
              <span>{{ item.item_count }} 项安排</span>
              <span>预估 {{ amount(item.total_estimated_cost) }} 元</span>
            </div>
            <div class="card-foot">
              <span>更新于 {{ item.updated_at }}</span>
              <NPopconfirm positive-text="确认删除" negative-text="取消" @positive-click="remove(item.id)">
                <template #trigger>
                  <span class="delete-link" @click.stop>删除</span>
                </template>
                确认删除行程单「{{ item.title }}」？
              </NPopconfirm>
            </div>
          </div>
        </div>
      </div>

      <aside class="detail-pane">
        <div v-if="!detail" class="detail-empty">
          <strong>选择左侧行程单查看完整逐日安排</strong>
          <p>包含景点、餐饮、交通、预估花费与出行小贴士。</p>
        </div>
        <template v-else>
          <div class="detail-head">
            <h3>{{ detail.title }}</h3>
            <button type="button" class="close-btn" @click="detail = null">×</button>
          </div>
          <div class="detail-facts">
            <span>目的地 {{ detail.destination || '—' }}</span>
            <span>出发 {{ detail.start_date || '—' }}</span>
            <span>{{ detail.days }} 天 · {{ detail.travelers }} 人</span>
            <span>预算 {{ detail.budget || '—' }}</span>
          </div>
          <TravelPlanCard v-if="detail.plan" :plan="detail.plan" />
          <p v-else class="detail-empty">该行程单没有可用的结构化方案。</p>
        </template>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.itinerary-page {
  display: flex; flex-direction: column; height: calc(100dvh - 34px); min-height: 0;
  margin: 16px 20px 18px; overflow: hidden; background: #fff;
}
.page-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 16px 20px 14px; border-bottom: 1px solid var(--line); }
.section-title { color: var(--brand-deep); font-size: 10px; font-weight: 800; letter-spacing: 0.14em; }
.page-head h2 { display: flex; align-items: center; gap: 8px; margin: 4px 0 2px; font-size: 18px; font-weight: 700; }
.head-mark { width: 3px; height: 17px; border-radius: 2px; background: var(--brand); }
.subtitle { margin: 0; color: var(--muted); font-size: 12px; }
.head-right { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: flex-end; }
.notice { padding: 5px 10px; border: 1px solid var(--brand-border); border-radius: 8px; background: var(--brand-soft); color: var(--ink); font-size: 11px; }
.plain-btn { padding: 8px 16px; min-height: 36px; border: 1px solid var(--line-strong); border-radius: 8px; background: #fff; color: var(--ink-soft); font-size: 13px; font-weight: 600; }
.plain-btn:hover { border-color: var(--brand); color: var(--brand-deep); }
.summary-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 18px; padding: 12px 20px; border-bottom: 1px solid var(--line); background: var(--surface-soft); font-size: 12px; color: var(--ink-soft); }
.summary-item strong { margin-right: 4px; color: var(--brand-deep); font-size: 16px; }
.summary-tip { margin-left: auto; color: var(--muted); font-size: 11px; }
.batch-bar { display: flex; align-items: center; gap: 14px; padding: 9px 20px; border-bottom: 1px solid var(--line); background: #fff; font-size: 12px; }
.check-all { display: inline-flex; align-items: center; gap: 6px; color: var(--ink-soft); cursor: pointer; font-weight: 600; }
.check-all em { color: var(--muted); font-style: normal; font-weight: 400; font-size: 11px; }
.batch-hint { color: var(--muted); }
.batch-delete-btn { margin-left: auto; padding: 7px 14px; border: 1px solid #e7b6ae; border-radius: 8px; background: #fff5f3; color: #c2544a; font-size: 12px; font-weight: 700; }
.batch-delete-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.batch-delete-btn:not(:disabled):hover { background: #ffe9e4; border-color: #c2544a; }
input[type='checkbox'] { width: 15px; height: 15px; accent-color: var(--brand); cursor: pointer; }
.body-grid { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(330px, 38%) minmax(0, 1fr); }
.list-pane { min-height: 0; overflow: auto; padding: 14px; border-right: 1px solid var(--line); background: var(--surface-soft); }
.empty { padding: 40px 16px; text-align: center; color: var(--muted); font-size: 13px; line-height: 1.8; }
.card-list { display: flex; flex-direction: column; gap: 10px; }
.itinerary-card { display: block; width: 100%; padding: 12px 14px; text-align: left; border: 1px solid var(--line); border-radius: 12px; background: #fff; box-shadow: var(--shadow-sm); cursor: pointer; }
.itinerary-card:hover { border-color: var(--brand-border); }
.itinerary-card.active { border-color: var(--brand); background: var(--brand-soft); }
.itinerary-card.picked { border-color: var(--brand); box-shadow: 0 0 0 2px var(--brand-soft); }
.card-top { display: flex; align-items: center; gap: 8px; }
.card-top strong { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ink); font-size: 14px; }
.card-check { display: inline-flex; align-items: center; flex: 0 0 auto; }
.status-chip { padding: 2px 8px; border-radius: 999px; border: 1px solid var(--green-border); background: var(--green-soft); color: var(--green); font-size: 10px; }
.card-meta { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; color: var(--ink-soft); font-size: 11px; }
.card-foot { display: flex; align-items: center; justify-content: space-between; margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--line); color: var(--muted); font-size: 10px; }
.delete-link { color: #c2544a; font-size: 11px; }
.detail-pane { min-height: 0; overflow: auto; padding: 16px 20px; }
.detail-empty { padding: 40px 12px; text-align: center; color: var(--muted); font-size: 13px; line-height: 1.8; }
.detail-head { display: flex; align-items: center; justify-content: space-between; }
.detail-head h3 { margin: 0; font-size: 16px; }
.close-btn { border: 0; background: none; color: var(--muted); font-size: 20px; }
.detail-facts { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 16px; }
.detail-facts span { padding: 4px 9px; border-radius: 6px; background: var(--surface-soft); border: 1px solid var(--line); color: var(--ink-soft); font-size: 11px; }
@media (max-width: 900px) { .body-grid { grid-template-columns: 1fr; } .list-pane { border-right: 0; } }
</style>
