<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { NButton, NIcon, NInput, NTag } from 'naive-ui'
import {
  DownloadOutline,
  SendOutline,
  StopOutline,
  TrashOutline,
} from '@vicons/ionicons5'
import MessageItem from './MessageItem.vue'
import type { ChatMessage, InfoSubmitPayload } from '../types/travel'
import {
  conversationToMarkdown,
  downloadMarkdown,
  exportFilename,
} from '../utils/export'

const props = defineProps<{
  messages: ChatMessage[]
  loading: boolean
  initializing: boolean
  sessionId: string
  modelLabel: string
}>()

const emit = defineEmits<{
  send: [content: string]
  submitInfo: [payload: InfoSubmitPayload]
  stop: []
  clear: []
}>()

const draft = ref('')
const scrollContainer = ref<HTMLElement | null>(null)

// 已有流式消息占位时不重复显示底部 loading
const showLoading = computed(
  () => props.loading && !props.messages.some((message) => message.streaming),
)

const canExport = computed(() =>
  props.messages.some(
    (message) => !message.streaming && (message.content || message.plan),
  ),
)
const canClear = computed(
  () => !props.loading && !props.initializing && props.messages.length > 0,
)

function scrollToBottom(): void {
  const container = scrollContainer.value
  if (container) {
    container.scrollTop = container.scrollHeight
  }
}

watch(
  () => [
    props.messages.length,
    props.messages[props.messages.length - 1]?.progress,
    props.messages[props.messages.length - 1]?.content?.length,
    props.loading,
    props.initializing,
  ],
  async () => {
    await nextTick()
    scrollToBottom()
  },
  { flush: 'post' },
)

onMounted(() => {
  void nextTick(scrollToBottom)
})

function submit(): void {
  const content = draft.value.trim()
  if (!content || props.loading || props.initializing) return
  emit('send', content)
  draft.value = ''
}

/** 导出整个回答框内容（含行程）为 Markdown。 */
function exportChat(): void {
  downloadMarkdown(
    exportFilename('智游Agent助手-对话记录'),
    conversationToMarkdown(props.messages, props.modelLabel),
  )
}

/** 事件绑定在外层容器上，确保 NInput 内部的 textarea 也能触发。 */
function handleKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return
  const target = event.target as HTMLElement | null
  if (target?.tagName !== 'TEXTAREA' || target.closest('.info-card')) return
  event.preventDefault()
  submit()
}

/** 供父组件填入快捷提示词。 */
function setDraft(value: string): void {
  draft.value = value
}

defineExpose({ setDraft })
</script>

<template>
  <section class="chat-panel panel">
    <div class="chat-head">
      <div class="chat-title">
        <span class="status-dot" />
        <span>用户询问与模型回答</span>
        <NTag size="tiny" round :bordered="false" class="online-tag">
          智游 Agent 在线
        </NTag>
      </div>
      <div class="head-actions">
        <NButton
          quaternary
          size="tiny"
          class="head-btn"
          :disabled="!canExport"
          title="导出当前对话"
          @click="exportChat"
        >
          <template #icon><NIcon><DownloadOutline /></NIcon></template>
          导出
        </NButton>
        <NButton
          quaternary
          size="tiny"
          class="head-btn clear-btn"
          :disabled="!canClear"
          title="清除当前对话"
          @click="emit('clear')"
        >
          <template #icon><NIcon><TrashOutline /></NIcon></template>
          清除
        </NButton>
      </div>
    </div>

    <div ref="scrollContainer" class="message-list">
      <div v-if="props.initializing" class="state-wrap">
        <span class="mini-dots"><i /><i /><i /></span>
        <span>正在连接后端并准备会话…</span>
      </div>
      <template v-else>
        <MessageItem
          v-for="message in props.messages"
          :key="message.id"
          :message="message"
          @submit-info="(payload) => emit('submitInfo', payload)"
        />
        <div v-if="showLoading" class="loading-row">
          <span class="mini-dots"><i /><i /><i /></span>
          <div class="loading-copy">
            <strong>正在为你编排行程</strong>
            <span>真实模型生成通常需要 10–30 秒，请稍候</span>
          </div>
        </div>
      </template>
    </div>

    <div class="composer" @keydown="handleKeydown">
      <NInput
        v-model:value="draft"
        type="textarea"
        :autosize="{ minRows: 2, maxRows: 5 }"
        maxlength="2000"
        :disabled="props.loading || props.initializing"
        placeholder="想去哪儿？什么时候出发、几天、几个人、预算多少、喜欢什么玩法…信息齐全就能直接生成初版方案"
        class="composer-input"
      />
      <div class="composer-actions">
        <NButton
          type="primary"
          class="submit-btn"
          :loading="props.loading"
          :disabled="props.initializing || !draft.trim()"
          @click="submit"
        >
          <template #icon>
            <NIcon><SendOutline /></NIcon>
          </template>
          {{ props.loading ? '执行中' : '提交任务' }}
        </NButton>
        <NButton v-if="props.loading" quaternary size="small" class="stop-btn" @click="emit('stop')">
          <template #icon><NIcon><StopOutline /></NIcon></template>
          停止
        </NButton>
      </div>
    </div>

    <div class="composer-footer">
      <span>Enter 提交任务 · Shift + Enter 换行</span>
      <div class="footer-right">
        <NTag v-if="props.sessionId" size="tiny" round :bordered="false" class="task-tag">
          任务 {{ props.sessionId.slice(0, 8) }}
        </NTag>
        <span class="model-label" title="当前调用的模型">
          当前模型：{{ props.modelLabel || '读取中…' }}
        </span>
      </div>
    </div>
  </section>
