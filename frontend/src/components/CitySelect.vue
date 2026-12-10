<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import type { ProvinceGroup } from '../types/admin'

/**
 * 省分组城市下拉：字母索引只对应省 / 直辖市 / 港澳台的首字母（安徽=A、上海=S），
 * 组内先列省份、省份下挂该省全部城市，且省会 / 首府排在省内第一位，便于按字母筛选。
 */
const props = withDefaults(
  defineProps<{
    modelValue: string
    groups: ProvinceGroup[]
    placeholder?: string
    emptyLabel?: string
  }>(),
  { placeholder: '选择城市', emptyLabel: '' },
)

const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('')
const root = ref<HTMLElement | null>(null)
const listRef = ref<HTMLElement | null>(null)
const open = ref(false)
const keyword = ref('')

interface CityRow {
  value: string
  label: string
  isCapital: boolean
}
interface ProvinceRow {
  province: string
  type: string
  cities: CityRow[]
}
interface LetterGroup {
  letter: string
  provinces: ProvinceRow[]
  cityCount: number
}

/** 全量省-市结构（省会已由后端排在首位）。 */
const allGroups = computed<LetterGroup[]>(() =>
  props.groups.map((group) => ({
    letter: group.initial,
    provinces: group.provinces.map((province) => ({
      province: province.province,
      type: province.type,
      cities: province.cities.map((city) => ({
        value: city.value,
        label: city.label || city.value,
        isCapital: !!city.is_capital,
      })),
    })),
    cityCount: group.city_count,
  })),
)

const filtered = computed<LetterGroup[]>(() => {
  const key = keyword.value.trim().toLowerCase()
  if (!key) return allGroups.value
  const result: LetterGroup[] = []
  for (const group of allGroups.value) {
    const provinces: ProvinceRow[] = []
    for (const province of group.provinces) {
      const provinceHit =
        province.province.toLowerCase().includes(key) ||
        province.province.includes(keyword.value.trim())
      const cities = provinceHit
        ? province.cities
        : province.cities.filter(
            (city) =>
              city.label.toLowerCase().includes(key) ||
              city.value.toLowerCase().includes(key),
          )
      if (cities.length) provinces.push({ ...province, cities })
    }
    if (provinces.length) {
      result.push({
        letter: group.letter,
        provinces,
        cityCount: provinces.reduce((sum, p) => sum + p.cities.length, 0),
      })
    }
  }
  return result
})

const totalCities = computed(() =>
  filtered.value.reduce((sum, group) => sum + group.cityCount, 0),
)

const availableLetters = computed(() => new Set(filtered.value.map((g) => g.letter)))

const currentLabel = computed(() => {
  if (!props.modelValue) return ''
  for (const group of allGroups.value) {
    for (const province of group.provinces) {
      const hit = province.cities.find((city) => city.value === props.modelValue)
      if (hit) return hit.label
    }
  }
  return props.modelValue
})

function jumpTo(letter: string): void {
  if (!availableLetters.value.has(letter)) return
  const container = listRef.value
  const target = container?.querySelector<HTMLElement>(`[data-letter="${letter}"]`)
  if (container && target) {
    const top =
      target.getBoundingClientRect().top -
      container.getBoundingClientRect().top +
      container.scrollTop
    container.scrollTo({ top, behavior: 'smooth' })
  }
}

function choose(value: string): void {
  emit('update:modelValue', value)
  open.value = false
  keyword.value = ''
}

function toggle(): void {
  open.value = !open.value
  if (open.value) {
    keyword.value = ''
    void nextTick(() => {
      if (listRef.value) listRef.value.scrollTop = 0
    })
  }
}

function onDocumentClick(event: MouseEvent): void {
  if (root.value && !root.value.contains(event.target as Node)) open.value = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') open.value = false
}

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
  document.addEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
  document.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div ref="root" class="city-select" :class="{ open }">
    <button type="button" class="city-trigger" @click.stop="toggle">
      <span :class="{ 'is-placeholder': !modelValue }">{{ currentLabel || placeholder }}</span>
      <svg class="city-caret" viewBox="0 0 16 16" aria-hidden="true">
        <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
      </svg>
    </button>

    <div v-if="open" class="city-dropdown" @click.stop>
      <div class="city-search">
        <svg viewBox="0 0 16 16" class="city-search-icon" aria-hidden="true">
          <circle cx="7" cy="7" r="4.5" fill="none" stroke="currentColor" stroke-width="1.5" />
          <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
        <input v-model="keyword" placeholder="输入省 / 城市名快速检索" />
        <button v-if="keyword" type="button" class="city-search-clear" @click="keyword = ''">×</button>
      </div>

      <div class="city-dropdown-body">
        <div class="letter-rail">
          <button
            v-for="letter in LETTERS"
            :key="letter"
            type="button"
            class="letter-btn"
            :class="{ disabled: !availableLetters.has(letter) }"
            :disabled="!availableLetters.has(letter)"
            @click="jumpTo(letter)"
          >{{ letter }}</button>
        </div>

        <div ref="listRef" class="city-list">
          <button v-if="emptyLabel" type="button" class="city-empty" @click="choose('')">
            {{ emptyLabel }}
          </button>
          <div
            v-for="group in filtered"
            :key="group.letter"
            :data-letter="group.letter"
            class="city-group"
          >
            <div class="city-group-title">{{ group.letter }}</div>
            <div v-for="province in group.provinces" :key="province.province" class="province-block">
              <div class="province-head">
                <span class="province-name">{{ province.province }}</span>
                <span class="province-type">{{ province.type }}</span>
              </div>
              <button
                v-for="city in province.cities"
                :key="city.value"
                type="button"
                class="city-option"
                :class="{ selected: city.value === modelValue }"
                @click="choose(city.value)"
              >
                <span class="city-label">
                  {{ city.label }}
                  <em v-if="city.isCapital" class="capital-tag">省会</em>
                </span>
                <span v-if="city.value === modelValue" class="city-check">✓</span>
              </button>
            </div>
          </div>
          <div v-if="!filtered.length && !emptyLabel" class="city-no-result">没有匹配的城市</div>
        </div>
      </div>

      <div class="city-foot">共 {{ totalCities }} 个城市 · 按省首字母排序 · 省会居首</div>
    </div>
  </div>
