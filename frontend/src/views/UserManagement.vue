<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { NPopconfirm } from 'naive-ui'
import { ApiClientError } from '../api/http'
import {
  createUser,
  deleteUser,
  listUsers,
  resetUserPassword,
  toggleUser,
  updateUser,
} from '../api/admin'
import type { AdminUser, AdminUserPayload } from '../types/admin'

const emit = defineEmits<{ back: [] }>()

const PAGE_SIZE = 10
const ROLES = ['普通用户', '管理员']
const STATUSES = ['正常', '禁用']

const filters = reactive({ username: '', real_name: '', role: '', status: '' })
const rows = ref<AdminUser[]>([])
const total = ref(0)
const page = ref(1)
const totalPages = ref(1)
const loading = ref(false)
const notice = ref('')
let noticeTimer: number | undefined

const showEditor = ref(false)
const editingId = ref<number | null>(null)
const saving = ref(false)
const formError = ref('')
const form = reactive({
  username: '',
  real_name: '',
  phone: '',
  email: '',
  role: '普通用户',
  status: '正常',
  password: '',
})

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

const pageButtons = computed<(number | string)[]>(() => {
  const last = totalPages.value
  if (last <= 7) return Array.from({ length: last }, (_, index) => index + 1)
  if (page.value <= 4) return [1, 2, 3, 4, 5, '…', last]
  if (page.value >= last - 3) return [1, '…', ...Array.from({ length: 5 }, (_, i) => last - 4 + i)]
  return [1, '…', page.value - 1, page.value, page.value + 1, '…', last]
})

