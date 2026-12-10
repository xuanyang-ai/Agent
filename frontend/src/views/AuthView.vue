<script setup lang="ts">
import { computed, ref } from 'vue'
import SheepLogo from '../components/SheepLogo.vue'
import { login, register } from '../api/auth'
import { ApiClientError } from '../api/http'
import type { AuthUser } from '../utils/auth'

const emit = defineEmits<{ success: [user: AuthUser, token: string] }>()

const HIGHLIGHTS = [
  { icon: '◎', title: '任务理解', text: '识别目的地、日期、预算、人数与旅行偏好' },
  { icon: '◇', title: '知识工具', text: '联动攻略库、目的地、酒店、美食与交通知识' },
  { icon: '✦', title: '自主编排', text: '调用 GraphRAG 知识图谱并组织逐日行程方案' },
  { icon: '▤', title: '依据可查', text: '展示知识来源、行程安排与逐日预估花费' },
]

const USERNAME_RE = /^[A-Za-z0-9]{3,20}$/
const mode = ref<'login' | 'register'>('login')
const username = ref('')
const password = ref('')
const confirmPassword = ref('')
const realName = ref('')
const submitting = ref(false)
const error = ref('')
const showPassword = ref(false)

const submitLabel = computed(() =>
  submitting.value ? '请稍候…' : mode.value === 'login' ? '立即登录' : '创建账号',
)

function switchMode(next: 'login' | 'register'): void {
  mode.value = next
  error.value = ''
  confirmPassword.value = ''
}

function validate(): string {
  if (!username.value.trim()) return '请输入用户名'
  if (!password.value) return '请输入密码'
  if (mode.value === 'login') return ''
  if (!USERNAME_RE.test(username.value.trim())) return '用户名需为 3-20 位字母或数字'
  if (password.value.length < 6 || password.value.length > 8) return '密码长度需为 6-8 位'
  if (password.value !== confirmPassword.value) return '两次输入的密码不一致'
  return ''
}

