<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import CitySelect from '../components/CitySelect.vue'
import { ApiClientError } from '../api/http'
import { getAttractionOptions, listAttractions } from '../api/attraction'
import type { AttractionItem, AttractionOptions } from '../types/attraction'
import { attractionImage } from '../utils/attractionImage'

const emit = defineEmits<{ back: [] }>()

const options = ref<AttractionOptions>({
  cities: [],
  provinces: [],
  regions: [],
  types: [],
  popular_cities: [],
  province_options: [],
  total: 0,
})
const cityInput = ref('上海')
const activeCity = ref('上海')
const selectedType = ref('')
const items = ref<AttractionItem[]>([])
const selected = ref<AttractionItem | null>(null)
const loading = ref(false)
const matched = ref(true)
const source = ref('')
const notice = ref('')
let noticeTimer: number | undefined

const TYPE_CLASSES: Record<string, string> = {
  自然生态: 'type-nature',
  现代地标: 'type-landmark',
  商业休闲: 'type-leisure',
  历史古迹: 'type-history',
  主题游乐: 'type-theme',
  宗教文化: 'type-religion',
  文旅综合体: 'type-complex',
  文博展馆: 'type-museum',
}

function showNotice(text: string): void {
  notice.value = text
  if (noticeTimer) window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => {
    notice.value = ''
  }, 2600)
}

function typeClass(kind: string): string {
  return TYPE_CLASSES[kind] || 'type-museum'
}

function routeSteps(route: string): string[] {
  return route
    .split('→')
    .map((step) => step.trim())
    .filter(Boolean)
}

function detailImage(): string {
  return selected.value ? attractionImage(selected.value) : ''
}

/** 在线图片加载失败时回退到按类型生成的内联 SVG 插画，避免空白卡片。 */
function onImageError(event: Event, item: AttractionItem | null): void {
  const img = event.target as HTMLImageElement
  if (!item) return
  const fallback = attractionImage({ ...item, image: null })
  if (img.src !== fallback) img.src = fallback
}

const stars = computed(() => {
  const count = Math.round((selected.value?.rating ?? 0) / 20)
  return '★'.repeat(count) + '☆'.repeat(5 - count)
})

const indexWidth = computed(() => `${selected.value?.rating ?? 0}%`)

const selectedSteps = computed(() => routeSteps(selected.value?.route || ''))

/** 站间交通来自后端 route_legs：地铁段含起讫站 / 站数 / 耗时，地面段按距离给出步行、骑行或打车。 */
function transportBetween(index: number): string {
  const leg = selected.value?.route_legs?.[index]
  return leg?.text || '按景区指示牌步行前往，约 10 分钟'
}

function transportMode(index: number): string {
  return selected.value?.route_legs?.[index]?.mode || '步行'
}

function routeMeta(index: number): string {
  if (index === 0) return '起点 · 建议提前 15 分钟到达'
  if (index === selectedSteps.value.length - 1) return '终点 · 预留返程与休息时间'
  return `第 ${index + 1} 站 · 顺路游览`
}

function imageBadge(item: AttractionItem | null): string {
  if (item?.image_source === 'real') return '真实图片'
  if (item?.image_source === 'generated') return '专属代表图'
  return '景点示意图'
}

function friendlyError(error: unknown): string {
  if (error instanceof ApiClientError && error.status === 400) {
    return '景点类型不合法，请重新选择'
  }
  return error instanceof ApiClientError ? error.message : '操作失败，请稍后重试'
}

async function loadOptions(): Promise<void> {
  try {
    options.value = await getAttractionOptions()
  } catch {
    options.value = {
      cities: [], provinces: [], regions: [], types: [], popular_cities: [],
      province_options: [], total: 0,
    }
  }
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const data = await listAttractions(activeCity.value, selectedType.value || undefined)
    items.value = data.items
    activeCity.value = data.city
    matched.value = data.matched
    source.value = data.source
    if (!data.items.some((item) => item.id === selected.value?.id)) {
      selected.value = data.items[0] || null
    }
  } catch (error) {
    items.value = []
    selected.value = null
    showNotice(friendlyError(error))
  } finally {
    loading.value = false
  }
}

