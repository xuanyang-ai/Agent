import type { ChatMessage, TravelPlan } from '../types/travel'

/** 供行程卡片与整个对话共用的 Markdown 导出工具。 */

function formatAmount(value: number): string {
  return new Intl.NumberFormat('zh-CN').format(value || 0)
}

const TYPE_LABELS: Record<string, string> = {
  attraction: '景点',
  meal: '餐饮',
  transport: '交通',
  note: '提示',
}

/** 把结构化行程转换成 Markdown。 */
export function planToMarkdown(plan: TravelPlan): string {
  const lines: string[] = [
    `# ${plan.title || '旅行行程'}`,
    '',
    `- 目的地：${plan.destination || '待定'}`,
    `- 出发日期：${plan.start_date || '待定'}`,
    `- 天数：${plan.days} 天`,
    `- 人数：${plan.travelers} 人`,
    `- 预算：${plan.budget || '未设定'}`,
    `- 预估总花费：${formatAmount(plan.total_estimated_cost)} ${plan.currency}`,
    `- 偏好：${plan.preferences.join('、') || '无'}`,
    '',
  ]
  for (const day of plan.days_plan) {
    lines.push(
      `## DAY ${day.day} ${day.theme || ''}`.trim(),
      '',
      day.date ? `日期：${day.date}` : '',
      `当日预估：${formatAmount(day.daily_estimated_cost)} ${plan.currency}`,
      '',
    )
    for (const item of day.items) {
      lines.push(
        `- **${item.time || '待定'}** [${TYPE_LABELS[item.type] || '安排'}] ${item.name}` +
          `${item.description ? ` — ${item.description}` : ''}` +
          `${item.address ? `（${item.address}）` : ''}` +
          `${item.estimated_cost > 0 ? `，约 ${formatAmount(item.estimated_cost)} ${plan.currency}` : ''}`,
      )
      if (item.tips) lines.push(`  - 提示：${item.tips}`)
    }
    lines.push('')
  }
  if (plan.transport_summary) {
    lines.push('## 交通', '', plan.transport_summary, '')
  }
  if (plan.notes.length) {
    lines.push('## 出行小贴士', '', ...plan.notes.map((note) => `- ${note}`), '')
  }
  return lines.filter((line) => line !== undefined).join('\n')
}

/** 把整段对话（含行程）转换成 Markdown。 */
export function conversationToMarkdown(
  messages: ChatMessage[],
  modelLabel = '',
): string {
  const lines: string[] = ['# 智游Agent助手 · 对话记录', '']
  if (modelLabel) lines.push(`> 当前模型：${modelLabel}`, '')
  for (const message of messages) {
    if (message.streaming) continue
    lines.push(
      `### ${message.role === 'user' ? '用户' : '智游 Agent'}`,
      '',
      message.content || '（暂无文本内容）',
      '',
    )
    if (message.plan) lines.push(planToMarkdown(message.plan), '')
  }
  return lines.join('\n')
}

/** 触发浏览器下载一个 Markdown 文件。 */
export function downloadMarkdown(filename: string, content: string): void {
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

/** 生成带时间戳的安全文件名。 */
export function exportFilename(prefix: string): string {
  const now = new Date()
  const stamp = [
    now.getFullYear(),
    String(now.getMonth() + 1).padStart(2, '0'),
    String(now.getDate()).padStart(2, '0'),
    '-',
    String(now.getHours()).padStart(2, '0'),
    String(now.getMinutes()).padStart(2, '0'),
  ].join('')
  return `${prefix}-${stamp}.md`.replace(/[\\/:*?"<>|]/g, '_')
}
