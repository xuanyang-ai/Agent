<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { NModal, NPopconfirm } from 'naive-ui'
import { ApiClientError } from '../api/http'
import type { ProvinceGroup } from '../types/admin'
import CitySelect from '../components/CitySelect.vue'
import {
  createTransportSchedule,
  deleteTransportSchedule,
  getTransportOptions,
  listTransportSchedules,
  syncTransportWeek,
  updateTransportSchedule,
} from '../api/transport'
import {
  TRANSPORT_MODES,
  WEEKDAY_LABELS,
  type TransportMode,
  type TransportDateOption,
  type TransportSchedule,
  type TransportSchedulePayload,
} from '../types/transport'

const emit = defineEmits<{ back: [] }>()

const PAGE_SIZE = 10
const WEEKDAYS = [1, 2, 3, 4, 5, 6, 7]

const filters = reactive({
  departure_city: '',
  arrival_city: '',
  mode: '',
  schedule_no: '',
  date: '',
})

const options = reactive({
  province_options: [] as ProvinceGroup[],
  modes: [] as TransportMode[],
  dates: [] as TransportDateOption[],
  source: '',
  synced_at: '',
  provider: 'local',
})

const syncing = ref(false)

const providerLabel = computed(() => ({
  local: '本地排班', ctrip: '携程开放接口',
  gt12306: '高铁管家开放接口', custom: '自定义接口',
})[options.provider] || options.provider)

async function syncWeek(): Promise<void> {
  if (syncing.value) return
  syncing.value = true
  try {
    const result = await syncTransportWeek()
    showNotice(result.fallback
      ? '授权接口暂不可用，已降级为本地一周排班'
      : `已同步 ${result.count} 条未来 7 天班次`)
    await loadOptions()
    await load()
  } catch (error) {
    showNotice(friendlyError(error))
  } finally {
    syncing.value = false
  }
}

const rows = ref<TransportSchedule[]>([])
const page = ref(1)
const total = ref(0)
const totalPages = ref(1)
const loading = ref(false)
const notice = ref('')
let noticeTimer: number | undefined

const showEditor = ref(false)
const editingId = ref<number | null>(null)
const saving = ref(false)
const formError = ref('')

const form = reactive({
  schedule_no: '',
  mode: '高铁' as TransportMode,
  departure_city: '',
  arrival_city: '',
  departure_station: '',
  arrival_station: '',
  departure_time: '08:00',
  arrival_time: '12:00',
  duration_minutes: '',
  price: '300',
  weekdays: [...WEEKDAYS],
})

function showNotice(text: string): void {
  notice.value = text
  if (noticeTimer) window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => {
    notice.value = ''
  }, 2600)
}

function friendlyError(error: unknown): string {
  if (error instanceof ApiClientError && error.status === 422) {
    return '请检查班次信息是否填写完整（时间需用 HH:MM 格式）'
  }
  if (error instanceof ApiClientError && error.status === 400) {
    return '筛选条件不合法，请重新选择'
  }
  return error instanceof ApiClientError ? error.message : '操作失败，请稍后重试'
}

function modeClass(mode: string): string {
  const mapping: Record<string, string> = {
    飞机: 'mode-flight',
    高铁: 'mode-highspeed',
    动车: 'mode-emu',
    大巴: 'mode-bus',
    地铁: 'mode-subway',
  }
  return mapping[mode] || 'mode-bus'
}

function weekdayText(days: number[]): string {
  if (!days || days.length === 0 || days.length >= 7) return '每日'
  return days.map((day) => WEEKDAY_LABELS[day] || String(day)).join(',')
}

function formatPrice(value: number): string {
  return Number(value || 0).toFixed(2)
}

const pageButtons = computed<(number | string)[]>(() => {
  const last = totalPages.value
  const current = page.value
  if (last <= 7) return Array.from({ length: last }, (_, index) => index + 1)
  if (current <= 4) {
    return [...Array.from({ length: 6 }, (_, index) => index + 1), '…', last]
  }
  if (current >= last - 3) {
    return [1, '…', ...Array.from({ length: 6 }, (_, index) => last - 5 + index)]
  }
  return [
    1,
    '…',
    current - 2,
    current - 1,
    current,
    current + 1,
    current + 2,
    '…',
    last,
  ]
})