function applyFilters(): void {
  const city = cityInput.value.trim()
  if (!city) {
    showNotice('请输入要查询的城市')
    return
  }
  activeCity.value = city
  void load()
}

function clearAll(): void {
  cityInput.value = ''
  selectedType.value = ''
  activeCity.value = ''
  items.value = []
  selected.value = null
  source.value = ''
  matched.value = true
  showNotice('已清空查询条件')
}

function chooseType(): void {
  void load()
}

function selectItem(item: AttractionItem): void {
  selected.value = item
}

onMounted(async () => {
  await loadOptions()
  await load()
})
</script>

<template>
  <section class="attraction-page panel">
    <div class="page-head">
      <div>
        <div class="section-title">ATTRACTION ALBUM</div>
        <h2>景点卡册</h2>
      </div>
      <div class="head-right">
        <span v-if="notice" class="notice">{{ notice }}</span>
        <span class="total-note">
          覆盖 {{ options.provinces.length }} 个省级行政区 · {{ options.total }} 个景点
        </span>
        <button type="button" class="plain-btn" @click="emit('back')">返回对话</button>
      </div>
    </div>

    <div class="toolbar">
      <div class="city-box">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <circle cx="11" cy="11" r="6.5" />
          <path d="M16 16l4 4" stroke-linecap="round" />
        </svg>
        <CitySelect
          v-model="cityInput"
          :groups="options.province_options"
          placeholder="选择城市（按省首字母检索）"
          class="city-select"
        />
      </div>

      <select v-model="selectedType" class="type-select" @change="chooseType">
        <option value="">全部类型</option>
        <option v-for="kind in options.types" :key="kind" :value="kind">{{ kind }}</option>
      </select>

      <button type="button" class="primary-btn" @click="applyFilters">查询</button>
      <button type="button" class="plain-btn" @click="clearAll">清空</button>

      <span class="result-note">
        {{ activeCity || '未选择城市' }} · {{ items.length }} 个景点<span v-if="selectedType"> · {{ selectedType }}</span>
      </span>
    </div>

    <div class="content">
      <div class="grid-area">
        <div v-if="loading" class="empty-state">正在整理 {{ activeCity }} 的景点资料…</div>
        <div v-else-if="!items.length" class="empty-state">
          没有找到符合条件的景点，试试切换城市或类型
        </div>
        <div v-else class="card-grid">
          <button
            v-for="item in items"
            :key="item.id"
            type="button"
            class="attraction-card"
            :class="{ active: selected?.id === item.id }"
            @click="selectItem(item)"
          >
            <img
              :src="attractionImage(item)"
              :alt="item.name"
              @error="onImageError($event, item)"
            />
            <span class="image-badge" :class="{ real: item.image_source === 'real' }">
              {{ imageBadge(item) }}
            </span>
            <div class="card-body">
              <strong class="card-name">{{ item.name }}</strong>
              <p class="card-intro">{{ item.intro || item.detail }}</p>
              <div class="card-meta">
                <span class="type-tag" :class="typeClass(item.type)">{{ item.type }}</span>
                <span class="rating-mini">推荐 {{ item.rating }}</span>
              </div>
              <div class="score-track"><i :style="{ width: `${item.rating}%` }" /></div>
            </div>
          </button>
        </div>
      </div>

      <aside class="detail-panel">
        <div v-if="!selected" class="detail-empty">
          <strong>选一个景点看看</strong>
          <p>点击左侧任意卡片，这里会显示景点介绍、推荐游玩指数与推荐路线。</p>
        </div>
        <template v-else>
          <div class="detail-image-wrap">
            <img
              class="detail-image"
              :src="detailImage()"
              :alt="selected?.name || ''"
              @error="onImageError($event, selected)"
            />
            <span class="image-badge" :class="{ real: selected?.image_source === 'real' }">
              {{ imageBadge(selected) }}
            </span>
          </div>
          <div class="detail-body">
            <div class="detail-title">
              <h3>{{ selected?.name }}</h3>
              <span class="type-tag" :class="typeClass(selected?.type || '')">
                {{ selected?.type }}
              </span>
            </div>

            <div class="index-block">
              <div class="index-head">
                <span>推荐游玩指数</span>
                <strong>{{ selected?.rating }} / 100</strong>
              </div>
              <div class="index-bar"><i :style="{ width: indexWidth }" /></div>
              <span class="index-stars">{{ stars }}</span>
            </div>

            <section class="detail-section">
              <h4>景点介绍</h4>
              <p class="detail-text">{{ selected?.detail || selected?.intro }}</p>
            </section>

            <section class="detail-section">
              <h4>看点亮点</h4>
              <div class="highlight-row">
                <span
                  v-for="(point, index) in selected?.highlights || []"
                  :key="`hl-${index}`"
                  class="highlight-chip"
                >
                  {{ point }}
                </span>
              </div>
            </section>

            <section class="detail-section">
              <h4>推荐游玩路线</h4>
              <div class="route-vertical">
                <template v-for="(step, index) in selectedSteps" :key="`rv-${index}`">
                  <div class="rv-row">
                    <span
                      class="rv-marker"
                      :class="{ start: index === 0, end: index === selectedSteps.length - 1 }"
                    >{{ index + 1 }}</span>
                    <div class="rv-body">
                      <strong>{{ step }}</strong>
                      <span>{{ routeMeta(index) }}</span>
                    </div>
                  </div>
                  <div v-if="index < selectedSteps.length - 1" class="rv-link">
                    <span class="rv-arrow">↓</span>
                    <span class="rv-mode">{{ transportMode(index) }}</span>
                    <span class="rv-transport">{{ transportBetween(index) }}</span>
                  </div>
                </template>
              </div>
              <p class="route-summary">
                共 {{ selectedSteps.length }} 站 · 站点间已标注建议交通方式与耗时 · 建议时长 {{ selected?.hours || '半天' }} · {{ selected?.best_time || '以当日天气为准' }}
              </p>
              <p class="route-note">
                站间数据优先来自高德路径规划与在线地铁站点（配置 AMAP_WEB_API_KEY 后自动启用）；未联网时按常规速度估算，实际换乘、票价与步行路线请以地图 App 或景区公告为准。
              </p>
            </section>

            <section class="detail-section">
              <h4>行前提示</h4>
              <ul class="tips-list">
                <li v-for="(tip, index) in selected?.tips || []" :key="`tip-${index}`">
                  {{ tip }}
                </li>
              </ul>
            </section>

            <div class="detail-facts">
              <span>建议时长：{{ selected?.hours || '—' }}</span>
              <span>最佳时段：{{ selected?.best_time || '—' }}</span>
            </div>
            <p v-if="!matched" class="source-warn">
              当前为通用建议，建议以当地文旅官方信息核实后再安排行程。
            </p>
            <p class="source-note">数据来源：{{ source }}</p>
          </div>
        </template>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.attraction-page {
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
  gap: 10px;
}

