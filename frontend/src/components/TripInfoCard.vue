<script setup lang="ts">
import { onMounted, reactive, watch } from 'vue'
import type { ExtraInfoField, InfoSubmitPayload, TravelProfile } from '../types/travel'

const props = defineProps<{
  profile: TravelProfile
  fields: ExtraInfoField[]
  disabled?: boolean
}>()

const emit = defineEmits<{ submit: [payload: InfoSubmitPayload] }>()

const PREFERENCES = ['美食', '人文', '自然风光', '休闲']

const base = reactive({
  destination: '',
  start_date: '',
  days: '',
  travelers: '',
  budget: '',
  preferences: [] as string[],
})
const extra = reactive<Record<string, string>>({})

function syncFromProps(): void {
  const source = props.profile
  base.destination = source.destination || ''
  base.start_date = source.start_date || ''
  base.days = source.days ? String(source.days) : ''
  base.travelers = source.travelers ? String(source.travelers) : ''
  base.budget = source.budget ? String(source.budget).replace(/\s*元\s*$/, '') : ''
  base.preferences = [...(source.preferences || [])]
  for (const field of props.fields) {
    extra[field.key] = source.extra_info?.[field.key] || ''
  }
}

watch(() => props.profile, syncFromProps)
onMounted(syncFromProps)

function togglePreference(name: string): void {
  const index = base.preferences.indexOf(name)
  if (index >= 0) base.preferences.splice(index, 1)
  else base.preferences.push(name)
}

function submit(): void {
  if (props.disabled) return
  const extraInfo: Record<string, string> = {}
  for (const field of props.fields) {
    const value = (extra[field.key] || '').trim()
    if (value) extraInfo[field.key] = value
  }
  const budget = base.budget.trim().replace(/\s*元\s*$/, '')
  const profile: TravelProfile = {
    destination: base.destination.trim(),
    start_date: base.start_date,
    days: base.days === '' ? null : Number(base.days),
    travelers: base.travelers === '' ? null : Number(base.travelers),
    budget: budget ? `${budget} 元` : '',
    preferences: [...base.preferences],
    special_requirements: props.profile.special_requirements || '',
    extra_notes: '',
    extra_info: extraInfo,
  }
  emit('submit', { profile, extraInfo })
}
</script>

<template>
  <div class="info-card">
    <div class="info-head">
      <strong>行程信息与补充</strong>
      <span>改一次或补一次，Agent 就会重新思考并对比择优</span>
    </div>

    <div class="section-label">基础信息（可直接修改）</div>
    <div class="info-grid">
      <label class="info-field">
        <span>目的地</span>
        <input v-model="base.destination" type="text" maxlength="30" placeholder="如 上海" />
      </label>
      <label class="info-field">
        <span>出发日期</span>
        <input v-model="base.start_date" type="date" />
      </label>
      <label class="info-field">
        <span>天数</span>
        <input v-model="base.days" type="number" min="1" max="30" placeholder="如 5" />
      </label>
      <label class="info-field">
        <span>人数</span>
        <input v-model="base.travelers" type="number" min="1" max="20" placeholder="如 2" />
      </label>
      <label class="info-field">
        <span>预算（元）</span>
        <input v-model="base.budget" type="number" min="0" step="100" placeholder="如 10000" />
      </label>
      <div class="info-field">
        <span>偏好（可多选）</span>
        <div class="pref-row">
          <button
            v-for="name in PREFERENCES"
            :key="name"
            type="button"
            class="pref-btn"
            :class="{ active: base.preferences.includes(name) }"
            @click="togglePreference(name)"
          >
            {{ name }}
          </button>
        </div>
      </div>
    </div>

    <div class="section-label">额外信息（选填，不填的不纳入思考）</div>
    <div class="info-grid">
      <label v-for="field in props.fields" :key="field.key" class="info-field">
        <span>{{ field.label }}</span>
        <input
          v-model="extra[field.key]"
          type="text"
          maxlength="120"
          :placeholder="field.placeholder"
        />
      </label>
    </div>

    <div class="info-actions">
      <span class="info-tip">也可以直接在下方聊天框补充，或修改后点右侧按钮重新优化</span>
      <button
        type="button"
        class="info-submit"
        :disabled="props.disabled"
        @click="submit"
      >
        更新信息并优化方案
      </button>
    </div>
  </div>
</template>

<style scoped>
.info-card {
  width: 100%;
  padding: 12px 14px 14px;
  border: 1px solid var(--brand-border);
  border-radius: 12px;
  background: #fff;
  box-shadow: var(--shadow-sm);
}

.info-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 10px;
}

.info-head strong {
  color: var(--brand-deep);
  font-size: 13px;
  white-space: nowrap;
}

.info-head span {
  color: var(--muted);
  font-size: 11px;
}

.section-label {
  margin: 10px 0 7px;
  padding-left: 8px;
  border-left: 3px solid var(--brand);
  color: var(--ink-soft);
  font-size: 11.5px;
  font-weight: 700;
}

.info-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 12px;
}

.info-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.info-field > span {
  color: var(--ink-soft);
  font-size: 11px;
  font-weight: 600;
}

.info-field input {
  width: 100%;
  height: 30px;
  padding: 0 9px;
  border: 1px solid var(--line-strong);
  border-radius: 7px;
  outline: none;
  background: #fff;
  color: var(--ink);
  font-size: 12px;
}

.info-field input:focus {
  border-color: var(--brand);
  box-shadow: 0 0 0 2px var(--brand-soft);
}

.pref-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  min-height: 30px;
  padding: 3px 6px;
  border: 1px solid var(--line-strong);
  border-radius: 7px;
}

.pref-btn {
  padding: 2px 9px;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  background: #fff;
  color: var(--ink-soft);
  font-size: 11px;
}

.pref-btn.active {
  border-color: var(--brand);
  background: var(--brand-soft);
  color: var(--brand-deep);
  font-weight: 700;
}

.info-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 12px;
}

.info-tip {
  color: var(--muted);
  font-size: 11px;
  line-height: 1.5;
}

.info-submit {
  flex: 0 0 auto;
  padding: 7px 15px;
  border: 1px solid var(--brand);
  border-radius: 8px;
  background: linear-gradient(135deg, #ff9457 0%, #f2662e 100%);
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
}

.info-submit:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

@media (max-width: 720px) {
  .info-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .info-head span,
  .info-tip {
    display: none;
  }

  .info-actions {
    justify-content: flex-end;
  }
}
</style>
