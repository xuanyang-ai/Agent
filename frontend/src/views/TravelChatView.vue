<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { NButton, NTag } from 'naive-ui'
import ChatBox from '../components/ChatBox.vue'
import SheepLogo from '../components/SheepLogo.vue'
import TaskSidebar from '../components/TaskSidebar.vue'
import AgentWorkspace from '../components/AgentWorkspace.vue'
import { ApiClientError } from '../api/http'
import {
  clearMessages,
  createSession,
  deleteSession,
  getAgentMeta,
  getHistory,
  getPlan,
  getSessionContext,
  getWorkspace,
  listSessions,
  renameSession,
  sendMessage,
  streamMessage,
} from '../api/travel'
import type {
  AgentMeta,
  AgentMetrics,
  ChatMessage,
  ChatOptions,
  DestinationWorkspace,
  ExtraPromptData,
  InfoSubmitPayload,
  PlanComparison,
  SessionContext,
  SessionListItem,
  ToolTraceItem,
  TravelProfile,
} from '../types/travel'
import { createMessageId } from '../utils/format'
import { clearSessionId, readSessionId, saveSessionId } from '../utils/session'

const emit = defineEmits<{
  'open-transport': []
  'open-attraction': []
  'open-users': []
  'open-models': []
  'open-guides': []
  'open-itineraries': []
  'open-food': []
  'open-hotel': []
  logout: []
}>()

const props = withDefaults(
  defineProps<{ currentUser?: { username: string; real_name?: string } | null }>(),
  { currentUser: null },
)

const WELCOME_TEXT =
  '你好，我是智游Agent助手，可以为你制定旅游计划。请告诉我目的地、出发时间、天数、人数、预算和偏好吧～'

const suggestions = [
  {
    label: '成都 3 天美食慢游',
    prompt: '去成都，2026-12-20 出发，3 天，2 人，预算 3000 元，偏好美食和人文',
  },
  {
    label: '上海 5 天城市深度',
    prompt: '去上海，2026-12-15 出发，5 天，1 人，预算 10000 元，偏好美食和人文，想打卡著名景点',
  },
  {
    label: '大理 4 天自然风光',
    prompt: '去大理，2027-01-10 出发，4 天，2 人，预算 5000 元，偏好自然风光和人文',
  },
]

const sessionId = ref('')
const sessions = ref<SessionListItem[]>([])
const meta = ref<AgentMeta | null>(null)
const workspace = ref<DestinationWorkspace | null>(null)
const workspaceDestination = ref('')
const taskContext = ref<SessionContext | null>(null)
const messages = ref<ChatMessage[]>([])
const initializing = ref(true)
const sending = ref(false)
const workspaceLoading = ref(false)
const showTasksDrawer = ref(false)
const showWorkspaceDrawer = ref(false)
const notice = ref('')
const chatBoxRef = ref<{ setDraft: (value: string) => void } | null>(null)

/** 把后端 extra_prompt 里的参数快照补全成信息卡需要的数据结构。 */
function buildInfoProfile(partial: Partial<TravelProfile> = {}): TravelProfile {
  return {
    destination: partial.destination || '',
    start_date: partial.start_date || '',
    days: partial.days ?? null,
    travelers: partial.travelers ?? null,
    budget: partial.budget || '',
    preferences: partial.preferences || [],
    special_requirements: partial.special_requirements || '',
    extra_notes: '',
    extra_info: {},
  }
}

// 请求序号：切换任务或停止生成后，丢弃旧响应
let requestSeq = 0
let workspaceSeq = 0
let streamController: AbortController | null = null
let noticeTimer: number | undefined
// 流式回复的打字机定时器：保证分片按固定节奏渲染，不受网络合并影响
let typeTimer: number | undefined

function showNotice(text: string): void {
  notice.value = text
  if (noticeTimer) window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => {
    notice.value = ''
  }, 2600)
}

