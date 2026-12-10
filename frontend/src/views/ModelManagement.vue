<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ApiClientError } from '../api/http'
import {
  activatePromptTemplate,
  createPromptTemplate,
  deletePromptTemplate,
  listModelPlatforms,
  listPromptTemplates,
  refreshModelPlatforms,
  testModelPlatform,
  updateModelPlatform,
  updatePromptTemplate,
} from '../api/admin'
import type {
  ModelPlatform,
  ModelPlatformPayload,
  PromptTemplate,
  PromptTemplatePayload,
} from '../types/admin'

const emit = defineEmits<{ back: [] }>()

const activeTab = ref<'platform' | 'model' | 'prompt'>('platform')
const platforms = ref<ModelPlatform[]>([])
const runtime = reactive({ llm_provider: '', llm_model: '' })
const loading = ref(false)
const notice = ref('')
let noticeTimer: number | undefined

const showEditor = ref(false)
const editingCode = ref('')
const saving = ref(false)
const formError = ref('')
const form = reactive({
  name: '',
  api_key: '',
  base_url: '',
  model: '',
  enabled: true,
  remark: '',
})

const promptTemplates = ref<PromptTemplate[]>([])
const showPromptEditor = ref(false)
const editingPromptId = ref<number | null>(null)
const promptSaving = ref(false)
const promptError = ref('')
const promptForm = reactive({
  name: '',
  scene: 'itinerary',
  content: '',
  enabled: true,
  is_default: false,
})

function showNotice(text: string): void {
  notice.value = text
  if (noticeTimer) window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => {
    notice.value = ''
  }, 3200)
}

function friendlyError(error: unknown): string {
  return error instanceof ApiClientError ? error.message : '操作失败，请稍后重试'
}

function applyList(data: { items: ModelPlatform[]; llm_provider: string; llm_model: string }): void {
  platforms.value = data.items
  runtime.llm_provider = data.llm_provider
  runtime.llm_model = data.llm_model
}

async function load(): Promise<void> {
  loading.value = true
  try {
    applyList(await listModelPlatforms())
  } catch (error) {
    showNotice(friendlyError(error))
  } finally {
    loading.value = false
  }
}