</template>

<style scoped>
.city-select { position: relative; width: 100%; min-width: 0; }
.city-trigger {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  width: 100%; height: 38px; padding: 0 10px 0 12px;
  border: 1px solid var(--line-strong); border-radius: 8px;
  background: #fff; color: var(--ink); font-size: 13px; text-align: left;
  transition: border-color 0.16s, box-shadow 0.16s;
}
.city-trigger:hover { border-color: var(--brand-border); }
.city-select.open .city-trigger { border-color: var(--brand); box-shadow: 0 0 0 3px var(--brand-soft); }
.city-trigger > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.is-placeholder { color: var(--muted); }
.city-caret { width: 14px; height: 14px; flex: 0 0 auto; color: var(--muted); transition: transform 0.16s; }
.city-select.open .city-caret { transform: rotate(180deg); color: var(--brand); }

.city-dropdown {
  position: absolute; top: calc(100% + 6px); left: 0; z-index: 120;
  width: max(100%, 340px); max-width: calc(100vw - 32px); overflow: hidden;
  border: 1px solid var(--line-strong); border-radius: 12px;
  background: #fff; box-shadow: 0 16px 40px rgba(94, 68, 42, 0.16);
  animation: city-pop 0.16s ease-out;
}
@keyframes city-pop { from { opacity: 0; transform: translateY(-4px); } to { opacity: 1; transform: none; } }

.city-search { display: flex; align-items: center; gap: 7px; padding: 9px 10px; border-bottom: 1px solid var(--line); }
.city-search-icon { width: 15px; height: 15px; color: var(--muted); flex: 0 0 auto; }
.city-search input { flex: 1; min-width: 0; border: 0; outline: 0; font-size: 12px; color: var(--ink); background: transparent; }
.city-search-clear { border: 0; background: none; color: var(--muted); font-size: 17px; line-height: 1; cursor: pointer; }

.city-dropdown-body { display: flex; height: 320px; }
.letter-rail {
  flex: 0 0 34px; display: flex; flex-direction: column; align-items: center;
  gap: 1px; padding: 7px 3px; overflow-y: auto;
  background: var(--surface-soft); border-right: 1px solid var(--line);
  scrollbar-width: none;
}
.letter-rail::-webkit-scrollbar { display: none; }
.letter-btn {
  width: 26px; height: 17px; flex: 0 0 auto; padding: 0;
  border: 0; border-radius: 4px; background: transparent;
  color: #9c948a; font-size: 11px; font-weight: 700; line-height: 17px;
  cursor: pointer; transition: background 0.14s, color 0.14s;
}
.letter-btn:hover:not(.disabled) { background: var(--brand-soft); color: var(--brand-deep); }
.letter-btn.disabled { color: #d8d1c7; cursor: default; }

.city-list { position: relative; flex: 1; min-width: 0; overflow-y: auto; padding: 4px 0 8px; }
.city-list::-webkit-scrollbar { width: 6px; }
.city-list::-webkit-scrollbar-thumb { border-radius: 999px; background: #e0d4c4; }
.city-empty {
  display: block; width: calc(100% - 16px); margin: 4px 8px 6px; padding: 7px 10px;
  border: 1px dashed var(--brand-border); border-radius: 8px; background: var(--brand-soft);
  color: var(--brand-deep); font-size: 12px; text-align: left;
}
.city-group-title {
  position: sticky; top: 0; z-index: 2;
  padding: 4px 12px; background: #f5f1ea;
  color: #8d8378; font-size: 11px; font-weight: 800; letter-spacing: 0.08em;
}
.province-block { padding: 2px 0 4px; }
.province-head {
  display: flex; align-items: center; gap: 6px;
  padding: 5px 12px 3px; background: #fbf8f3;
}
.province-name { color: var(--brand-deep); font-size: 12px; font-weight: 800; }
.province-type {
  padding: 1px 6px; border-radius: 999px; background: var(--brand-soft);
  color: var(--brand-deep); font-size: 10px; font-weight: 600;
}
.city-option {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  width: 100%; padding: 6px 12px 6px 22px; border: 0; background: #fff;
  color: var(--ink); font-size: 12px; text-align: left; cursor: pointer;
}
.city-option:hover { background: var(--brand-soft); }
.city-option.selected { color: var(--brand-deep); font-weight: 700; background: var(--brand-soft); }
.city-label { display: inline-flex; align-items: center; gap: 6px; }
.capital-tag {
  padding: 0 5px; border-radius: 4px; background: #eef4ec;
  color: #3f7f52; font-size: 10px; font-style: normal; font-weight: 700;
}
.city-check { color: var(--brand); font-size: 13px; }
.city-no-result { padding: 26px 12px; text-align: center; color: var(--muted); font-size: 12px; }
.city-foot { padding: 7px 12px; border-top: 1px solid var(--line); background: var(--surface-soft); color: var(--muted); font-size: 10px; }
</style>
