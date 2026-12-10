<script setup lang="ts">
import { ref } from 'vue'
import { NButton, NIcon, NInput, NPopconfirm } from 'naive-ui'
import { AddOutline, CreateOutline, TrashOutline } from '@vicons/ionicons5'
import type { SessionListItem } from '../types/travel'
import { formatTime } from '../utils/format'

const props = defineProps<{
  sessions: SessionListItem[]
  activeId: string
  loading?: boolean
}>()

const emit = defineEmits<{
  select: [id: string]
  create: []
  rename: [id: string, title: string]
  delete: [id: string]
}>()

const editingId = ref('')
const editingTitle = ref('')

function statusText(item: SessionListItem): string {
  if (item.has_plan) return '已出方案'
  if (item.status === 'clarifying') return '待补充'
  return '进行中'
}

function startRename(item: SessionListItem): void {
  editingId.value = item.session_id
  editingTitle.value = item.title
}

function submitRename(): void {
  const title = editingTitle.value.trim()
  if (editingId.value && title) emit('rename', editingId.value, title)
  editingId.value = ''
  editingTitle.value = ''
}
</script>

<template>
  <aside class="task-panel panel">
    <div class="task-head">
      <div>
        <div class="section-title">TASK LIST</div>
        <h2>任务列表</h2>
      </div>
      <NButton
        quaternary
        size="small"
        class="new-task-btn"
        :disabled="props.loading"
        @click="emit('create')"
      >
        <template #icon><NIcon><AddOutline /></NIcon></template>
        新建
      </NButton>
    </div>

    <div class="task-scroll">
      <div v-if="props.loading" class="task-empty">正在加载任务记录…</div>
      <div v-else-if="!props.sessions.length" class="task-empty">
        还没有任务记录。<br />点击右上角「新建」开始一轮规划。
      </div>

      <div v-else class="task-list">
        <div
          v-for="item in props.sessions"
          :key="item.session_id"
          class="task-item"
          :class="{ active: item.session_id === props.activeId }"
        >
          <div v-if="editingId === item.session_id" class="rename-row">
            <NInput
              v-model:value="editingTitle"
              size="small"
              maxlength="80"
              @keydown.enter="submitRename"
            />
            <NButton size="tiny" @click="submitRename">保存</NButton>
            <NButton size="tiny" quaternary @click="editingId = ''">取消</NButton>
          </div>

          <template v-else>
            <button class="task-main" type="button" @click="emit('select', item.session_id)">
              <span class="task-title">{{ item.title }}</span>
              <span class="task-preview">{{ item.last_message || '尚无对话' }}</span>
              <span class="task-meta">
                <span class="chip">{{ statusText(item) }}</span>
                <span>{{ item.message_count }} 条 · {{ formatTime(item.updated_at) }}</span>
              </span>
            </button>
            <div class="task-actions">
              <NButton quaternary size="tiny" title="重命名" @click="startRename(item)">
                <template #icon><NIcon><CreateOutline /></NIcon></template>
              </NButton>
              <NPopconfirm
                positive-text="确认删除"
                negative-text="取消"
                @positive-click="emit('delete', item.session_id)"
              >
                <template #trigger>
                  <NButton quaternary size="tiny" title="删除">
                    <template #icon><NIcon><TrashOutline /></NIcon></template>
                  </NButton>
                </template>
                确认删除该任务及其对话？
              </NPopconfirm>
            </div>
          </template>
        </div>
      </div>
    </div>

    <div class="task-foot">询问记录自动保存在此，可随时切换或重命名</div>
  </aside>
</template>

<style scoped>
.task-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.task-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 16px 16px 12px;
  border-bottom: 1px solid var(--line);
  background: var(--surface-soft);
  border-radius: var(--radius-lg) var(--radius-lg) 0 0;
}

.task-head h2 {
  margin: 4px 0 0;
  font-size: 15px;
  font-weight: 750;
}

.task-head .section-title {
  color: var(--brand-deep);
}

.new-task-btn {
  border: 1px solid var(--brand-border) !important;
  background: var(--brand-soft) !important;
  color: var(--brand-deep) !important;
  font-weight: 650;
}

.task-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 10px;
}

.task-empty {
  padding: 28px 12px;
  font-size: 12px;
  line-height: 1.8;
  text-align: center;
}

.task-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.task-item {
  position: relative;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #ffffff;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.task-item:hover {
  border-color: var(--line-strong);
}

/* 选中的历史任务：橙色底 + 橙色左边条，明确区分 */
.task-item.active {
  border-color: var(--brand-border);
  background: var(--brand-soft);
  box-shadow: 0 3px 12px rgba(242, 118, 59, 0.12);
}

.task-item.active::before {
  content: '';
  position: absolute;
  top: 10px;
  bottom: 10px;
  left: -1px;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--brand);
}

.task-item.active .task-title {
  color: var(--brand-deep) !important;
  font-weight: 750;
}

.task-item.active .chip {
  background: #ffffff !important;
  border-color: var(--brand-border) !important;
  color: var(--brand-deep) !important;
}

.task-main {
  display: flex;
  flex-direction: column;
  gap: 6px;
  width: 100%;
  padding: 11px 12px 9px;
  border: none;
  background: transparent;
  text-align: left;
}

.task-title {
  font-size: 13px;
  font-weight: 650;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.task-preview {
  font-size: 11px;
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.task-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 10px;
}

.task-actions {
  display: flex;
  justify-content: flex-end;
  gap: 2px;
  padding: 0 6px 6px;
  opacity: 0;
  transition: opacity 0.15s ease;
}

.task-item:hover .task-actions,
.task-item.active .task-actions {
  opacity: 1;
}

/* 触屏设备没有 hover，操作按钮需常驻可见 */
@media (hover: none) {
  .task-actions {
    opacity: 1;
  }
}

.rename-row {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 10px;
}

.task-foot {
  padding: 10px 14px;
  border-top: 1px solid var(--line);
  font-size: 10px;
  line-height: 1.6;
}
</style>