function appendMessage(message: Omit<ChatMessage, 'id'>): string {
  const id = createMessageId()
  messages.value = [...messages.value, { id, ...message }]
  return id
}

function updateMessage(id: string, patch: Partial<ChatMessage>): void {
  messages.value = messages.value.map((item) =>
    item.id === id ? { ...item, ...patch } : item,
  )
}

function toFriendlyMessage(error: unknown): string {
  return error instanceof ApiClientError ? error.message : '操作失败，请稍后重试'
}

/** SSE 的 token 是行程 JSON 增量，提取已写入的地点名做实时进度，不展示原始 JSON。 */
function extractNames(raw: string): string[] {
  const names: string[] = []
  const regex = /"name"\s*:\s*"([^"]{1,40})"/g
  let match: RegExpExecArray | null = null
  while ((match = regex.exec(raw)) !== null) {
    const name = match[1]
    if (name && !names.includes(name)) names.push(name)
  }
  return names
}

function friendlyStreamError(code: string): string {
  return code === 'llm_error'
    ? 'AI 这次没能顺利生成行程，请稍后再试或换个说法～'
    : '本次规划未能完成，请稍后再试～'
}

function fillDraft(text: string): void {
  chatBoxRef.value?.setDraft(text)
  showWorkspaceDrawer.value = false
  showTasksDrawer.value = false
}

async function loadMeta(): Promise<void> {
  try {
    meta.value = await getAgentMeta()
  } catch {
    meta.value = null
  }
}

async function loadSessions(): Promise<void> {
  try {
    const result = await listSessions()
    sessions.value = result.sessions
  } catch {
    // 会话列表加载失败不阻断主流程
  }
}

async function loadContext(id: string): Promise<SessionContext | null> {
  try {
    const context = await getSessionContext(id)
    taskContext.value = context
    return context
  } catch {
    taskContext.value = null
    return null
  }
}

/** 目的地确定后加载右侧工作台；用序号避免旧请求覆盖新数据。 */
async function loadWorkspace(destination: string): Promise<void> {
  const target = destination.trim()
  if (!target) return
  if (workspaceDestination.value === target && workspace.value) return
  workspaceDestination.value = target
  const seq = ++workspaceSeq
  workspaceLoading.value = true
  try {
    const data = await getWorkspace(target, sessionId.value || undefined)
    if (seq === workspaceSeq) workspace.value = data
  } catch {
    if (seq === workspaceSeq) workspace.value = null
  } finally {
    if (seq === workspaceSeq) workspaceLoading.value = false
  }
}

function applyDestination(destination: string, params: Record<string, unknown>): void {
  const target = destination.trim()
  if (!target) return
  const previous = taskContext.value
  taskContext.value = {
    session_id: previous?.session_id || sessionId.value,
    title: previous?.title || '',
    status: previous?.status || 'collecting',
    destination: target,
    travel_params: params,
    missing_fields: previous?.missing_fields || [],
    has_plan: previous?.has_plan || false,
  }
  void loadWorkspace(target)
}

/** 打开（恢复）一个任务：历史消息、上一版方案、任务上下文与工作台。 */
async function openSession(id: string): Promise<void> {
  if (sending.value) handleStop()
  requestSeq += 1
  workspaceSeq += 1
  sessionId.value = id
  saveSessionId(id)
  initializing.value = true
  messages.value = []
  workspace.value = null
  workspaceDestination.value = ''
  taskContext.value = null

  try {
    const [history, planResult, context] = await Promise.all([
      getHistory(id),
      getPlan(id),
      loadContext(id),
    ])
    messages.value = history.messages.map((item) => ({
      id: createMessageId(),
      role: item.role === 'user' ? 'user' : 'assistant',
      content: item.content,
      createdAt: item.created_at,
    }))
    if (planResult.plan) {
      appendMessage({
        role: 'assistant',
        content: '这是上次为你排好的行程，接着改也没问题～',
        plan: planResult.plan,
        status: 'done',
      })
    }
    if (messages.value.length === 0) {
      appendMessage({ role: 'assistant', content: WELCOME_TEXT })
    }
    const destination =
      context?.destination || planResult.plan?.destination || ''
    if (destination) await loadWorkspace(destination)
  } catch (error) {
    if (error instanceof ApiClientError && error.status === 404) {
      clearSessionId()
      appendMessage({
        role: 'assistant',
        content: '这个任务已不存在，我们重新开一轮规划吧～',
      })
      await loadSessions()
      if (sessions.value.length) await openSession(sessions.value[0].session_id)
      else await createNewTask()
    } else {
      appendMessage({
        role: 'assistant',
        content: toFriendlyMessage(error),
        status: 'error',
      })
    }
  } finally {
    initializing.value = false
  }
}