.notice {
  padding: 4px 10px;
  border: 1px solid var(--brand-border);
  border-radius: 8px;
  background: var(--brand-soft);
  color: var(--brand-deep);
  font-size: 11px;
}

.total-note {
  color: var(--muted);
  font-size: 11px;
}

.plain-btn,
.primary-btn {
  padding: 9px 18px;
  min-height: 38px;
  border: 1px solid var(--line-strong);
  border-radius: 8px;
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

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--line);
  background: var(--surface-soft);
}

.city-box {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 38px;
  min-width: 220px;
  padding: 0 12px;
  border: 1px solid var(--line-strong);
  border-radius: 8px;
  background: #fff;
}

.city-box svg {
  width: 15px;
  height: 15px;
  flex: 0 0 15px;
  color: var(--muted);
}

.city-box input {
  width: 100%;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--ink);
  font-size: 13px;
}

.type-select {
  height: 38px;
  min-width: 150px;
  padding: 0 28px 0 12px;
  border: 1px solid var(--line-strong);
  border-radius: 8px;
  background: #fff;
  color: var(--ink-soft);
  font-size: 13px;
  cursor: pointer;
}

.result-note {
  margin-left: auto;
  color: var(--muted);
  font-size: 11.5px;
  white-space: nowrap;
}