async function loadOptions(): Promise<void> {
  try {
    const data = await getTransportOptions()
    options.province_options = data.province_options || []
    options.modes = data.modes.length ? data.modes : [...TRANSPORT_MODES]
    options.dates = data.dates
    options.source = data.source
    options.synced_at = data.synced_at
    options.provider = data.provider
  } catch {
    options.modes = [...TRANSPORT_MODES]
  }
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const result = await listTransportSchedules({
      departure_city: filters.departure_city || undefined,
      arrival_city: filters.arrival_city || undefined,
      mode: filters.mode || undefined,
      schedule_no: filters.schedule_no.trim() || undefined,
      date: filters.date || undefined,
      page: page.value,
      page_size: PAGE_SIZE,
    })
    rows.value = result.items
    total.value = result.total
    totalPages.value = Math.max(result.total_pages, 1)
    if (page.value > totalPages.value) {
      page.value = totalPages.value
      await load()
    }
  } catch (error) {
    rows.value = []
    total.value = 0
    totalPages.value = 1
    showNotice(friendlyError(error))
  } finally {
    loading.value = false
  }
}

function applyFilters(): void {
  page.value = 1
  void load()
}

function resetFilters(): void {
  filters.departure_city = ''
  filters.arrival_city = ''
  filters.mode = ''
  filters.schedule_no = ''
  filters.date = ''
  applyFilters()
}

function goPage(target: number): void {
  if (target < 1 || target > totalPages.value || target === page.value) return
  page.value = target
  void load()
}

function resetForm(): void {
  form.schedule_no = ''
  form.mode = '高铁'
  form.departure_city = ''
  form.arrival_city = ''
  form.departure_station = ''
  form.arrival_station = ''
  form.departure_time = '08:00'
  form.arrival_time = '12:00'
  form.duration_minutes = ''
  form.price = '300'
  form.weekdays = [...WEEKDAYS]
  formError.value = ''
}

function openCreate(): void {
  editingId.value = null
  resetForm()
  showEditor.value = true
}

function openEdit(item: TransportSchedule): void {
  editingId.value = item.id
  form.schedule_no = item.schedule_no
  form.mode = item.mode
  form.departure_city = item.departure_city
  form.arrival_city = item.arrival_city
  form.departure_station = item.departure_station
  form.arrival_station = item.arrival_station
  form.departure_time = item.departure_time
  form.arrival_time = item.arrival_time
  form.duration_minutes = String(item.duration_minutes)
  form.price = String(item.price)
  form.weekdays = [...item.weekdays]
  formError.value = ''
  showEditor.value = true
}

async function saveForm(): Promise<void> {
  if (saving.value) return
  const payload: TransportSchedulePayload = {
    schedule_no: form.schedule_no.trim(),
    mode: form.mode,
    departure_city: form.departure_city.trim(),
    arrival_city: form.arrival_city.trim(),
    departure_station: form.departure_station.trim(),
    arrival_station: form.arrival_station.trim(),
    departure_time: form.departure_time,
    arrival_time: form.arrival_time,
    cross_day: null,
    duration_minutes: form.duration_minutes === '' ? null : Number(form.duration_minutes),
    price: Number(form.price),
    weekdays: [...form.weekdays],
  }
  const timePattern = /^([01]\d|2[0-3]):[0-5]\d$/
  if (
    !payload.schedule_no ||
    !payload.departure_city ||
    !payload.arrival_city ||
    !timePattern.test(payload.departure_time) ||
    !timePattern.test(payload.arrival_time) ||
    !Number.isFinite(payload.price)
  ) {
    formError.value = '请填写班次号、出发/到达城市、正确的起降时间（HH:MM）与票价'
    return
  }

  saving.value = true
  try {
    if (editingId.value === null) {
      await createTransportSchedule(payload)
    } else {
      await updateTransportSchedule(editingId.value, payload)
    }
    showEditor.value = false
    showNotice(editingId.value === null ? '班次已新增' : '班次已更新')
    await loadOptions()
    await load()
  } catch (error) {
    formError.value = friendlyError(error)
  } finally {
    saving.value = false
  }
}