async function load(): Promise<void> {
  loading.value = true
  try {
    const result = await listUsers({
      username: filters.username.trim() || undefined,
      real_name: filters.real_name.trim() || undefined,
      role: filters.role || undefined,
      status: filters.status || undefined,
      page: page.value,
      page_size: PAGE_SIZE,
    })
    rows.value = result.items
    total.value = result.total
    totalPages.value = Math.max(result.total_pages, 1)
  } catch (error) {
    rows.value = []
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
  filters.username = ''
  filters.real_name = ''
  filters.role = ''
  filters.status = ''
  applyFilters()
}

function goPage(target: number): void {
  if (target < 1 || target > totalPages.value || target === page.value) return
  page.value = target
  void load()
}

function resetForm(): void {
  form.username = ''
  form.real_name = ''
  form.phone = ''
  form.email = ''
  form.role = '普通用户'
  form.status = '正常'
  form.password = ''
  formError.value = ''
}

function openCreate(): void {
  editingId.value = null
  resetForm()
  showEditor.value = true
}

function openEdit(item: AdminUser): void {
  editingId.value = item.id
  form.username = item.username
  form.real_name = item.real_name
  form.phone = item.phone
  form.email = item.email
  form.role = item.role
  form.status = item.status
  form.password = ''
  formError.value = ''
  showEditor.value = true
}

async function saveForm(): Promise<void> {
  if (saving.value) return
  if (!form.username.trim()) {
    formError.value = '请填写用户名'
    return
  }
  const payload: AdminUserPayload = {
    username: form.username.trim(),
    real_name: form.real_name.trim(),
    phone: form.phone.trim(),
    email: form.email.trim(),
    role: form.role,
    status: form.status,
    password: form.password || undefined,
  }
  saving.value = true
  try {
    if (editingId.value === null) await createUser(payload)
    else await updateUser(editingId.value, payload)
    showEditor.value = false
    showNotice(editingId.value === null ? '用户已添加' : '用户已更新')
    await load()
  } catch (error) {
    formError.value = friendlyError(error)
  } finally {
    saving.value = false
  }
}

async function remove(id: number): Promise<void> {
  try {
    await deleteUser(id)
    showNotice('用户已删除')
    await load()
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

async function resetPwd(id: number): Promise<void> {
  try {
    const result = await resetUserPassword(id)
    showNotice(result.message || '密码已重置为 123456')
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

async function toggle(id: number): Promise<void> {
  try {
    const item = await toggleUser(id)
    showNotice(`已${item.status === '正常' ? '启用' : '禁用'}用户 ${item.username}`)
    await load()
  } catch (error) {
    showNotice(friendlyError(error))
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <section class="admin-page panel">
    <div class="page-head">
      <div>
        <div class="section-title">USER MANAGEMENT</div>
        <h2><span class="head-mark" />用户管理</h2>
        <p class="subtitle">管理可登录智游 Agent 工作台的账号、角色与状态</p>
      </div>
      <div class="head-right">
        <span v-if="notice" class="notice">{{ notice }}</span>
        <button type="button" class="plain-btn" @click="emit('back')">返回对话</button>
        <button type="button" class="primary-btn" @click="openCreate">＋ 添加用户</button>
      </div>
    </div>

    <div class="filter-bar">
      <label class="filter-item"><span>用户名</span><input v-model="filters.username" placeholder="请输入用户名" @keydown.enter="applyFilters" /></label>
      <label class="filter-item"><span>真实姓名</span><input v-model="filters.real_name" placeholder="请输入真实姓名" @keydown.enter="applyFilters" /></label>
      <label class="filter-item"><span>角色</span>
        <select v-model="filters.role"><option value="">请选择角色</option><option v-for="role in ROLES" :key="role" :value="role">{{ role }}</option></select>
      </label>
      <label class="filter-item"><span>状态</span>
        <select v-model="filters.status"><option value="">请选择状态</option><option v-for="status in STATUSES" :key="status" :value="status">{{ status }}</option></select>
      </label>
      <button type="button" class="primary-btn" @click="applyFilters">搜索</button>
      <button type="button" class="plain-btn" @click="resetFilters">重置</button>
    </div>

    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>用户名</th><th>真实姓名</th><th>手机号</th><th>邮箱</th>
            <th>角色</th><th>状态</th><th>创建时间</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="loading"><td colspan="8" class="empty-cell">正在加载用户数据…</td></tr>
          <tr v-else-if="!rows.length"><td colspan="8" class="empty-cell">没有符合条件的用户</td></tr>
          <template v-else>
          <tr v-for="item in rows" :key="item.id">
            <td class="cell-strong">{{ item.username }}</td>
            <td>{{ item.real_name || '—' }}</td>
            <td>{{ item.phone || '—' }}</td>
            <td>{{ item.email || '—' }}</td>
            <td><span class="role-tag" :class="{ manager: item.role === '管理员' }">{{ item.role }}</span></td>
            <td><span class="status-tag" :class="{ disabled: item.status !== '正常' }">{{ item.status }}</span></td>
            <td class="cell-time">{{ item.created_at }}</td>
            <td class="actions">
              <button type="button" class="link-btn" @click="openEdit(item)">编辑</button>
              <button type="button" class="link-btn" @click="resetPwd(item.id)">重置密码</button>
              <button type="button" class="link-btn" @click="toggle(item.id)">{{ item.status === '正常' ? '禁用' : '启用' }}</button>
              <NPopconfirm positive-text="确认删除" negative-text="取消" @positive-click="remove(item.id)">
                <template #trigger><button type="button" class="link-btn danger">删除</button></template>
                确认删除用户 {{ item.username }}？
              </NPopconfirm>
            </td>
          </tr>
          </template>
        </tbody>
      </table>
    </div>

    <div class="pager">
      <span class="pager-total">共 {{ total }} 条</span>
      <select :value="PAGE_SIZE" class="page-size" disabled><option :value="PAGE_SIZE">{{ PAGE_SIZE }}条/页</option></select>
      <div class="pager-buttons">
        <button type="button" class="page-btn" :disabled="page <= 1" @click="goPage(page - 1)">‹</button>
        <button
          v-for="(item, index) in pageButtons"
          :key="`${index}-${item}`"
          type="button"
          class="page-btn"
          :class="{ active: item === page, ellipsis: typeof item === 'string' }"
          :disabled="typeof item === 'string'"
          @click="goPage(Number(item))"
        >{{ item }}</button>
        <button type="button" class="page-btn" :disabled="page >= totalPages" @click="goPage(page + 1)">›</button>
      </div>
      <span class="goto">前往 <input type="number" min="1" :max="totalPages" :value="page" @change="goPage(Number(($event.target as HTMLInputElement).value))" /> 页</span>
    </div>

    <div v-if="showEditor" class="modal-mask" @click.self="showEditor = false">
      <div class="modal-card">
        <h3>{{ editingId === null ? '添加用户' : '编辑用户' }}</h3>
        <div class="form-grid">
          <label class="form-field"><span>用户名</span><input v-model="form.username" maxlength="40" placeholder="请输入用户名" /></label>
          <label class="form-field"><span>真实姓名</span><input v-model="form.real_name" maxlength="40" placeholder="请输入真实姓名" /></label>
          <label class="form-field"><span>手机号</span><input v-model="form.phone" maxlength="20" placeholder="请输入手机号" /></label>
          <label class="form-field"><span>邮箱</span><input v-model="form.email" maxlength="80" placeholder="请输入邮箱" /></label>
          <label class="form-field"><span>角色</span><select v-model="form.role"><option v-for="role in ROLES" :key="role" :value="role">{{ role }}</option></select></label>
          <label class="form-field"><span>状态</span><select v-model="form.status"><option v-for="status in STATUSES" :key="status" :value="status">{{ status }}</option></select></label>
          <label class="form-field"><span>{{ editingId === null ? '初始密码' : '重设密码（留空不变）' }}</span><input v-model="form.password" type="password" maxlength="128" placeholder="留空默认 123456" /></label>
        </div>
        <p v-if="formError" class="form-error">{{ formError }}</p>
        <div class="modal-actions">
          <button type="button" class="plain-btn" @click="showEditor = false">取消</button>
          <button type="button" class="primary-btn" :disabled="saving" @click="saveForm">{{ saving ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.admin-page {
  display: flex;
  flex-direction: column;
  height: calc(100dvh - 34px);
  min-height: 0;
  margin: 16px 20px 18px;
  overflow: hidden;
  background: #fff;
}
.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 20px 14px;
  border-bottom: 1px solid var(--line);
}
.section-title { color: var(--brand-deep); font-size: 10px; font-weight: 800; letter-spacing: 0.14em; }
.page-head h2 { display: flex; align-items: center; gap: 8px; margin: 4px 0 2px; font-size: 18px; font-weight: 700; }
.head-mark { width: 3px; height: 17px; border-radius: 2px; background: var(--brand); }
.subtitle { margin: 0; color: var(--muted); font-size: 12px; }
.head-right { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: flex-end; }
.notice { padding: 5px 10px; border: 1px solid var(--brand-border); border-radius: 8px; background: var(--brand-soft); color: var(--ink); font-size: 11px; }
.plain-btn, .primary-btn {
  padding: 8px 16px; min-height: 36px; border: 1px solid var(--line-strong); border-radius: 8px;
  background: #fff; color: var(--ink-soft); font-size: 13px; font-weight: 600; white-space: nowrap;
}
.plain-btn:hover { border-color: var(--brand); color: var(--brand-deep); }
.primary-btn { border-color: var(--brand); background: linear-gradient(135deg, #ff9457, #f2662e); color: #fff; }
.filter-bar {
  display: flex; flex-wrap: wrap; align-items: center; gap: 12px;
  padding: 14px 20px; background: var(--surface-warm); border-bottom: 1px solid var(--line);
}
.filter-item { display: inline-flex; align-items: center; gap: 8px; font-size: 12px; color: var(--ink-soft); font-weight: 600; }
.filter-item input, .filter-item select {
  height: 34px; min-width: 150px; padding: 0 10px; border: 1px solid var(--line-strong);
  border-radius: 7px; background: #fff; color: var(--ink); font-size: 12px; font-weight: 400;
}
.table-wrap { flex: 1; min-height: 0; overflow: auto; }
.data-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.data-table th {
  position: sticky; top: 0; z-index: 1; padding: 12px 14px; text-align: left;
  color: var(--ink-soft); font-weight: 700; background: var(--surface-soft); border-bottom: 1px solid var(--line);
}
.data-table td { padding: 13px 14px; border-bottom: 1px solid var(--line); color: var(--ink-soft); }
.data-table tbody tr:hover { background: #fffaf4; }
.cell-strong { color: var(--ink) !important; font-weight: 700; }
.cell-time { white-space: nowrap; color: var(--muted) !important; }
.empty-cell { padding: 40px !important; text-align: center; color: var(--muted) !important; }
.role-tag, .status-tag { padding: 3px 10px; border-radius: 6px; font-size: 11px; font-weight: 600; }
.role-tag { background: var(--surface-soft); border: 1px solid var(--line); color: var(--ink-soft); }
.role-tag.manager { background: #fff0ee; border-color: #f6cec7; color: #c2544a; }
.status-tag { background: var(--green-soft); border: 1px solid var(--green-border); color: var(--green); }
.status-tag.disabled { background: #f7f2ef; border-color: var(--line-strong); color: var(--muted); }
.actions { display: flex; flex-wrap: wrap; gap: 6px; min-width: 250px; }
.link-btn { padding: 0; border: 0; background: none; color: var(--brand-deep); font-size: 12px; }
.link-btn:hover { text-decoration: underline; }
.link-btn.danger { color: #c2544a; }
.pager { display: flex; align-items: center; justify-content: flex-end; gap: 12px; padding: 12px 20px; border-top: 1px solid var(--line); font-size: 12px; color: var(--ink-soft); }
.pager-total { margin-right: auto; }
.page-size, .goto input { height: 30px; border: 1px solid var(--line-strong); border-radius: 6px; background: #fff; color: var(--ink); padding: 0 8px; font-size: 12px; }
.page-size { min-width: 84px; }
.goto { display: inline-flex; align-items: center; gap: 6px; }
.goto input { width: 46px; }
.pager-buttons { display: inline-flex; gap: 5px; }
.page-btn { min-width: 28px; height: 28px; border: 1px solid var(--line-strong); border-radius: 6px; background: #fff; color: var(--ink-soft); font-size: 12px; }
.page-btn.active { border-color: var(--brand); background: var(--brand); color: #fff; }
.page-btn.ellipsis { border: 0; }
.modal-mask { position: fixed; inset: 0; z-index: 100; display: flex; align-items: center; justify-content: center; background: rgba(43, 39, 35, 0.32); }
.modal-card { width: min(620px, 92vw); padding: 20px 22px; border-radius: 14px; background: #fff; box-shadow: var(--shadow-lg); }
.modal-card h3 { margin: 0 0 16px; font-size: 16px; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.form-field { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--ink-soft); font-weight: 600; }
.form-field input, .form-field select { height: 36px; padding: 0 10px; border: 1px solid var(--line-strong); border-radius: 7px; font-size: 13px; font-weight: 400; color: var(--ink); background: #fff; }
.form-error { margin: 12px 0 0; color: #c2544a; font-size: 12px; }
.modal-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 18px; }
@media (max-width: 760px) {
  .form-grid { grid-template-columns: 1fr; }
  .filter-item input, .filter-item select { min-width: 120px; }
}
</style>