async function createNewTask(): Promise<void> {
  if (sending.value) handleStop()
  try {
    const session = await createSession({})
    sessionId.value = session.session_id
    saveSessionId(session.session_id)
    messages.value = []
    workspace.value = null
    workspaceDestination.value = ''
    taskContext.value = null
    appendMessage({ role: 'assistant', content: WELCOME_TEXT })
    await Promise.all([loadSessions(), loadContext(session.session_id)])
  } catch (error) {
    appendMessage({
      role: 'assistant',
      content: toFriendlyMessage(error),
      status: 'error',
    })
  }
}

async function initApp(): Promise<void> {
  await Promise.all([loadMeta(), loadSessions()])
  const storedId = readSessionId()
  const storedExists =
    storedId && sessions.value.some((item) => item.session_id === storedId)
  if (storedExists && storedId) {
    await openSession(storedId)
  } else if (sessions.value.length) {
    await openSession(sessions.value[0].session_id)
  } else {
    await createNewTask()
  }
  initializing.value = false
}

async function refreshAfterRound(): Promise<void> {
  if (!sessionId.value) return
  await Promise.all([loadSessions(), loadContext(sessionId.value)])
}

/** 描述本轮修改 / 补充，让对话历史里也能读懂用户改了什么。 */
function describeInfoChange(
  profile: TravelProfile,
  extraInfo: Record<string, string>,
): string {
  const parts: string[] = []
  if (profile.destination) parts.push(`目的地 ${profile.destination}`)
  if (profile.start_date) parts.push(`${profile.start_date} 出发`)
  if (profile.days) parts.push(`${profile.days} 天`)
  if (profile.travelers) parts.push(`${profile.travelers} 人`)
  if (profile.budget) parts.push(`预算 ${profile.budget}`)
  if (profile.preferences.length) parts.push(`偏好${profile.preferences.join('、')}`)
  const extras = Object.values(extraInfo)
  if (extras.length) parts.push(`补充 ${extras.join('；')}`)
  return `我更新了行程信息：${parts.join('，')}。请重新思考，与上一版方案对比后给出更优的一版。`
}

/** 对话内信息卡提交：带上基础信息与只保留非空项的额外信息，触发一轮反思优化。 */
function handleInfoSubmit(payload: InfoSubmitPayload): void {
  if (initializing.value || !sessionId.value) return
  // 上一轮 SSE 若尚未收尾，先中止旧流再发起本次请求，避免静默忽略点击
  if (sending.value) {
    streamController?.abort()
    streamController = null
    requestSeq += 1
    sending.value = false
  }
  // 旧信息卡即时禁用，避免重复提交；本轮回复后会生成新卡
  messages.value = messages.value.map((item) =>
    item.kind === 'info-form' ? { ...item, infoDisabled: true } : item,
  )
  void handleSend(describeInfoChange(payload.profile, payload.extraInfo), {
    profile: payload.profile,
    mode: 'refine',
  })
}