async function remove(id: number): Promise<void> {
  try {
    await deleteTransportSchedule(id)
    showNotice('班次已删除')
    await load()
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

onMounted(async () => {
  await loadOptions()
  await load()
})
</script>

<template>
  <section class="transport-page panel">
    <div class="page-head">
      <div>
        <div class="section-title">TRANSPORT QUERY</div>
        <h2>交通查询</h2>
      </div>
      <div class="head-right">
        <span v-if="notice" class="notice">{{ notice }}</span>
        <button type="button" class="plain-btn" @click="emit('back')">返回对话</button>
        <button type="button" class="primary-btn" @click="openCreate">新增班次</button>
      </div>
    </div>

    <div class="toolbar">
      <CitySelect
        v-model="filters.departure_city"
        :groups="options.province_options"
        empty-label="出发城市"
        placeholder="出发城市"
        class="city-select"
        @update:model-value="applyFilters"
      />

      <CitySelect
        v-model="filters.arrival_city"
        :groups="options.province_options"
        empty-label="到达城市"
        placeholder="到达城市"
        class="city-select"
        @update:model-value="applyFilters"
      />

      <select v-model="filters.mode" class="filter-select" @change="applyFilters">
        <option value="">交通方式</option>
        <option v-for="mode in options.modes" :key="mode" :value="mode">{{ mode }}</option>
      </select>

      <select v-model="filters.date" class="filter-select date-select" @change="applyFilters">
        <option value="">全部日期</option>
        <option v-for="item in options.dates" :key="item.value" :value="item.value">
          {{ item.label }}
        </option>
      </select>

      <div class="search-box">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <circle cx="11" cy="11" r="6.5" />
          <path d="M16 16l4 4" stroke-linecap="round" />
        </svg>
        <input
          v-model="filters.schedule_no"
          type="text"
          maxlength="24"
          placeholder="班次号，如 G1023"
          @keydown.enter="applyFilters"
        />
      </div>

      <button type="button" class="plain-btn search-btn" @click="applyFilters">查询</button>
      <button type="button" class="plain-btn" @click="resetFilters">重置</button>
    </div>

    <div class="source-bar">
      <span class="source-dot" />
      <strong>数据来源：{{ options.source || '本地班次库' }}</strong>
      <span v-if="options.synced_at">同步时间 {{ options.synced_at }}</span>
      <span class="provider-chip">接口 {{ providerLabel }}</span>
      <span class="source-tip">当前为本地演示排班（车次号仅为示例，非 12306 实时数据）；真实班次请到 12306 官方渠道查询</span>
      <a class="official-link" href="https://www.12306.cn/" target="_blank" rel="noopener noreferrer">12306 官方查询 ↗</a>
      <button type="button" class="sync-btn" :disabled="syncing" @click="syncWeek">
        {{ syncing ? '同步中…' : '同步一周班次' }}
      </button>
    </div>

    <div class="table-wrap">
      <table class="schedule-table">
        <colgroup>
          <col style="width: 9%" />
          <col style="width: 7%" />
          <col style="width: 11%" />
          <col style="width: 8%" />
          <col style="width: 7%" />
          <col style="width: 7%" />
          <col style="width: 5%" />
          <col style="width: 15%" />
          <col style="width: 7%" />
          <col style="width: 8%" />
          <col style="width: 9%" />
          <col style="width: 7%" />
        </colgroup>
        <thead>
          <tr>
            <th>班次号</th>
            <th>方式</th>
            <th>出发城市</th>
            <th>到达城市</th>
            <th>出发</th>
            <th>到达</th>
            <th>跨天</th>
            <th>到达站/机场</th>
            <th>时长(分)</th>
            <th>票价(元)</th>
            <th>开行日期</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="loading">
            <td colspan="12" class="empty-cell">正在加载班次数据…</td>
          </tr>
          <tr v-else-if="!rows.length">
            <td colspan="12" class="empty-cell">该城市对暂无演示班次，可点击「新增班次」自行录入，或到 12306 官方渠道查询真实车次。</td>
          </tr>
          <template v-else>
            <tr v-for="item in rows" :key="item.id">
            <td class="cell-no">{{ item.schedule_no }}</td>
            <td>
              <span class="mode-tag" :class="modeClass(item.mode)">{{ item.mode }}</span>
            </td>
            <td>
              <div>{{ item.departure_city }}</div>
              <div v-if="item.departure_station" class="cell-sub">{{ item.departure_station }}</div>
            </td>
            <td>{{ item.arrival_city }}</td>
            <td class="cell-time">{{ item.departure_time }}</td>
            <td class="cell-time">{{ item.arrival_time }}</td>
            <td>
              <span class="cross-tag" :class="{ 'cross-yes': item.cross_day }">
                {{ item.cross_day ? '是' : '否' }}
              </span>
            </td>
            <td>{{ item.arrival_station || '—' }}</td>
            <td>{{ item.duration_minutes }}</td>
            <td class="cell-price">{{ formatPrice(item.price) }}</td>
            <td class="cell-weekdays">
              <span v-if="item.travel_date" class="live-date">{{ item.travel_date }}</span>
              <span v-else>{{ weekdayText(item.weekdays) }}</span>
            </td>
            <td class="cell-actions">
              <button type="button" class="row-btn edit-btn" title="编辑" @click="openEdit(item)">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M4 20h4l10-10-4-4L4 16v4z" stroke-linejoin="round" />
                  <path d="M13.5 6.5l4 4" stroke-linecap="round" />
                </svg>
              </button>
              <NPopconfirm
                positive-text="确认删除"
                negative-text="取消"
                @positive-click="remove(item.id)"
              >
                <template #trigger>
                  <button type="button" class="row-btn delete-btn" title="删除">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <path d="M5 7h14M9 7V5h6v2M7 7l1 13h8l1-13" stroke-linecap="round" stroke-linejoin="round" />
                      <path d="M10 11v6M14 11v6" stroke-linecap="round" />
                    </svg>
                  </button>
                </template>
                确认删除班次 {{ item.schedule_no }}？
              </NPopconfirm>
            </td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>

    <div class="pager">
      <div class="pager-buttons">
        <button
          type="button"
          class="page-btn"
          :disabled="page <= 1"
          @click="goPage(page - 1)"
        >
          ‹
        </button>
        <button
          v-for="(item, index) in pageButtons"
          :key="`${index}-${item}-${page}`"
          type="button"
          class="page-btn"
          :class="{ active: item === page, ellipsis: typeof item === 'string' }"
          :disabled="typeof item === 'string'"
          @click="goPage(Number(item))"
        >
          {{ item }}
        </button>
        <button
          type="button"
          class="page-btn"
          :disabled="page >= totalPages"
          @click="goPage(page + 1)"
        >
          ›
        </button>
      </div>
      <span class="pager-info">共 {{ total }} 条 · 第 {{ page }} / {{ totalPages }} 页</span>
    </div>

    <NModal v-model:show="showEditor" :mask-closable="false">
      <div class="editor-card">
        <h3>{{ editingId === null ? '新增班次' : '编辑班次' }}</h3>
        <div class="form-grid">
          <label class="form-field">
            <span>班次号</span>
            <input v-model="form.schedule_no" type="text" maxlength="24" placeholder="如 G1023" />
          </label>
          <label class="form-field">
            <span>交通方式</span>
            <select v-model="form.mode">
              <option v-for="mode in TRANSPORT_MODES" :key="mode" :value="mode">{{ mode }}</option>
            </select>
          </label>
          <label class="form-field">
            <span>出发城市</span>
            <input v-model="form.departure_city" type="text" maxlength="30" placeholder="如 北京" />
          </label>
          <label class="form-field">
            <span>到达城市</span>
            <input v-model="form.arrival_city" type="text" maxlength="30" placeholder="如 上海" />
          </label>
          <label class="form-field">
            <span>出发站/机场</span>
            <input v-model="form.departure_station" type="text" maxlength="60" placeholder="如 北京南站" />
          </label>
          <label class="form-field">
            <span>到达站/机场</span>
            <input v-model="form.arrival_station" type="text" maxlength="60" placeholder="如 上海虹桥站" />
          </label>
          <label class="form-field">
            <span>出发时间</span>
            <input v-model="form.departure_time" type="time" />
          </label>
          <label class="form-field">
            <span>到达时间</span>
            <input v-model="form.arrival_time" type="time" />
          </label>
          <label class="form-field">
            <span>总时长(分，留空自动计算)</span>
            <input v-model="form.duration_minutes" type="number" min="0" max="10080" />
          </label>
          <label class="form-field">
            <span>票价(元)</span>
            <input v-model="form.price" type="number" min="0" step="0.01" />
          </label>
        </div>
        <div class="weekday-row">
          <span class="weekday-title">开行日期（全选或不选表示每日）</span>
          <label v-for="day in WEEKDAYS" :key="day" class="weekday-check">
            <input v-model="form.weekdays" type="checkbox" :value="day" />
            {{ WEEKDAY_LABELS[day] }}
          </label>
        </div>
        <p v-if="formError" class="form-error">{{ formError }}</p>
        <div class="editor-actions">
          <button type="button" class="plain-btn" @click="showEditor = false">取消</button>
          <button type="button" class="primary-btn" :disabled="saving" @click="saveForm">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>
    </NModal>
  </section>
</template>

<style scoped>
/* NConfigProvider 会渲染一层包裹 div，这里直接用视口高度，保证表格内部滚动 */
.transport-page {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: calc(100dvh - 34px);
  margin: 16px 20px 18px;
  overflow: hidden;
  background: #fff;
}

.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  border-bottom: 1px solid var(--line);
}

.page-head h2 {
  margin: 2px 0 0;
  font-size: 18px;
  font-weight: 700;
}

.section-title {
  color: var(--brand-deep);
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.14em;
}

.head-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.notice {
  padding: 4px 10px;
  border: 1px solid var(--brand-border);
  border-radius: 8px;
  background: var(--brand-soft);
  color: var(--brand-deep);
  font-size: 11px;
}

.plain-btn,
.primary-btn {
  padding: 9px 18px;
  min-height: 38px;
  border-radius: 8px;
  border: 1px solid var(--line-strong);
  background: #fff;
  color: var(--ink-soft);
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
}

.plain-btn:hover {
  border-color: var(--brand);
  color: var(--brand-deep);
}

.primary-btn {
  border-color: var(--brand);
  background: linear-gradient(135deg, #ff9457 0%, #f2662e 100%);
  color: #fff;
}

.primary-btn:disabled,
.plain-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--line);
  background: var(--surface-soft);
}