async function refresh(): Promise<void> {
  try {
    applyList(await refreshModelPlatforms())
    showNotice('平台配置已刷新')
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

function openEdit(item: ModelPlatform): void {
  editingCode.value = item.code
  form.name = item.name
  form.api_key = ''
  form.base_url = item.base_url
  form.model = item.model
  form.enabled = item.enabled
  form.remark = item.remark
  formError.value = ''
  showEditor.value = true
}

async function saveForm(): Promise<void> {
  if (saving.value) return
  const payload: ModelPlatformPayload = {
    name: form.name.trim(),
    base_url: form.base_url.trim(),
    model: form.model.trim(),
    enabled: form.enabled,
    remark: form.remark.trim(),
  }
  if (form.api_key.trim()) payload.api_key = form.api_key.trim()
  saving.value = true
  try {
    await updateModelPlatform(editingCode.value, payload)
    showEditor.value = false
    showNotice('平台配置已保存')
    await load()
  } catch (error) {
    formError.value = friendlyError(error)
  } finally {
    saving.value = false
  }
}

async function testPlatform(item: ModelPlatform): Promise<void> {
  showNotice(`正在测试 ${item.name}…`)
  try {
    const result = await testModelPlatform(item.code)
    showNotice(`${result.success ? '✓' : '✗'} ${result.message}（${result.latency_ms}ms）`)
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

async function loadPrompts(): Promise<void> {
  try {
    promptTemplates.value = await listPromptTemplates()
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

function openPromptEditor(item?: PromptTemplate): void {
  editingPromptId.value = item?.id ?? null
  promptForm.name = item?.name || ''
  promptForm.scene = item?.scene || 'itinerary'
  promptForm.content = item?.content || ''
  promptForm.enabled = item?.enabled ?? true
  promptForm.is_default = item?.is_default ?? false
  promptError.value = ''
  showPromptEditor.value = true
}

async function savePrompt(): Promise<void> {
  if (promptSaving.value) return
  if (!promptForm.name.trim() || !promptForm.content.trim()) {
    promptError.value = '请填写模板名称与 Prompt 内容'
    return
  }
  const payload: PromptTemplatePayload = {
    name: promptForm.name.trim(),
    scene: promptForm.scene,
    content: promptForm.content,
    enabled: promptForm.enabled,
    is_default: promptForm.is_default,
  }
  promptSaving.value = true
  try {
    if (editingPromptId.value === null) await createPromptTemplate(payload)
    else await updatePromptTemplate(editingPromptId.value, payload)
    showPromptEditor.value = false
    showNotice('Prompt 模板已保存，默认启用的模板会传给行程生成 Agent')
    await loadPrompts()
  } catch (error) {
    promptError.value = friendlyError(error)
  } finally {
    promptSaving.value = false
  }
}

async function activatePrompt(item: PromptTemplate): Promise<void> {
  try {
    await activatePromptTemplate(item.id)
    showNotice(`已将「${item.name}」设为 Agent 默认模板`)
    await loadPrompts()
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

async function removePrompt(item: PromptTemplate): Promise<void> {
  try {
    await deletePromptTemplate(item.id)
    showNotice('Prompt 模板已删除')
    await loadPrompts()
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

onMounted(() => {
  void load()
  void loadPrompts()
})
</script>

<template>
  <section class="model-page panel">
    <div class="page-head">
      <div>
        <div class="section-title">MODEL MANAGEMENT</div>
        <h2><span class="head-mark" />大模型管理</h2>
        <p class="subtitle">配置 API 平台密钥与可用大模型；Agent 方案生成、图谱抽取等均从此处读取凭证</p>
      </div>
      <div class="head-right">
        <span v-if="notice" class="notice">{{ notice }}</span>
        <button type="button" class="plain-btn" @click="emit('back')">返回对话</button>
      </div>
    </div>

    <div class="tabs">
      <button type="button" class="tab-btn" :class="{ active: activeTab === 'platform' }" @click="activeTab = 'platform'">API 平台</button>
      <button type="button" class="tab-btn" :class="{ active: activeTab === 'model' }" @click="activeTab = 'model'">大模型配置</button>
      <button type="button" class="tab-btn" :class="{ active: activeTab === 'prompt' }" @click="activeTab = 'prompt'">Prompt 模板</button>
    </div>

    <div v-if="activeTab === 'platform'" class="tab-body">
      <div class="toolbar">
        <button type="button" class="plain-btn" :disabled="loading" @click="refresh">刷新</button>
        <span class="toolbar-note">共 {{ platforms.length }} 个平台 · 密钥仅保存于服务端，列表始终脱敏展示</span>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>平台名称</th><th>平台编码</th><th>API Key</th><th>状态</th><th>备注</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-if="loading"><td colspan="6" class="empty-cell">正在加载平台配置…</td></tr>
            <template v-else>
              <tr v-for="item in platforms" :key="item.code">
                <td class="cell-strong">{{ item.name }}</td>
                <td><code class="code-tag">{{ item.code }}</code></td>
                <td>
                  <span v-if="item.api_key_configured" class="key-mask">{{ item.api_key_masked }}</span>
                  <span v-else class="key-empty">未配置</span>
                </td>
                <td><span class="state-tag" :class="{ off: !item.enabled }">{{ item.enabled ? '启用' : '停用' }}</span></td>
                <td class="cell-remark" :title="item.remark">{{ item.remark }}</td>
                <td class="actions">
                  <button type="button" class="link-btn" @click="openEdit(item)">编辑</button>
                  <button type="button" class="link-btn" @click="testPlatform(item)">测试</button>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>

    <div v-else-if="activeTab === 'model'" class="tab-body model-body">
      <div class="runtime-card">
        <div class="runtime-head"><strong>当前运行时配置</strong><span class="chip">来自 .env</span></div>
        <div class="runtime-grid">
          <div><span>LLM Provider</span><strong>{{ runtime.llm_provider || '未配置' }}</strong></div>
          <div><span>LLM Model</span><strong>{{ runtime.llm_model || '未配置' }}</strong></div>
          <div><span>展示位置</span><strong>对话栏底部「当前模型」</strong></div>
          <div><span>密钥管理</span><strong>API 平台 Tab 内编辑并脱敏展示</strong></div>
        </div>
        <p class="runtime-note">
          切换实际调用的平台请在根目录 .env 中设置 LLM_PROVIDER / LLM_MODEL / LLM_API_KEY 后重启后端；
          无网络或联调时可设 LLM_PROVIDER=mock，界面会显示「本地模拟模型」。
        </p>
      </div>
      <div class="model-cards">
        <div v-for="item in platforms" :key="item.code" class="model-card">
          <div class="model-card-head"><strong>{{ item.name }}</strong><span class="state-tag" :class="{ off: !item.enabled }">{{ item.enabled ? '启用' : '停用' }}</span></div>
          <p><span>默认模型</span><code>{{ item.model || '—' }}</code></p>
          <p><span>接口地址</span><code>{{ item.base_url || '—' }}</code></p>
          <p><span>API Key</span><code>{{ item.api_key_configured ? item.api_key_masked : '未配置' }}</code></p>
          <button type="button" class="plain-btn" @click="activeTab = 'platform'; openEdit(item)">配置该平台</button>
        </div>
      </div>
    </div>

    <div v-else class="tab-body prompt-body">
      <div class="prompt-intro">
        <div>
          <strong>Prompt 模板管理</strong>
          <p>自行编写 Prompt 并设为默认启用后，会作为额外 system 指令传给行程生成 Agent；可在模板里约束行程节奏、交通方式、预算与回答风格。</p>
        </div>
        <button type="button" class="primary-btn" @click="openPromptEditor()">＋ 新增模板</button>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>模板名称</th><th>场景</th><th>状态</th><th>默认</th><th>内容预览</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-if="!promptTemplates.length"><td colspan="6" class="empty-cell">暂无模板，点击「新增模板」创建</td></tr>
            <template v-else>
              <tr v-for="item in promptTemplates" :key="item.id">
                <td class="cell-strong">{{ item.name }}</td>
                <td><code class="code-tag">{{ item.scene }}</code></td>
                <td><span class="state-tag" :class="{ off: !item.enabled }">{{ item.enabled ? '启用' : '停用' }}</span></td>
                <td>
                  <span v-if="item.is_default" class="default-tag">Agent 使用中</span>
                  <span v-else class="key-empty">—</span>
                </td>
                <td class="prompt-preview">{{ item.content.slice(0, 60) }}{{ item.content.length > 60 ? '…' : '' }}</td>
                <td class="actions">
                  <button type="button" class="link-btn" @click="openPromptEditor(item)">编辑</button>
                  <button type="button" class="link-btn" @click="activatePrompt(item)">设为默认</button>
                  <button type="button" class="link-btn danger-link" @click="removePrompt(item)">删除</button>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="showEditor" class="modal-mask" @click.self="showEditor = false">
      <div class="modal-card">
        <h3>编辑 {{ form.name || '平台' }} 配置</h3>
        <div class="form-grid">
          <label class="form-field"><span>平台名称</span><input v-model="form.name" maxlength="40" /></label>
          <label class="form-field"><span>默认模型</span><input v-model="form.model" maxlength="80" placeholder="如 qwen-plus" /></label>
          <label class="form-field wide"><span>API Base URL</span><input v-model="form.base_url" maxlength="160" placeholder="https://.../v1" /></label>
          <label class="form-field wide"><span>API Key（留空表示不修改）</span><input v-model="form.api_key" type="password" maxlength="200" placeholder="填写后仅服务端保存" /></label>
          <label class="form-field wide"><span>备注</span><input v-model="form.remark" maxlength="160" /></label>
          <label class="form-field wide checkbox-field"><input v-model="form.enabled" type="checkbox" /><span>启用该平台</span></label>
        </div>
        <p v-if="formError" class="form-error">{{ formError }}</p>
        <div class="modal-actions">
          <button type="button" class="plain-btn" @click="showEditor = false">取消</button>
          <button type="button" class="primary-btn" :disabled="saving" @click="saveForm">{{ saving ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>

    <div v-if="showPromptEditor" class="modal-mask" @click.self="showPromptEditor = false">
      <div class="modal-card prompt-modal">
        <h3>{{ editingPromptId === null ? '新增 Prompt 模板' : '编辑 Prompt 模板' }}</h3>
        <div class="form-grid">
          <label class="form-field"><span>模板名称</span><input v-model="promptForm.name" maxlength="60" placeholder="如 亲子慢节奏行程模板" /></label>
          <label class="form-field"><span>生效场景</span>
            <select v-model="promptForm.scene">
              <option value="itinerary">行程生成（itinerary）</option>
            </select>
          </label>
          <label class="form-field wide"><span>Prompt 内容（会作为额外 system 指令传给 Agent）</span>
            <textarea v-model="promptForm.content" rows="9" placeholder="例如：每天只安排 2 个景点；相邻景点之间必须标注地铁线路与换乘站；预算控制在用户给定范围内…"></textarea>
          </label>
          <label class="form-field wide checkbox-field"><input v-model="promptForm.enabled" type="checkbox" /><span>启用该模板</span></label>
          <label class="form-field wide checkbox-field"><input v-model="promptForm.is_default" type="checkbox" /><span>设为 Agent 默认模板（同一场景仅一个生效）</span></label>
        </div>
        <p v-if="promptError" class="form-error">{{ promptError }}</p>
        <div class="modal-actions">
          <button type="button" class="plain-btn" @click="showPromptEditor = false">取消</button>
          <button type="button" class="primary-btn" :disabled="promptSaving" @click="savePrompt">{{ promptSaving ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.model-page {
  display: flex; flex-direction: column; height: calc(100dvh - 34px); min-height: 0;
  margin: 16px 20px 18px; overflow: hidden; background: #fff;
}
.page-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 16px 20px 14px; border-bottom: 1px solid var(--line); }
.section-title { color: var(--brand-deep); font-size: 10px; font-weight: 800; letter-spacing: 0.14em; }
.page-head h2 { display: flex; align-items: center; gap: 8px; margin: 4px 0 2px; font-size: 18px; font-weight: 700; }
.head-mark { width: 3px; height: 17px; border-radius: 2px; background: var(--brand); }
.subtitle { margin: 0; color: var(--muted); font-size: 12px; }
.head-right { display: flex; align-items: center; gap: 10px; }
.notice { padding: 5px 10px; border: 1px solid var(--brand-border); border-radius: 8px; background: var(--brand-soft); color: var(--ink); font-size: 11px; }
.plain-btn, .primary-btn { padding: 8px 16px; min-height: 36px; border: 1px solid var(--line-strong); border-radius: 8px; background: #fff; color: var(--ink-soft); font-size: 13px; font-weight: 600; white-space: nowrap; }
.plain-btn:hover { border-color: var(--brand); color: var(--brand-deep); }
.primary-btn { border-color: var(--brand); background: linear-gradient(135deg, #ff9457, #f2662e); color: #fff; }
.tabs { display: flex; gap: 18px; padding: 0 20px; border-bottom: 1px solid var(--line); }
.tab-btn { padding: 12px 2px; border: 0; border-bottom: 2px solid transparent; background: none; color: var(--ink-soft); font-size: 13px; font-weight: 600; }
.tab-btn.active { border-bottom-color: var(--brand); color: var(--brand-deep); }
.tab-body { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.toolbar { display: flex; align-items: center; gap: 12px; padding: 14px 20px; }
.toolbar-note { color: var(--muted); font-size: 11px; }
.table-wrap { flex: 1; min-height: 0; overflow: auto; }
.data-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.data-table th { position: sticky; top: 0; z-index: 1; padding: 12px 16px; text-align: left; color: var(--ink-soft); font-weight: 700; background: var(--surface-soft); border-bottom: 1px solid var(--line); }
.data-table td { padding: 14px 16px; border-bottom: 1px solid var(--line); color: var(--ink-soft); }
.data-table tbody tr:hover { background: #fffaf4; }
.cell-strong { color: var(--ink) !important; font-weight: 700; }
.cell-remark { max-width: 320px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.empty-cell { padding: 40px !important; text-align: center; color: var(--muted) !important; }
.code-tag, .model-card code { padding: 2px 7px; border-radius: 5px; background: var(--surface-soft); border: 1px solid var(--line); color: var(--ink-soft); font-size: 11px; }
.key-mask { color: var(--ink-soft); letter-spacing: 0.06em; }
.key-empty { padding: 2px 8px; border-radius: 5px; background: var(--amber-soft); border: 1px solid var(--amber-border); color: var(--ink); font-size: 11px; }
.state-tag { padding: 3px 10px; border-radius: 999px; background: var(--green-soft); border: 1px solid var(--green-border); color: var(--green); font-size: 11px; font-weight: 600; }
.state-tag.off { background: #f7f2ef; border-color: var(--line-strong); color: var(--muted); }
.actions { display: flex; gap: 12px; }
.link-btn { padding: 0; border: 0; background: none; color: var(--brand-deep); font-size: 12px; }
.link-btn:hover { text-decoration: underline; }
.model-body { overflow: auto; padding: 18px 20px; }
.runtime-card { padding: 16px 18px; border: 1px solid var(--brand-border); border-radius: 12px; background: linear-gradient(180deg, #fff8f2, #fff); }
.runtime-head { display: flex; align-items: center; gap: 10px; font-size: 14px; }
.runtime-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-top: 14px; }
.runtime-grid div { display: flex; flex-direction: column; gap: 4px; padding: 10px 12px; border-radius: 8px; background: #fff; border: 1px solid var(--line); }
.runtime-grid span { color: var(--muted); font-size: 11px; }
.runtime-grid strong { color: var(--ink); font-size: 13px; }
.runtime-note { margin: 14px 0 0; color: var(--ink-soft); font-size: 12px; line-height: 1.7; }
.model-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 14px; margin-top: 18px; }
.model-card { padding: 14px 16px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface-soft); }
.model-card-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.model-card p { display: flex; flex-direction: column; gap: 4px; margin: 0 0 10px; font-size: 11px; color: var(--muted); }
.model-card code { word-break: break-all; }
.modal-mask { position: fixed; inset: 0; z-index: 100; display: flex; align-items: center; justify-content: center; background: rgba(43, 39, 35, 0.32); }
.modal-card { width: min(620px, 92vw); padding: 20px 22px; border-radius: 14px; background: #fff; box-shadow: var(--shadow-lg); }
.modal-card h3 { margin: 0 0 16px; font-size: 16px; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.form-field { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--ink-soft); font-weight: 600; }
.form-field.wide { grid-column: 1 / -1; }
.form-field input { height: 36px; padding: 0 10px; border: 1px solid var(--line-strong); border-radius: 7px; font-size: 13px; font-weight: 400; color: var(--ink); background: #fff; }
.checkbox-field { flex-direction: row; align-items: center; gap: 8px; }
.checkbox-field input { width: 16px; height: 16px; }
.form-error { margin: 12px 0 0; color: #c2544a; font-size: 12px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 18px; }
@media (max-width: 760px) { .form-grid, .runtime-grid { grid-template-columns: 1fr; } }

.prompt-body { overflow: auto; padding: 16px 20px; }
.prompt-intro { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 14px; padding: 14px 16px; border: 1px solid var(--brand-border); border-radius: 10px; background: linear-gradient(180deg, #fff8f2, #fff); }
.prompt-intro strong { font-size: 14px; }
.prompt-intro p { margin: 6px 0 0; color: var(--ink-soft); font-size: 12px; line-height: 1.7; max-width: 720px; }
.prompt-preview { max-width: 260px; color: var(--muted); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.default-tag { padding: 2px 8px; border-radius: 999px; background: var(--brand-soft); border: 1px solid var(--brand-border); color: var(--brand-deep); font-size: 11px; font-weight: 700; }
.danger-link { color: #c2544a; }
.prompt-modal { width: min(680px, 94vw); }
.prompt-modal textarea { width: 100%; padding: 10px; border: 1px solid var(--line-strong); border-radius: 8px; font-family: inherit; font-size: 13px; font-weight: 400; color: var(--ink); line-height: 1.7; resize: vertical; }
</style>