/** 提交任务：走 SSE 流式接口，失败且未收到事件时回退非流式。 */
async function handleSend(content: string, options: ChatOptions = {}): Promise<void> {
  const text = content.trim()
  if (!text || sending.value || initializing.value || !sessionId.value) return

  sending.value = true
  const currentSeq = ++requestSeq
  appendMessage({ role: 'user', content: text, createdAt: new Date().toISOString() })
  const assistantId = appendMessage({
    role: 'assistant',
    content: '',
    streaming: true,
    progress: '正在连接 Agent…',
  })

  const controller = new AbortController()
  streamController = controller
  if (typeTimer !== undefined) {
    window.clearInterval(typeTimer)
    typeTimer = undefined
  }
  let receivedEvent = false
  let settled = false
  let rawText = ''
  let tokenCount = 0
  let streamedReply = ''
  const replyQueue: { delta: string; reset?: boolean }[] = []
  let pendingFinish: Partial<ChatMessage> | null = null
  let comparison: PlanComparison | null = null
  let pendingInfoPrompt: ExtraPromptData | null = null
  // ReAct 工具轨迹：tool_call 建条目、tool_result 补命中状态与结果摘要
  const toolTrace: ToolTraceItem[] = []
  let agentMetrics: AgentMetrics | null = null

  /** 把分片放进队列，由定时器逐片显示；无论后端是否合并推送，界面都能逐字输出。 */
  function enqueueReply(delta: string, reset = false): void {
    replyQueue.push({ delta, reset })
    if (typeTimer === undefined) {
      typeTimer = window.setInterval(pumpReply, 22)
    }
  }

  function pumpReply(): void {
    const chunk = replyQueue.shift()
    if (chunk) {
      if (chunk.reset) streamedReply = ''
      streamedReply += chunk.delta
      updateMessage(assistantId, { content: streamedReply })
    }
    if (!replyQueue.length) {
      if (typeTimer !== undefined) {
        window.clearInterval(typeTimer)
        typeTimer = undefined
      }
      if (pendingFinish) {
        const patch = pendingFinish
        pendingFinish = null
        settle(patch)
      }
    }
  }

  function settle(patch: Partial<ChatMessage>): void {
    if (settled) return
    settled = true
    if (typeTimer !== undefined) {
      window.clearInterval(typeTimer)
      typeTimer = undefined
    }
    updateMessage(assistantId, {
      streaming: false,
      progress: undefined,
      createdAt: new Date().toISOString(),
      ...patch,
      content: streamedReply || patch.content || '',
    })
    // 每次出方案后，对话里追加可修改的基础信息 + 额外信息输入卡
    if (pendingInfoPrompt) {
      const prompt = pendingInfoPrompt
      pendingInfoPrompt = null
      appendMessage({
        role: 'assistant',
        content: prompt.message,
        kind: 'info-form',
        infoProfile: buildInfoProfile(prompt.profile),
        infoFields: prompt.fields,
        createdAt: new Date().toISOString(),
      })
    }
  }

  /** 队列未消费完时先记下收尾数据，等逐字输出结束再定型，避免文字被截断。 */
  function finish(patch: Partial<ChatMessage>): void {
    if (settled || pendingFinish) return
    if (replyQueue.length) {
      pendingFinish = patch
      return
    }
    settle(patch)
  }

  try {
    await streamMessage(
      sessionId.value,
      text,
      {
        onEvent: () => {
          receivedEvent = true
        },
        onStatus: (data) => {
          if (data.message) updateMessage(assistantId, { progress: data.message })
        },
        onDestination: (data) => {
          applyDestination(data.destination, data.travel_params)
        },
        onToken: (delta) => {
          rawText += delta
          tokenCount += 1
          if (tokenCount % 40 !== 0) return
          const names = extractNames(rawText)
          updateMessage(assistantId, {
            progress: names.length
              ? `已写入 ${names.length} 个安排：${names.slice(-3).join('、')}`
              : '正在生成逐日行程…',
          })
        },
        onReplyDelta: (delta, reset) => {
          enqueueReply(delta, reset)
        },
        onClarification: (data) => {
          finish({
            content: data.message || '再补充一点信息吧～',
            status: 'clarifying',
            missingFields: data.missing_fields,
          })
          if (taskContext.value) {
            taskContext.value = {
              ...taskContext.value,
              missing_fields: data.missing_fields,
              status: 'clarifying',
            }
          }
        },
        onReflection: (data) => {
          comparison = data
        },
        onGraphContext: (data) => {
          updateMessage(assistantId, { graphContext: data })
        },
        onReactThought: (data) => {
          if (data.text) {
            updateMessage(assistantId, { progress: `第 ${data.round} 轮思考：${data.text}` })
          }
        },
        onToolCall: (data) => {
          toolTrace.push({ ...data })
          updateMessage(assistantId, {
            toolTrace: [...toolTrace],
            progress: `正在调用工具：${data.label}`,
          })
        },
        onToolResult: (data) => {
          let item = toolTrace.find((entry) => entry.id === data.id)
          if (!item) {
            // 对话缓存 / 增量生成只发 tool_result（没有新的 tool_call）
            item = {
              round: data.round, id: data.id, name: data.name,
              label: data.label, arguments: {},
            }
            toolTrace.push(item)
          }
          item.cache = data.cache
          item.summary = data.summary
          updateMessage(assistantId, { toolTrace: [...toolTrace] })
        },
        onAgentMetrics: (data) => {
          agentMetrics = data
          updateMessage(assistantId, { agentMetrics: data })
        },
        onExtraPrompt: (data) => {
          pendingInfoPrompt = data
        },
        onPlan: (data) => {
          finish({
            content: data.reply || '行程排好了，往下看逐日安排～',
            plan: data.plan,
            status: 'done',
            comparison,
            toolTrace: [...toolTrace],
            agentMetrics,
          })
          if (data.plan?.destination) void loadWorkspace(data.plan.destination)
        },
        onError: (data) => {
          const message = friendlyStreamError(data.code)
          enqueueReply(`${streamedReply ? '\n\n' : ''}${message}`)
          finish({ status: 'error' })
        },
        onDone: () => {
          finish({
            content: streamedReply || '这一轮先到这里，想调整随时说～',
            toolTrace: [...toolTrace],
            agentMetrics,
          })
        },
      },
      controller.signal,
      options,
    )
    finish({ content: '这一轮先到这里，想调整随时说～' })
  } catch (error) {
    if (controller.signal.aborted || currentSeq !== requestSeq) return
    // 一个事件都没收到时回退到非流式接口，避免流式不可用时完全没结果
    if (!receivedEvent) {
      try {
        const response = await sendMessage(sessionId.value, text, options)
        if (currentSeq !== requestSeq) return
        finish({
          content:
            response.status === 'clarifying'
              ? response.clarification || response.reply
              : response.reply,
          plan: response.plan,
          status: response.status,
          missingFields: response.missing_fields,
          comparison: response.reflection || null,
        })
        applyDestination(
          response.destination || response.plan?.destination || '',
          response.travel_params || {},
        )
        await refreshAfterRound()
        return
      } catch {
        // 落到统一错误提示
      }
    }
    enqueueReply(toFriendlyMessage(error))
    finish({ status: 'error' })
  } finally {
    if (currentSeq === requestSeq) {
      sending.value = false
      streamController = null
      void refreshAfterRound()
    }
  }
}