.filter-select,
.search-box {
  height: 38px;
  border: 1px solid var(--line-strong);
  border-radius: 8px;
  background: #fff;
  color: var(--ink-soft);
  font-size: 13px;
}

.filter-select {
  min-width: 136px;
  padding: 0 28px 0 12px;
  cursor: pointer;
}

.date-select {
  min-width: 152px;
}

.search-box {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 210px;
  padding: 0 12px;
}

.search-box svg {
  width: 14px;
  height: 14px;
  flex: 0 0 14px;
  color: var(--muted);
}

.search-box input {
  width: 100%;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--ink);
  font-size: 12px;
}

.search-btn {
  border-color: var(--blue-border);
  color: var(--blue);
}

/* 固定列宽 + 左右等量留白，避免表格整体偏左、右侧空白过大 */
.table-wrap {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 0 20px;
}

.schedule-table th:first-child,
.schedule-table td:first-child {
  padding-left: 12px;
}

.schedule-table th:last-child,
.schedule-table td:last-child {
  padding-right: 12px;
}

.schedule-table {
  width: 100%;
  min-width: 1170px;
  table-layout: fixed;
  border-collapse: collapse;
  font-size: 12.5px;
}

.schedule-table th {
  position: sticky;
  top: 0;
  z-index: 2;
  padding: 11px 10px;
  background: #faf8f5;
  border-bottom: 1px solid var(--line);
  color: var(--muted);
  font-size: 11.5px;
  font-weight: 700;
  text-align: left;
  white-space: nowrap;
}