.content {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 330px;
  gap: 14px;
  flex: 1;
  min-height: 0;
  padding: 14px 20px 18px;
  background: #fffdfa;
}

.grid-area {
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  padding-right: 4px;
}

/* 每行固定 4 张卡片 */
.card-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.attraction-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 12px;
  overflow: hidden;
  background: #fff;
  text-align: left;
  box-shadow: var(--shadow-sm);
  transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
}

.attraction-card:hover {
  transform: translateY(-2px);
  border-color: var(--brand-border);
  box-shadow: var(--shadow-lg);
}

.attraction-card.active {
  border-color: var(--brand);
  box-shadow: 0 0 0 2px var(--brand-soft), var(--shadow-lg);
}

.attraction-card img {
  width: 100%;
  height: 118px;
  object-fit: cover;
  display: block;
}

.card-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 11px 12px;
}

.card-name {
  font-size: 13px;
  line-height: 1.45;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.rating-mini {
  color: var(--brand-deep);
  font-size: 10.5px;
  font-weight: 700;
  white-space: nowrap;
}

.type-tag {
  display: inline-block;
  padding: 2px 7px;
  border: 1px solid;
  border-radius: 5px;
  font-size: 10.5px;
  font-weight: 700;
  white-space: nowrap;
}

.type-nature { color: #3f9d6d; border-color: #c6e7d4; background: #f1faf5; }
.type-landmark { color: #4b86c8; border-color: #bcd6f2; background: #f2f8ff; }
.type-leisure { color: #d9603a; border-color: #f3c6b6; background: #fff3ed; }
.type-history { color: #a3752f; border-color: #e8d3a8; background: #fdf7e7; }
.type-theme { color: #896ac4; border-color: #ded0f5; background: #f7f3ff; }
.type-religion { color: #b06a4a; border-color: #eacdbc; background: #fdf4ee; }
.type-complex { color: #c15d67; border-color: #f2ccd0; background: #fff2f3; }
.type-museum { color: #4d6699; border-color: #ccd7ee; background: #f3f6fd; }

.empty-state {
  padding: 40px 12px;
  color: var(--muted);
  font-size: 13px;
  text-align: center;
}

.detail-panel {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
  box-shadow: var(--shadow-sm);
}

.detail-empty {
  margin: auto;
  padding: 24px;
  text-align: center;
}

.detail-empty strong {
  color: var(--brand-deep);
  font-size: 14px;
}

.detail-empty p {
  margin: 8px 0 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
}

.detail-image {
  width: 100%;
  height: 168px;
  object-fit: cover;
  display: block;
  border-radius: 12px 12px 0 0;
}

.detail-body {
  padding: 14px 16px 18px;
}

.detail-title {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.detail-title h3 {
  margin: 0;
  font-size: 17px;
  line-height: 1.4;
}

.index-block {
  margin: 14px 0 16px;
  padding: 11px 12px;
  border: 1px solid var(--brand-border);
  border-radius: 10px;
  background: var(--brand-soft);
}

.index-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
}

.index-head strong {
  color: var(--brand-deep);
  font-size: 14px;
}

.index-bar {
  height: 7px;
  margin: 9px 0 6px;
  border-radius: 999px;
  background: #fff;
  overflow: hidden;
}

.index-bar i {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #ffb072, #f2662e);
}

.index-stars {
  color: var(--brand-deep);
  font-size: 13px;
  letter-spacing: 2px;
}

.detail-section {
  margin-top: 14px;
}

.detail-section h4 {
  margin: 0 0 6px;
  color: var(--ink-soft);
  font-size: 12px;
  font-weight: 700;
}

.detail-section p {
  margin: 0;
  color: var(--ink-soft);
  font-size: 12.5px;
  line-height: 1.75;
}

.detail-text {
  white-space: pre-line;
}

.highlight-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.highlight-chip {
  padding: 4px 9px;
  border: 1px solid var(--green-border);
  border-radius: 7px;
  background: var(--green-soft);
  color: var(--green);
  font-size: 11px;
  font-weight: 600;
}

/* 箭头串联的游玩路线，节点自动换行 */
.route-flow {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.route-node {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  padding: 5px 9px;
  border: 1px solid var(--brand-border);
  border-radius: 8px;
  background: #fff8f2;
  color: var(--ink-soft);
  font-size: 11.5px;
  line-height: 1.45;
}

.route-node b {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 17px;
  height: 17px;
  border-radius: 50%;
  background: var(--brand);
  color: #fff;
  font-size: 10px;
}

.route-arrow {
  color: var(--brand-deep);
  font-size: 14px;
  font-weight: 800;
}

.tips-list {
  margin: 0;
  padding-left: 17px;
  color: var(--ink-soft);
  font-size: 11.5px;
  line-height: 1.75;
}

.detail-facts {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 16px;
}

.detail-facts span {
  padding: 4px 9px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--surface-soft);
  color: var(--ink-soft);
  font-size: 11px;
}

.source-warn {
  margin: 12px 0 0;
  color: var(--amber);
  font-size: 11px;
  line-height: 1.6;
}

.source-note {
  margin: 12px 0 0;
  color: var(--muted);
  font-size: 10.5px;
}

@media (max-width: 1280px) {
  .card-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .content {
    grid-template-columns: minmax(0, 1fr) 300px;
  }
}

@media (max-width: 980px) {
  .content {
    grid-template-columns: minmax(0, 1fr);
    overflow-y: auto;
  }

  .grid-area {
    overflow: visible;
  }

  .detail-panel {
    max-height: 520px;
  }
}

@media (max-width: 760px) {
  .attraction-page {
    height: calc(100dvh - 30px);
    margin: 14px 14px 16px;
  }

  .card-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .toolbar,
  .content {
    padding-left: 12px;
    padding-right: 12px;
  }

  .result-note,
  .total-note {
    display: none;
  }
}

.city-box { min-width: 260px; padding-right: 4px; }
.city-select { flex: 1; min-width: 0; }

.attraction-card { position: relative; }
.image-badge {
  position: absolute;
  top: 8px;
  right: 8px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.94);
  border: 1px solid var(--brand-border);
  color: var(--brand-deep);
  font-size: 10px;
  font-weight: 700;
  box-shadow: var(--shadow-sm);
}
.image-badge.real { border-color: var(--green-border); color: var(--green); }
.detail-image-wrap { position: relative; }

.route-timeline { margin-top: 6px; }
.route-step { display: flex; gap: 10px; min-height: 52px; }
.step-rail { display: flex; flex-direction: column; align-items: center; flex: 0 0 24px; }
.step-index {
  display: inline-flex; align-items: center; justify-content: center;
  width: 22px; height: 22px; border-radius: 50%;
  border: 1px solid var(--brand-border); background: var(--brand-soft);
  color: var(--brand-deep); font-size: 11px; font-weight: 800;
}
.step-index.first { background: var(--brand); border-color: var(--brand); color: #fff; }
.step-index.last { background: var(--green-soft); border-color: var(--green-border); color: var(--green); }
.step-line { flex: 1; width: 1px; min-height: 20px; background: linear-gradient(180deg, var(--brand-border), var(--line)); }
.step-body { display: flex; flex-direction: column; gap: 3px; padding-bottom: 10px; }
.step-body strong { color: var(--ink); font-size: 12px; }
.step-meta { color: var(--muted); font-size: 10.5px; }
.route-summary {
  margin: 6px 0 0; padding: 7px 10px; border-radius: 8px;
  background: var(--surface-soft); border: 1px dashed var(--line-strong);
  color: var(--ink-soft); font-size: 11px;
}

.card-intro {
  margin: 4px 0 8px;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.score-track { height: 3px; margin-top: 8px; border-radius: 999px; background: var(--surface-soft); overflow: hidden; }
.score-track i { display: block; height: 100%; border-radius: 999px; background: linear-gradient(90deg, #ffb37c, var(--brand)); }

.route-svg-wrap {
  margin-top: 8px;
  padding: 6px 4px;
  border: 1px dashed var(--brand-border);
  border-radius: 12px;
  background: linear-gradient(180deg, #fffdf9, #fff);
  overflow-x: auto;
}
.route-svg { display: block; width: 100%; min-width: 420px; }
.route-dash { fill: none; stroke: var(--brand); stroke-width: 2; stroke-dasharray: 7 6; stroke-linecap: round; }
.route-map-node circle { fill: #fff; stroke: var(--brand); stroke-width: 2; }
.route-map-node circle.start { fill: var(--brand); }
.route-map-node circle.end { fill: var(--green-soft); stroke: var(--green); }
.route-num { fill: #fff; font-size: 12px; font-weight: 800; text-anchor: middle; }
.route-map-node circle.start + .route-num { fill: #fff; }
.route-map-node circle:not(.start) + .route-num { fill: var(--brand-deep); }
.route-map-node circle.end + .route-num { fill: var(--green); }
.route-name { fill: var(--ink); font-size: 12px; font-weight: 700; }
.route-meta { fill: var(--muted); font-size: 10px; }

/* 竖向路线：全部站点直接可见，无横向滚动，站间标注交通方式 */
.route-vertical { margin-top: 6px; }
.rv-row { display: flex; align-items: flex-start; gap: 10px; }
.rv-marker {
  flex: 0 0 26px; width: 26px; height: 26px; border-radius: 50%;
  display: inline-flex; align-items: center; justify-content: center;
  border: 2px solid var(--brand); background: #fff; color: var(--brand-deep);
  font-size: 12px; font-weight: 800;
}
.rv-marker.start { background: var(--brand); color: #fff; }
.rv-marker.end { border-color: var(--green); background: var(--green-soft); color: var(--green); }
.rv-body { display: flex; flex-direction: column; gap: 2px; padding: 1px 0 2px; }
.rv-body strong { color: var(--ink); font-size: 12px; }
.rv-body span { color: var(--muted); font-size: 11px; }
.rv-link {
  display: flex; align-items: flex-start; gap: 8px; min-height: 38px;
  margin-left: 12px; padding: 7px 0 7px 14px; border-left: 2px dashed var(--brand-border);
}
.rv-arrow { color: var(--brand-deep); font-size: 14px; font-weight: 800; line-height: 20px; }
.rv-transport {
  flex: 1; min-width: 0; white-space: normal; line-height: 1.55;
  padding: 4px 10px; border-radius: 12px;
  border: 1px solid var(--blue-border); background: var(--blue-soft);
  color: var(--blue); font-size: 11px;
}
.rv-mode { flex: 0 0 auto; margin-top: 2px; padding: 2px 7px; border-radius: 999px; border: 1px solid var(--blue-border); background: var(--blue-soft); color: var(--blue); font-size: 10px; font-weight: 700; }
.route-note { margin: 8px 0 0; color: var(--muted); font-size: 11px; line-height: 1.7; }
</style>