function handleStop(): void {
  requestSeq += 1
  streamController?.abort()
  streamController = null
  if (typeTimer !== undefined) {
    window.clearInterval(typeTimer)
    typeTimer = undefined
  }
  sending.value = false
  const streaming = messages.value.find((item) => item.streaming)
  if (streaming) {
    const current = streaming.content || ''
    updateMessage(streaming.id, {
      streaming: false,
      progress: undefined,
      content: current
        ? `${current}\n\n（已停止生成，本轮结果可能未保存，可重新提交任务。）`
        : '已停止生成，本轮结果未保存，可重新提交任务。',
      status: 'stopped',
    })
  }
}

async function handleSelectTask(id: string): Promise<void> {
  if (id === sessionId.value) {
    showTasksDrawer.value = false
    return
  }
  showTasksDrawer.value = false
  await openSession(id)
}

async function handleCreateTask(): Promise<void> {
  showTasksDrawer.value = false
  await createNewTask()
}

async function handleRenameTask(id: string, title: string): Promise<void> {
  try {
    await renameSession(id, title)
    await loadSessions()
    if (id === sessionId.value && taskContext.value) {
      taskContext.value = { ...taskContext.value, title }
    }
  } catch (error) {
    showNotice(toFriendlyMessage(error))
  }
}