.schedule-table td {
  padding: 9px 10px;
  border-bottom: 1px solid #f3eee7;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.schedule-table tbody tr:hover td {
  background: #fffaf5;
}

.cell-no {
  font-weight: 700;
  letter-spacing: 0.02em;
}

.cell-sub {
  margin-top: 2px;
  color: var(--muted);
  font-size: 11px;
}

.cell-time {
  font-variant-numeric: tabular-nums;
}

.cell-price {
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}

.cell-weekdays {
  color: var(--ink-soft);
}

.empty-cell {
  padding: 36px 12px !important;
  color: var(--muted) !important;
  text-align: center;
}

.mode-tag {
  display: inline-block;
  min-width: 40px;
  padding: 2px 7px;
  border: 1px solid;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 700;
  text-align: center;
}

.mode-flight {
  color: #4b86c8;
  border-color: #bcd6f2;
  background: #f2f8ff;
}

.mode-highspeed {
  color: #d9603a;
  border-color: #f3c6b6;
  background: #fff3ed;
}

.mode-emu {
  color: #3f9d6d;
  border-color: #c6e7d4;
  background: #f1faf5;
}

.mode-bus {
  color: #896ac4;
  border-color: #ded0f5;
  background: #f7f3ff;
}

.cross-tag {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 5px;
  background: #f5f3f0;
  color: var(--muted);
  font-size: 11px;
}