async function submit(): Promise<void> {
  const message = validate()
  if (message) {
    error.value = message
    return
  }
  submitting.value = true
  error.value = ''
  try {
    const result =
      mode.value === 'login'
        ? await login({ username: username.value.trim(), password: password.value })
        : await register({
            username: username.value.trim(),
            password: password.value,
            real_name: realName.value.trim() || undefined,
          })
    emit('success', result.user, result.token)
  } catch (err) {
    error.value =
      err instanceof ApiClientError ? err.message : '无法连接服务，请检查后端是否已启动'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="auth-shell">
    <section class="auth-hero">
      <div class="hero-sun" />
      <div class="hero-glow glow-a" />
      <div class="hero-glow glow-b" />

      <div class="hero-inner">
        <div class="hero-brand">
          <SheepLogo :size="76" />
          <div>
            <span class="hero-eyebrow">ZHIYOU AGENT · GRAPHRAG</span>
            <h1>智游 Agent</h1>
          </div>
        </div>
        <p class="hero-subtitle">基于 GraphRAG 的旅游规划 Agent 系统</p>

        <div class="hero-cards">
          <div v-for="(item, index) in HIGHLIGHTS" :key="item.title" class="hero-card" :style="{ animationDelay: `${0.12 + index * 0.09}s` }">
            <span class="hero-card-icon">{{ item.icon }}</span>
            <div>
              <strong>{{ item.title }}</strong>
              <p>{{ item.text }}</p>
            </div>
          </div>
        </div>

        <div class="hero-foot">
          <span class="hero-dot" />
          攻略知识库支持多格式资料上传，让每一次行程都有据可查
        </div>
      </div>
    </section>

    <section class="auth-panel">
      <div class="auth-card">
        <div class="auth-logo"><SheepLogo :size="50" /></div>
        <h2>{{ mode === 'login' ? '欢迎回来' : '创建你的账户' }}</h2>
        <p class="auth-desc">
          {{ mode === 'login' ? '请登录账户以继续使用系统' : '注册后即可开始智能行程规划' }}
        </p>

        <div class="auth-tabs">
          <button type="button" :class="{ active: mode === 'login' }" @click="switchMode('login')">账号密码</button>
          <button type="button" :class="{ active: mode === 'register' }" @click="switchMode('register')">立即注册</button>
          <span class="tab-ink" :class="{ right: mode === 'register' }" />
        </div>

        <form @submit.prevent="submit">
          <label class="field">
            <svg viewBox="0 0 20 20" class="field-icon" aria-hidden="true">
              <circle cx="10" cy="7" r="3.2" fill="none" stroke="currentColor" stroke-width="1.5" />
              <path d="M4 16c0-3 2.7-5 6-5s6 2 6 5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            <input v-model="username" type="text" placeholder="请输入用户名（字母或数字）" autocomplete="username" maxlength="20" />
          </label>

          <label class="field">
            <svg viewBox="0 0 20 20" class="field-icon" aria-hidden="true">
              <rect x="4.5" y="8.5" width="11" height="8" rx="2" fill="none" stroke="currentColor" stroke-width="1.5" />
              <path d="M7 8.5V6.5a3 3 0 016 0v2" fill="none" stroke="currentColor" stroke-width="1.5" />
            </svg>
            <input v-model="password" :type="showPassword ? 'text' : 'password'" placeholder="请输入密码" autocomplete="current-password" maxlength="8" />
            <button type="button" class="eye-btn" @click="showPassword = !showPassword">{{ showPassword ? '隐藏' : '显示' }}</button>
          </label>

          <template v-if="mode === 'register'">
            <label class="field">
              <svg viewBox="0 0 20 20" class="field-icon" aria-hidden="true">
                <path d="M4 10l3 3 5-6 4 6" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
              <input v-model="confirmPassword" :type="showPassword ? 'text' : 'password'" placeholder="请再次输入密码" autocomplete="new-password" maxlength="8" />
            </label>
            <label class="field">
              <svg viewBox="0 0 20 20" class="field-icon" aria-hidden="true">
                <rect x="3.5" y="4.5" width="13" height="11" rx="2" fill="none" stroke="currentColor" stroke-width="1.5" />
                <path d="M6.5 8.5h7M6.5 11.5h4.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
              </svg>
              <input v-model="realName" type="text" placeholder="真实姓名（选填）" maxlength="40" />
            </label>
          </template>

          <p v-if="error" class="auth-error">{{ error }}</p>
          <p class="auth-hint">用户名 3-20 位字母或数字 · 密码 6-8 位</p>

          <button type="submit" class="submit-btn" :disabled="submitting">
            <span>{{ submitLabel }}</span>
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10h11M11 6l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" /></svg>
          </button>
        </form>

        <p class="auth-switch">
          {{ mode === 'login' ? '还没有账户？' : '已有账户？' }}
          <button type="button" @click="switchMode(mode === 'login' ? 'register' : 'login')">
            {{ mode === 'login' ? '立即注册' : '返回登录' }}
          </button>
        </p>
        <div class="demo-hint">演示账号：admin / admin123</div>
      </div>
      <p class="auth-copyright">© 2026 智游 Agent · AI 旅游规划工作台</p>
    </section>
  </div>
</template>

<style scoped>
.auth-shell { display: flex; min-height: 100dvh; height: 100dvh; background: var(--bg-app); overflow: hidden; }

/* ---------- 左侧风景插画（纯 CSS 渐变，无外部图片依赖） ---------- */
.auth-hero {
  position: relative; flex: 1 1 52%; min-width: 0; overflow: hidden;
  background-color: #173c42;
  background-image:
    linear-gradient(180deg, rgba(8, 28, 34, 0.76) 0%, rgba(8, 28, 34, 0.22) 38%, rgba(8, 28, 34, 0.72) 100%),
    url('/auth-landscape.png');
  background-size: cover;
  background-position: center;
}
.hero-sky { position: absolute; inset: 0; background: radial-gradient(circle at 72% 14%, rgba(255, 233, 190, 0.55), transparent 42%), linear-gradient(180deg, rgba(19, 50, 62, 0.5), transparent 52%); }
.hero-sun { position: absolute; top: 10%; right: 16%; width: 132px; height: 132px; border-radius: 50%; background: radial-gradient(circle, rgba(255, 246, 214, 0.95), rgba(255, 220, 160, 0.25) 55%, transparent 72%); filter: blur(2px); animation: hero-float 9s ease-in-out infinite; }
.hero-mountain { position: absolute; left: -8%; width: 120%; border-radius: 45% 55% 0 0 / 70% 70% 0 0; }
.hero-mountain.back { bottom: 24%; height: 46%; background: linear-gradient(160deg, rgba(30, 76, 78, 0.85), rgba(38, 92, 82, 0.45)); transform: rotate(-3deg); }
.hero-mountain.front { bottom: 8%; height: 40%; background: linear-gradient(150deg, rgba(24, 66, 66, 0.92), rgba(44, 96, 80, 0.7)); transform: rotate(4deg); }
.hero-lake { position: absolute; left: 0; right: 0; bottom: 0; height: 32%; background: linear-gradient(180deg, rgba(30, 88, 92, 0.72), rgba(16, 56, 64, 0.95)); box-shadow: inset 0 16px 40px rgba(255, 244, 214, 0.12); }
.hero-lake::after { content: ''; position: absolute; inset: 0; background: repeating-linear-gradient(180deg, transparent 0 14px, rgba(255, 255, 255, 0.055) 14px 16px); }
.hero-glow { position: absolute; border-radius: 50%; filter: blur(60px); opacity: 0.5; }
.glow-a { width: 320px; height: 320px; left: -80px; top: 20%; background: #f2a76b; animation: hero-float 11s ease-in-out infinite; }
.glow-b { width: 260px; height: 260px; right: -60px; bottom: 8%; background: #7fc4b0; animation: hero-float 13s ease-in-out infinite reverse; }
@keyframes hero-float { 0%, 100% { transform: translateY(0) scale(1); } 50% { transform: translateY(-16px) scale(1.05); } }

.hero-inner { position: relative; z-index: 2; display: flex; flex-direction: column; height: 100%; padding: clamp(32px, 5vh, 64px) clamp(30px, 5vw, 78px); color: #fff; }
.hero-brand { display: flex; align-items: center; gap: 18px; animation: rise-in 0.6s ease-out both; }
.hero-eyebrow {
  display: inline-block; padding: 4px 10px; border: 1px solid rgba(255, 233, 198, 0.62);
  border-radius: 999px; background: rgba(9, 32, 38, 0.42);
  color: #ffe6bd; font-size: 11px; font-weight: 800; letter-spacing: 0.2em;
  text-shadow: 0 1px 8px rgba(0, 0, 0, 0.4);
}
.hero-brand h1 {
  margin: 9px 0 0; font-size: 44px; font-weight: 800; letter-spacing: 0.06em;
  color: #fff; text-shadow: 0 5px 24px rgba(0, 0, 0, 0.62), 0 0 34px rgba(255, 214, 160, 0.32);
}
.hero-subtitle {
  margin: 16px 0 0 94px; padding: 7px 14px; border-left: 3px solid #ffd39b;
  background: linear-gradient(90deg, rgba(9, 32, 38, 0.58), transparent);
  color: #fff8ec; font-size: 15px; font-weight: 600; letter-spacing: 0.08em;
  text-shadow: 0 2px 12px rgba(0, 0, 0, 0.55);
  animation: rise-in 0.7s 0.08s ease-out both;
}
.hero-cards { display: grid; grid-template-columns: 1fr; gap: 12px; margin-top: auto; margin-bottom: auto; max-width: 430px; }
.hero-card { display: flex; align-items: flex-start; gap: 13px; padding: 14px 18px; border: 1px solid rgba(255, 255, 255, 0.34); border-radius: 14px; background: rgba(9, 32, 38, 0.56); backdrop-filter: blur(14px); box-shadow: 0 10px 30px rgba(8, 30, 34, 0.3); animation: rise-in 0.6s ease-out both; transition: transform 0.2s, background 0.2s; }
.hero-card:hover { transform: translateX(6px); background: rgba(20, 48, 54, 0.48); }
.hero-card-icon { display: flex; align-items: center; justify-content: center; flex: 0 0 30px; width: 30px; height: 30px; border-radius: 9px; background: rgba(255, 255, 255, 0.16); color: #ffe7c4; font-size: 15px; }
.hero-card strong { display: block; color: #fff; font-size: 14px; letter-spacing: 0.04em; }
.hero-card p { margin: 5px 0 0; color: rgba(255, 255, 255, 0.94); font-size: 12px; line-height: 1.6; }
.hero-foot { display: flex; align-items: center; gap: 8px; color: #fff6e8; font-size: 12px; font-weight: 600; text-shadow: 0 2px 10px rgba(0, 0, 0, 0.6); animation: rise-in 0.7s 0.3s ease-out both; }
.hero-dot { width: 6px; height: 6px; border-radius: 50%; background: #ffd9a8; box-shadow: 0 0 0 4px rgba(255, 217, 168, 0.22); }
@keyframes rise-in { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: translateY(0); } }

/* ---------- 右侧登录卡片 ---------- */
.auth-panel { position: relative; flex: 0 0 44%; min-width: 430px; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 32px; background: radial-gradient(circle at 88% 8%, #fff3e8, transparent 42%), #fff; }
.auth-card { width: min(100%, 400px); animation: rise-in 0.55s ease-out both; }
.auth-logo { display: flex; justify-content: center; margin-bottom: 16px; filter: drop-shadow(0 8px 18px rgba(94, 68, 42, 0.16)); }
.auth-card h2 { margin: 0; text-align: center; font-size: 25px; font-weight: 700; color: var(--ink); }
.auth-desc { margin: 8px 0 22px; text-align: center; color: var(--muted); font-size: 12.5px; }
.auth-tabs { position: relative; display: flex; border-bottom: 1px solid var(--line); margin-bottom: 22px; }
.auth-tabs button { flex: 1; padding: 11px 0 12px; border: 0; background: none; color: var(--muted); font-size: 13.5px; font-weight: 600; cursor: pointer; transition: color 0.18s; }
.auth-tabs button.active { color: var(--brand-deep); }
.tab-ink { position: absolute; bottom: -1px; left: 0; width: 50%; height: 2px; border-radius: 2px; background: linear-gradient(90deg, var(--brand), #ffab74); transition: transform 0.24s ease; }
.tab-ink.right { transform: translateX(100%); }

.field { display: flex; align-items: center; gap: 10px; height: 48px; margin-bottom: 14px; padding: 0 14px; border: 1px solid var(--line-strong); border-radius: 10px; background: var(--surface-soft); transition: border-color 0.18s, box-shadow 0.18s, background 0.18s; }
.field:focus-within { border-color: var(--brand); background: #fff; box-shadow: 0 0 0 3px var(--brand-soft); }
.field-icon { width: 17px; height: 17px; flex: 0 0 auto; color: var(--muted); }
.field input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--ink); font-size: 13.5px; }
.field input::placeholder { color: #a9a094; }
.eye-btn { border: 0; background: none; color: var(--muted); font-size: 11px; cursor: pointer; }
.auth-error { margin: 2px 0 10px; padding: 8px 11px; border: 1px solid #f0c7bf; border-radius: 8px; background: #fff4f1; color: #b4473c; font-size: 12px; }
.auth-hint { margin: 6px 0 12px; color: var(--muted); font-size: 11px; }
.submit-btn { display: flex; align-items: center; justify-content: center; gap: 9px; width: 100%; height: 48px; border: 0; border-radius: 10px; background: linear-gradient(100deg, var(--brand-deep), var(--brand) 55%, #ffab74); color: #fff; font-size: 14.5px; font-weight: 700; letter-spacing: 0.06em; box-shadow: 0 12px 26px rgba(242, 118, 59, 0.3); cursor: pointer; transition: transform 0.16s, box-shadow 0.16s; }
.submit-btn:hover:not(:disabled) { transform: translateY(-2px); box-shadow: 0 14px 26px rgba(242, 118, 59, 0.36); }
.submit-btn:disabled { opacity: 0.65; cursor: wait; }
.submit-btn svg { width: 18px; height: 18px; }
.auth-switch { margin: 18px 0 0; text-align: center; color: var(--muted); font-size: 12.5px; }
.auth-switch button { border: 0; background: none; color: var(--brand-deep); font-size: 12.5px; font-weight: 700; cursor: pointer; }
.demo-hint { margin-top: 20px; padding: 9px 12px; border: 1px dashed var(--line-strong); border-radius: 9px; background: var(--surface-soft); color: var(--muted); font-size: 11px; text-align: center; }
.auth-copyright { position: absolute; bottom: 20px; margin: 0; color: #b3a99c; font-size: 10.5px; letter-spacing: 0.04em; }

@media (max-width: 1000px) {
  .auth-hero { flex-basis: 48%; }
  .auth-panel { flex-basis: 52%; min-width: 400px; padding: 24px; }
  .auth-card { width: min(100%, 380px); }
  .hero-cards { gap: 9px; }
  .hero-card { padding: 10px 13px; }
}
@media (max-width: 760px) {
  .auth-hero { display: none; }
  .auth-panel { flex: 1 1 100%; min-width: 0; }
}
</style>