async function handleDeleteTask(id: string): Promise<void> {
  try {
    await deleteSession(id)
    await loadSessions()
    if (id === sessionId.value) {
      clearSessionId()
      sessionId.value = ''
      if (sessions.value.length) await openSession(sessions.value[0].session_id)
      else await createNewTask()
    }
  } catch (error) {
    showNotice(toFriendlyMessage(error))
  }
}

/** 清除当前任务的对话：后端清空历史、参数与方案，前端重置展示。 */
async function handleClear(): Promise<void> {
  const id = sessionId.value
  if (!id || sending.value || initializing.value) return
  try {
    await clearMessages(id)
    workspaceSeq += 1
    workspace.value = null
    workspaceDestination.value = ''
    taskContext.value = null
    messages.value = []
    appendMessage({ role: 'assistant', content: WELCOME_TEXT })
    await Promise.all([loadSessions(), loadContext(id)])
    showNotice('对话已清除，可以重新提交任务')
  } catch (error) {
    showNotice(toFriendlyMessage(error))
  }
}

onMounted(initApp)
onUnmounted(() => {
  streamController?.abort()
  if (noticeTimer) window.clearTimeout(noticeTimer)
  if (typeTimer !== undefined) window.clearInterval(typeTimer)
})
</script>

<template>
  <div class="app-shell">
    <header class="topbar panel">
      <div class="brand">
        <div class="brand-mark">
          <SheepLogo :size="40" />
        </div>
        <div class="brand-text">
          <span class="brand-eyebrow">ZHIYOU AGENT</span>
          <h1>智游Agent助手</h1>
        </div>
      </div>

      <nav class="module-nav">
        <button type="button" class="module-btn active">对话规划</button>
        <button type="button" class="module-btn" @click="emit('open-transport')">
          交通查询
        </button>
        <button type="button" class="module-btn" @click="emit('open-attraction')">
          景点卡册
        </button>
        <button type="button" class="module-btn" @click="emit('open-food')">
          美食攻略
        </button>
        <button type="button" class="module-btn" @click="emit('open-hotel')">
          酒店Link
        </button>
        <button type="button" class="module-btn" @click="emit('open-users')">用户管理</button>
        <button type="button" class="module-btn" @click="emit('open-models')">模型管理</button>
        <button type="button" class="module-btn" @click="emit('open-guides')">攻略库</button>
        <button type="button" class="module-btn" @click="emit('open-itineraries')">行程单</button>
      </nav>

      <div class="topbar-right">
        <span v-if="notice" class="notice">{{ notice }}</span>
        <span v-if="props.currentUser" class="user-chip">
          {{ props.currentUser.real_name || props.currentUser.username }}
        </span>
        <NButton quaternary size="small" class="logout-btn" @click="emit('logout')">
          退出登录
        </NButton>
        <NTag round :bordered="false" size="small" class="status-tag">
          <span class="status-dot" />
          {{ initializing ? '连接中' : sending ? '规划中' : '服务在线' }}
        </NTag>
        <NButton
          quaternary
          size="small"
          class="drawer-btn drawer-task-btn"
          @click="showTasksDrawer = !showTasksDrawer"
        >
          任务
        </NButton>
        <NButton
          quaternary
          size="small"
          class="drawer-btn drawer-ws-btn"
          @click="showWorkspaceDrawer = !showWorkspaceDrawer"
        >
          工作台
        </NButton>
        <NButton
          quaternary
          size="small"
          class="new-task-btn"
          :disabled="initializing"
          @click="handleCreateTask"
        >
          新建任务
        </NButton>
      </div>
    </header>

    <main class="workspace">
      <div class="left-slot" :class="{ 'drawer-open': showTasksDrawer }">
        <TaskSidebar
          :sessions="sessions"
          :active-id="sessionId"
          :loading="initializing"
          @select="handleSelectTask"
          @create="handleCreateTask"
          @rename="handleRenameTask"
          @delete="handleDeleteTask"
        />
      </div>

      <section class="center">
        <div class="quick-bar panel">
          <span class="quick-label">试试这样开头</span>
          <button
            v-for="suggestion in suggestions"
            :key="suggestion.label"
            type="button"
            class="quick-item"
            @click="fillDraft(suggestion.prompt)"
          >
            {{ suggestion.label }}
          </button>
        </div>
        <div class="chat-slot">
          <ChatBox
            ref="chatBoxRef"
            :messages="messages"
            :loading="sending"
            :initializing="initializing"
            :session-id="sessionId"
            :model-label="`${meta?.model_label || ''}${meta?.cache_enabled ? ' · 工具/对话缓存' : ' · 全量重查'}`"
            @send="handleSend"
            @submit-info="handleInfoSubmit"
            @stop="handleStop"
            @clear="handleClear"
          />
        </div>
      </section>

      <div class="right-slot" :class="{ 'drawer-open': showWorkspaceDrawer }">
        <AgentWorkspace
          :workspace="workspace"
          :context="taskContext"
          :loading="workspaceLoading"
        />
      </div>
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  flex-direction: column;
  width: min(100%, 1600px);
  height: 100dvh;
  margin: 0 auto;
  padding: 16px 20px 18px;
  gap: 14px;
}