.cross-tag.cross-yes {
  background: var(--amber-soft);
  color: var(--amber);
}

.cell-actions {
  white-space: nowrap;
}

.row-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  margin-right: 6px;
  border: 0;
  border-radius: 50%;
  color: #fff;
  vertical-align: middle;
}

.row-btn svg {
  width: 13px;
  height: 13px;
}

.row-btn:last-child {
  margin-right: 0;
}

.edit-btn {
  background: #3aa5e0;
}

.delete-btn {
  background: #f0646c;
}

.row-btn:hover {
  filter: brightness(1.08);
}

.pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px;
  border-top: 1px solid var(--line);
  background: var(--surface-soft);
}

.pager-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.page-btn {
  min-width: 28px;
  height: 28px;
  padding: 0 7px;
  border: 1px solid var(--line-strong);
  border-radius: 6px;
  background: #fff;
  color: var(--ink-soft);
  font-size: 12px;
}

.page-btn:hover:not(:disabled) {
  border-color: var(--blue);
  color: var(--blue);
}

.page-btn.active {
  border-color: #3f8ed8;
  background: #3f8ed8;
  color: #fff;
  font-weight: 700;
}

.page-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.page-btn.ellipsis {
  border-color: transparent;
  background: transparent;
}

.pager-info {
  color: var(--muted);
  font-size: 11.5px;
  white-space: nowrap;
}

.editor-card {
  width: min(720px, 92vw);
  padding: 20px 22px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  background: #fff;
  box-shadow: var(--shadow-lg);
}

.editor-card h3 {
  margin: 0 0 16px;
  font-size: 16px;
  font-weight: 700;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 16px;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}

.form-field span {
  color: var(--ink-soft);
  font-size: 11.5px;
  font-weight: 600;
}

.form-field input,
.form-field select {
  width: 100%;
  height: 32px;
  padding: 0 9px;
  border: 1px solid var(--line-strong);
  border-radius: 7px;
  outline: none;
  background: #fff;
  color: var(--ink);
  font-size: 12.5px;
}

.form-field input:focus,
.form-field select:focus {
  border-color: var(--brand);
}

.weekday-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  margin-top: 16px;
}

.weekday-title {
  width: 100%;
  color: var(--ink-soft);
  font-size: 11.5px;
  font-weight: 600;
}

.weekday-check {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--ink-soft);
  font-size: 12px;
  cursor: pointer;
}

.form-error {
  margin: 14px 0 0;
  color: #c2553f;
  font-size: 12px;
}

.editor-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 20px;
}

@media (max-width: 760px) {
  .transport-page {
    height: calc(100dvh - 30px);
    margin: 14px 14px 16px;
  }

  .form-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .toolbar {
    gap: 6px;
  }

  .filter-select {
    min-width: 100px;
  }
}

.city-select {
  width: 230px;
  min-width: 190px;
  flex: 0 0 auto;
}

.source-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 9px 20px;
  border-bottom: 1px solid var(--line);
  background: #fffdf9;
  font-size: 11px;
  color: var(--ink-soft);
}

.source-bar strong { color: var(--ink); }
.source-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--green); }
.provider-chip { padding: 2px 8px; border: 1px solid var(--blue-border); border-radius: 999px; background: var(--blue-soft); color: var(--blue); }
.source-tip { color: var(--muted); }
.sync-btn { margin-left: auto; padding: 5px 12px; border: 1px solid var(--brand); border-radius: 7px; background: #fff; color: var(--brand-deep); font-size: 11px; font-weight: 700; }
.sync-btn:hover { background: var(--brand-soft); }
.live-date { display: block; padding: 2px 6px; border-radius: 5px; background: var(--green-soft); border: 1px solid var(--green-border); color: var(--green); font-size: 11px; font-weight: 700; }

.mode-subway {
  border-color: var(--purple-border);
  background: var(--purple-soft);
  color: var(--purple);
}
.official-link { padding: 6px 11px; border: 1px solid var(--brand-border); border-radius: 8px; background: var(--brand-soft); color: var(--brand-deep); font-size: 11px; font-weight: 700; text-decoration: none; white-space: nowrap; }
.official-link:hover { border-color: var(--brand); background: #ffe6d5; }
</style>
