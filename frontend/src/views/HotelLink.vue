<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import CitySelect from '../components/CitySelect.vue'
import { ApiClientError } from '../api/http'
import { getHotelOptions, listHotels } from '../api/life'
import type { HotelItem, HotelOptions } from '../types/life'
import { hotelImage } from '../utils/lifeImage'

const emit = defineEmits<{ back: [] }>()

const options = ref<HotelOptions>({
  cities: [],
  popular_cities: [],
  attractions: [],
  province_options: [],
  total: 0,
})
const cityInput = ref('上海')
const activeCity = ref('上海')
const attraction = ref('')
const items = ref<HotelItem[]>([])
const selected = ref<HotelItem | null>(null)
const loading = ref(false)
const matched = ref(true)
const source = ref('')
const notice = ref('')
let noticeTimer: number | undefined

function showNotice(text: string): void {
  notice.value = text
  if (noticeTimer) window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => {
    notice.value = ''
  }, 2600)
}

const stars = computed(() => '★'.repeat(selected.value?.star ?? 0) + '☆'.repeat(5 - (selected.value?.star ?? 0)))
const indexWidth = computed(() => `${selected.value?.rating ?? 0}%`)

function friendlyError(error: unknown): string {
  return error instanceof ApiClientError ? error.message : '操作失败，请稍后重试'
}

function onImageError(event: Event, item: HotelItem): void {
  const img = event.target as HTMLImageElement
  const fallback = hotelImage({ ...item, image: null })
  if (img.src !== fallback) img.src = fallback
}

async function loadOptions(city: string): Promise<void> {
  try {
    options.value = await getHotelOptions(city)
  } catch {
    options.value = { cities: [], popular_cities: [], attractions: [], province_options: [], total: 0 }
  }
}