/* 三列网格让模块导航真正居中 */
.topbar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  align-items: center;
  gap: 16px;
  flex: 0 0 auto;
  padding: 10px 18px;
  border-radius: var(--radius-lg);
  border-top: 2px solid var(--brand);
  background: #ffffff;
}

.brand {
  display: flex;
  align-items: center;
  justify-self: start;
  gap: 11px;
  min-width: 0;
}

.brand-mark {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  box-shadow: 0 3px 10px rgba(63, 157, 109, 0.16);
}

.brand-text h1 {
  margin: 2px 0 0;
  font-size: 18px;
  font-weight: 700;
  letter-spacing: 0.01em;
  white-space: nowrap;
}

.brand-eyebrow {
  color: var(--brand-deep);
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.16em;
}

.topbar-right {
  display: flex;
  align-items: center;
  justify-self: end;
  gap: 8px;
  min-width: 0;
}

/* 顶部模块导航：模块按钮更大，并预留后续模块插位 */
.module-nav {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-width: 0;
  justify-self: center;
  overflow-x: auto;
  scrollbar-width: none;
}

.module-nav::-webkit-scrollbar {
  display: none;
}

.module-btn {
  flex: 0 0 auto;
  height: 40px;
  padding: 0 15px;
  border: 1px solid var(--line-strong);
  border-radius: 10px;
  background: #fff;
  color: var(--ink-soft);
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
}

.module-btn:hover {
  border-color: var(--brand-border);
  color: var(--brand-deep);
}

.module-btn.active {
  border-color: var(--brand);
  background: var(--brand-soft);
  color: var(--brand-deep);
}

.module-slot {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 50px;
  height: 44px;
  border: 1px dashed var(--line-strong);
  border-radius: 10px;
  color: var(--muted);
  font-size: 18px;
  cursor: default;
}