</template>

<style scoped>
.chat-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  background: #ffffff;
}

.chat-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 12px 18px;
  border-bottom: 1px solid var(--line);
  background: #ffffff;
}

.chat-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
}

.status-dot {
  width: 7px;
  height: 7px;
  flex: 0 0 7px;
  border-radius: 50%;
  background: var(--green);
  box-shadow: 0 0 0 3px var(--green-soft);
}

.online-tag {
  background: var(--green-soft) !important;
  color: var(--green) !important;
}

.head-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
}

.head-btn {
  border: 1px solid var(--line) !important;
  background: #ffffff !important;
  padding: 0 9px;
}

.head-btn:hover {
  border-color: var(--brand-border) !important;
  color: var(--brand-deep) !important;
}

.clear-btn:hover {
  border-color: #f0cfc9 !important;
  color: #c45f52 !important;
}

.message-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 22px 22px 12px;
  scroll-behavior: smooth;
  background: #ffffff;
}

.state-wrap {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding-top: 40px;
  font-size: 13px;
}

.mini-dots {
  display: inline-flex;
  gap: 4px;
  align-items: center;
}

.mini-dots i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--brand);
  animation: dot-pulse 1.1s ease-in-out infinite;
}

.mini-dots i:nth-child(2) {
  animation-delay: 0.16s;
}

.mini-dots i:nth-child(3) {
  animation-delay: 0.32s;
}

.loading-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 6px 0 18px 48px;
  padding: 12px 16px;
  border-radius: 12px;
  background: var(--brand-soft);
  border: 1px solid var(--brand-border);
  width: fit-content;
  animation: message-in 0.28s ease-out;
}

.loading-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 13px;
}

.loading-copy span {
  font-size: 11px;
}

.composer {
  display: flex;
  gap: 12px;
  align-items: flex-end;
  padding: 14px 20px 8px;
  border-top: 1px solid var(--line);
  background: #ffffff;
}

.composer-input {
  flex: 1;
  min-width: 0;
}

.composer-input :deep(.n-input__textarea-el) {
  font-size: 14px;
  line-height: 1.6;
}

.composer-actions {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 6px;
  flex: 0 0 auto;
}

.submit-btn {
  height: 40px;
  padding: 0 18px;
  font-weight: 700;
  letter-spacing: 0.02em;
  box-shadow: 0 6px 16px rgba(242, 118, 59, 0.28);
}

.submit-btn:hover {
  box-shadow: 0 8px 20px rgba(242, 118, 59, 0.38);
}

.stop-btn {
  color: var(--muted);
}

.composer-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 0 20px 12px;
  background: #ffffff;
  font-size: 11px;
}

.footer-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.task-tag {
  background: var(--brand-soft) !important;
  color: var(--brand-deep) !important;
}

.model-label {
  padding: 3px 9px;
  border: 1px solid var(--blue-border);
  border-radius: 8px;
  background: var(--blue-soft);
  color: var(--blue) !important;
  font-size: 11px;
  max-width: 320px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 720px) {
  .chat-head {
    padding: 10px 12px;
  }

  .online-tag {
    display: none;
  }

  .message-list {
    padding: 16px 12px 10px;
  }

  .composer {
    padding: 12px 12px 6px;
    gap: 8px;
  }

  .composer-footer {
    padding: 0 12px 10px;
  }

  .model-label {
    max-width: 150px;
  }

  .loading-row {
    margin-left: 12px;
  }
}
</style>