async function load(): Promise<void> {
  if (!activeCity.value) return
  loading.value = true
  try {
    const data = await listHotels(activeCity.value, attraction.value)
    items.value = data.items
    activeCity.value = data.city
    attraction.value = data.attraction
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

/** 切换城市后刷新该城市可筛选的景点（与景点卡册一致），再拉取酒店。 */
async function onCityChange(): Promise<void> {
  await loadOptions(cityInput.value)
  attraction.value = options.value.attractions[0] || ''
  activeCity.value = cityInput.value
  await load()
}

function applyFilters(): void {
  if (!cityInput.value.trim()) {
    showNotice('请选择要查询的城市')
    return
  }
  activeCity.value = cityInput.value.trim()
  void load()
}

function clearAll(): void {
  cityInput.value = ''
  activeCity.value = ''
  attraction.value = ''
  options.value.attractions = []
  items.value = []
  selected.value = null
  source.value = ''
  matched.value = true
  showNotice('已清空查询条件')
}

function pickPopular(city: string): void {
  cityInput.value = city
  void onCityChange()
}

function selectItem(item: HotelItem): void {
  selected.value = item
}

watch(attraction, () => {
  if (activeCity.value) void load()
})

onMounted(async () => {
  await loadOptions(cityInput.value)
  attraction.value = options.value.attractions[0] || ''
  await load()
})
</script>

<template>
  <section class="hotel-page panel">
    <div class="page-head">
      <div>
        <div class="section-title">HOTEL LINK</div>
        <h2>酒店Link</h2>
      </div>
      <div class="head-right">
        <span v-if="notice" class="notice">{{ notice }}</span>
        <span class="total-note">按景点推荐附近酒店 · 距离 / 交通为参考值</span>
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
          @update:model-value="onCityChange"
        />
      </div>

      <select v-model="attraction" class="attraction-select" :disabled="!options.attractions.length">
        <option value="">选择景点</option>
        <option v-for="name in options.attractions" :key="name" :value="name">{{ name }}</option>
      </select>

      <button type="button" class="primary-btn" @click="applyFilters">查询</button>
      <button type="button" class="plain-btn" @click="clearAll">清空</button>
      <span class="result-note">
        {{ activeCity || '未选择城市' }}<template v-if="attraction"> · {{ attraction }}</template> · {{ items.length }} 家酒店
      </span>
    </div>

    <div class="popular-bar">
      <span class="popular-label">热门城市</span>
      <button
        v-for="city in options.popular_cities"
        :key="city"
        type="button"
        class="popular-chip"
        :class="{ active: city === activeCity }"
        @click="pickPopular(city)"
      >{{ city }}</button>
    </div>

    <div class="content">
      <div class="grid-area">
        <div v-if="loading" class="empty-state">正在查找 {{ activeCity }} 附近酒店…</div>
        <div v-else-if="!items.length" class="empty-state">
          {{ matched ? '没有找到符合条件的酒店' : '暂未收录该城市酒店，试试切换热门城市' }}
        </div>
        <div v-else class="card-grid">
          <button
            v-for="item in items"
            :key="item.id"
            type="button"
            class="hotel-card"
            :class="{ active: selected?.id === item.id }"
            @click="selectItem(item)"
          >
            <img :src="hotelImage(item)" :alt="item.name" @error="onImageError($event, item)" />
            <div class="card-body">
              <strong class="card-name">{{ item.name }}</strong>
              <div class="star-row"><span class="star-text">{{ '★'.repeat(item.star) }}</span><span class="price-level">{{ item.price_level }}</span></div>
              <div class="card-meta">
                <span class="dist-tag">{{ item.distance_km }} km</span>
                <span class="transport-tag">{{ item.transport }}</span>
                <span class="rating-mini">推荐 {{ item.rating }}</span>
              </div>
              <div class="score-track"><i :style="{ width: `${item.rating}%` }" /></div>
            </div>
          </button>
        </div>
      </div>

      <aside class="detail-panel">
        <div v-if="!selected" class="detail-empty">
          <strong>选一家酒店看看</strong>
          <p>点击左侧任意卡片，这里会显示酒店星级、推荐指数、与景点距离及推荐交通。</p>
        </div>
        <template v-else>
          <div class="detail-image-wrap">
            <img class="detail-image" :src="hotelImage(selected)" :alt="selected.name" @error="onImageError($event, selected)" />
          </div>
          <div class="detail-body">
            <div class="detail-title">
              <h3>{{ selected.name }}</h3>
              <span class="price-level">{{ selected.price_level }}</span>
            </div>
            <div class="star-line">{{ stars }} · {{ selected.star }} 星级</div>

            <div class="index-block">
              <div class="index-head">
                <span>推荐指数</span>
                <strong>{{ selected.rating }} / 100</strong>
              </div>
              <div class="index-bar"><i :style="{ width: indexWidth }" /></div>
            </div>

            <section class="detail-section">
              <h4>酒店介绍</h4>
              <p class="detail-text">{{ selected.intro }}</p>
            </section>

            <section class="detail-section">
              <h4>到景点</h4>
              <div class="route-box">
                <div class="route-row"><span>目标景点</span><strong>{{ selected.attraction || '—' }}</strong></div>
                <div class="route-row"><span>直线距离</span><strong>{{ selected.distance_km }} 公里</strong></div>
                <div class="route-row"><span>推荐交通</span><strong>{{ selected.transport }}</strong></div>
                <p class="route-detail">{{ selected.transport_detail }}</p>
              </div>
            </section>
          </div>
        </template>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.hotel-page { display: flex; flex-direction: column; gap: 14px; height: 100%; padding: 18px 20px; overflow: hidden; }
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; }
.section-title { color: var(--brand-deep); font-size: 11px; font-weight: 800; letter-spacing: 0.18em; }
.page-head h2 { margin: 3px 0 0; font-size: 22px; font-weight: 800; color: var(--ink); }
.head-right { display: flex; align-items: center; gap: 10px; }
.total-note { color: var(--muted); font-size: 12px; }
.notice { padding: 4px 10px; border-radius: 999px; background: var(--brand-soft); color: var(--brand-deep); font-size: 12px; }

.toolbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.city-box { display: flex; align-items: center; gap: 8px; width: 220px; padding: 0 10px; border: 1px solid var(--line-strong); border-radius: 8px; background: #fff; }
.city-box > svg { width: 16px; height: 16px; color: var(--muted); flex: 0 0 auto; }
.city-box .city-select { border: 0; }
.city-box :deep(.city-trigger) { border: 0; box-shadow: none; padding: 0 6px 0 0; }
.attraction-select { height: 38px; min-width: 180px; padding: 0 10px; border: 1px solid var(--line-strong); border-radius: 8px; background: #fff; color: var(--ink); font-size: 13px; }
.primary-btn { height: 38px; padding: 0 20px; border: 0; border-radius: 8px; background: linear-gradient(100deg, var(--brand-deep), var(--brand)); color: #fff; font-size: 13px; font-weight: 700; cursor: pointer; }
.plain-btn { height: 38px; padding: 0 16px; border: 1px solid var(--line-strong); border-radius: 8px; background: #fff; color: var(--ink); font-size: 13px; cursor: pointer; }
.plain-btn:hover { border-color: var(--brand-border); color: var(--brand-deep); }
.result-note { margin-left: auto; color: var(--muted); font-size: 12px; }

.popular-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.popular-label { color: var(--muted); font-size: 12px; }
.popular-chip { padding: 4px 12px; border: 1px solid var(--line-strong); border-radius: 999px; background: #fff; color: var(--ink); font-size: 12px; cursor: pointer; }
.popular-chip.active { border-color: var(--brand); background: var(--brand-soft); color: var(--brand-deep); font-weight: 700; }

.content { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 16px; flex: 1; min-height: 0; }
.grid-area { overflow-y: auto; padding-right: 4px; }
.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 14px; }
.empty-state { padding: 60px 20px; text-align: center; color: var(--muted); font-size: 13px; }

.hotel-card { display: flex; flex-direction: column; border: 1px solid var(--line); border-radius: 12px; background: #fff; overflow: hidden; cursor: pointer; text-align: left; transition: border-color 0.16s, box-shadow 0.16s, transform 0.16s; }
.hotel-card:hover { transform: translateY(-2px); box-shadow: 0 10px 24px rgba(94, 68, 42, 0.12); }
.hotel-card.active { border-color: var(--brand); box-shadow: 0 0 0 3px var(--brand-soft); }
.hotel-card img { width: 100%; height: 130px; object-fit: cover; background: var(--surface-soft); }
.card-body { display: flex; flex-direction: column; gap: 7px; padding: 11px 12px 13px; }
.card-name { font-size: 14px; font-weight: 800; color: var(--ink); }
.star-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.star-text { color: #d99a2b; font-size: 13px; letter-spacing: 1px; }
.price-level { padding: 1px 8px; border-radius: 999px; background: var(--surface-soft); color: var(--muted); font-size: 11px; }
.card-meta { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.dist-tag { padding: 1px 8px; border-radius: 6px; background: #e8f1ec; color: #2f7355; font-size: 11px; font-weight: 700; }
.transport-tag { padding: 1px 8px; border-radius: 6px; background: #e9eef7; color: #3f6fa8; font-size: 11px; font-weight: 700; }
.rating-mini { margin-left: auto; color: var(--brand-deep); font-size: 12px; font-weight: 700; }
.score-track { height: 5px; border-radius: 999px; background: var(--surface-soft); overflow: hidden; }
.score-track i { display: block; height: 100%; border-radius: 999px; background: linear-gradient(90deg, var(--brand), #ffab74); }

.detail-panel { display: flex; flex-direction: column; border: 1px solid var(--line); border-radius: 12px; background: #fff; overflow: hidden; }
.detail-empty { display: flex; flex-direction: column; gap: 8px; align-items: center; justify-content: center; height: 100%; color: var(--muted); padding: 30px; text-align: center; }
.detail-empty strong { color: var(--ink); font-size: 15px; }
.detail-image-wrap { position: relative; flex: 0 0 auto; }
.detail-image { width: 100%; height: 180px; object-fit: cover; background: var(--surface-soft); }
.detail-body { flex: 1; overflow-y: auto; padding: 14px 16px 18px; }
.detail-title { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.detail-title h3 { margin: 0; font-size: 17px; font-weight: 800; color: var(--ink); }
.star-line { margin-top: 4px; color: #d99a2b; font-size: 13px; }
.index-block { margin: 12px 0 4px; }
.index-head { display: flex; justify-content: space-between; color: var(--muted); font-size: 12px; }
.index-head strong { color: var(--brand-deep); }
.index-bar { margin-top: 6px; height: 7px; border-radius: 999px; background: var(--surface-soft); overflow: hidden; }
.index-bar i { display: block; height: 100%; border-radius: 999px; background: linear-gradient(90deg, var(--brand), #ffab74); }
.detail-section { margin-top: 14px; }
.detail-section h4 { margin: 0 0 6px; font-size: 13px; font-weight: 800; color: var(--ink); }
.detail-text { margin: 0; color: #57504a; font-size: 12.5px; line-height: 1.7; }
.route-box { padding: 10px 12px; border-radius: 10px; background: var(--surface-soft); }
.route-row { display: flex; justify-content: space-between; gap: 10px; padding: 3px 0; color: var(--muted); font-size: 12.5px; }
.route-row strong { color: var(--ink); }
.route-detail { margin: 6px 0 0; color: #57504a; font-size: 12px; line-height: 1.6; }

@media (max-width: 1120px) {
  .content { grid-template-columns: 1fr; }
  .detail-panel { max-height: 420px; }
}
</style>