.notice {
  padding: 4px 10px;
  border: 1px solid var(--brand-border);
  border-radius: 8px;
  background: var(--brand-soft);
  color: var(--brand-deep);
  font-size: 11px;
  white-space: nowrap;
}

.status-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: var(--green-soft) !important;
  color: var(--green) !important;
}

.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--green);
}

.new-task-btn {
  border: 1px solid var(--brand-border) !important;
  background: var(--brand-soft) !important;
  color: var(--brand-deep) !important;
  font-weight: 700;
}

.drawer-btn {
  display: none;
}

/* 左右两栏等宽且略微收窄，让中间聊天框更宽、视觉居中 */
.workspace {
  position: relative;
  display: grid;
  grid-template-columns: 270px minmax(0, 1fr) 270px;
  gap: 14px;
  flex: 1;
  min-height: 0;
}

.left-slot,
.right-slot {
  display: flex;
  min-width: 0;
  min-height: 0;
}

.left-slot > :deep(*),
.right-slot > :deep(*) {
  flex: 1;
  min-width: 0;
  height: 100%;
}

.center {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  min-height: 0;
}

.quick-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
  padding: 8px 12px;
  border-radius: 12px;
  overflow-x: auto;
  background: var(--surface-warm);
}

.quick-label {
  flex: 0 0 auto;
  color: var(--brand-deep);
  font-size: 11px;
  font-weight: 750;
  letter-spacing: 0.04em;
}

.quick-item {
  flex: 0 0 auto;
  padding: 5px 10px;
  border: 1px solid var(--brand-border);
  border-radius: 999px;
  background: #ffffff;
  font-size: 11px;
  white-space: nowrap;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.quick-item:nth-child(3) {
  border-color: var(--green-border);
}

.quick-item:nth-child(4) {
  border-color: var(--blue-border);
}

.quick-item:hover {
  border-color: var(--brand);
  background: var(--brand-soft);
  color: var(--brand-deep);
}

.chat-slot {
  flex: 1;
  min-height: 0;
}

@media (max-width: 1280px) {
  .workspace {
    grid-template-columns: 225px minmax(0, 1fr) 225px;
    gap: 10px;
  }

  .app-shell {
    padding: 14px 14px 16px;
    gap: 10px;
  }
}

@media (max-width: 1120px) {
  .workspace {
    grid-template-columns: 240px minmax(0, 1fr);
  }

  .right-slot {
    position: absolute;
    top: 0;
    right: 0;
    bottom: 0;
    width: 330px;
    z-index: 25;
    transform: translateX(104%);
    transition: transform 0.2s ease;
    box-shadow: -10px 0 30px rgba(94, 68, 42, 0.16);
  }

  .right-slot.drawer-open {
    transform: translateX(0);
  }

  .drawer-ws-btn {
    display: inline-flex;
  }
}

@media (max-width: 760px) {
  .workspace {
    grid-template-columns: minmax(0, 1fr);
  }

  .left-slot {
    position: absolute;
    top: 0;
    left: 0;
    bottom: 0;
    width: 270px;
    z-index: 26;
    transform: translateX(-104%);
    transition: transform 0.2s ease;
    box-shadow: 10px 0 30px rgba(94, 68, 42, 0.16);
  }

  .left-slot.drawer-open {
    transform: translateX(0);
  }

  .right-slot {
    width: min(330px, 92vw);
  }

  .drawer-task-btn {
    display: inline-flex;
  }

  .brand-eyebrow,
  .status-tag,
  .module-slot {
    display: none;
  }

  .module-nav {
    padding-left: 8px;
  }

  .module-btn {
    height: 32px;
    padding: 0 10px;
    font-size: 12px;
  }

  .brand-text h1 {
    font-size: 16px;
  }

  .brand-mark {
    width: 32px;
    height: 32px;
  }

  .topbar {
    padding: 10px 12px;
  }
}
</style>
