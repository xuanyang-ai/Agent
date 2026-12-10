<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { NConfigProvider, dateZhCN, zhCN } from 'naive-ui'
import type { GlobalThemeOverrides } from 'naive-ui'
import TravelChatView from './views/TravelChatView.vue'
import TransportManagement from './views/TransportManagement.vue'
import AttractionView from './views/AttractionView.vue'
import UserManagement from './views/UserManagement.vue'
import ModelManagement from './views/ModelManagement.vue'
import GuideLibrary from './views/GuideLibrary.vue'
import ItineraryList from './views/ItineraryList.vue'
import FoodGuide from './views/FoodGuide.vue'
import HotelLink from './views/HotelLink.vue'
import AuthView from './views/AuthView.vue'
import { currentUser, logout as logoutRequest } from './api/auth'
import { clearAuth, readAuthToken, saveAuth, type AuthUser } from './utils/auth'

/** 米白暖底 + 橙珊瑚主色；具体色值集中在 styles/global.css。 */
const themeOverrides: GlobalThemeOverrides = {
  common: {
    primaryColor: '#f2763b',
    primaryColorHover: '#ff8a50',
    primaryColorPressed: '#e15f27',
    primaryColorSuppl: '#ff8a50',
    borderRadius: '10px',
    fontFamily: "'PingFang SC', 'Microsoft YaHei', 'Helvetica Neue', Arial, sans-serif",
  },
}

/** 七个模块用 v-show 切换：保留各页状态，返回对话时不重新请求。 */
const activeView = ref<
  | 'chat' | 'transport' | 'attraction' | 'users' | 'models' | 'guides' | 'itineraries'
  | 'food' | 'hotel'
>('chat')

const checking = ref(true)
const authed = ref(false)
const user = ref<AuthUser | null>(null)

onMounted(async () => {
  if (!readAuthToken()) {
    checking.value = false
    return
  }
  try {
    user.value = await currentUser()
    authed.value = true
  } catch {
    clearAuth()
  } finally {
    checking.value = false
  }
})

function onAuthenticated(next: AuthUser, token: string): void {
  saveAuth(token, next)
  user.value = next
  authed.value = true
  activeView.value = 'chat'
}

async function onLogout(): Promise<void> {
  try {
    await logoutRequest()
  } catch {
    // 退出接口不可用时仍清除本地登录态
  }
  clearAuth()
  user.value = null
  authed.value = false
  activeView.value = 'chat'
}
</script>

<template>
  <NConfigProvider :theme-overrides="themeOverrides" :locale="zhCN" :date-locale="dateZhCN">
    <div v-if="checking" class="auth-checking">正在恢复登录状态…</div>
    <AuthView v-else-if="!authed" @success="onAuthenticated" />
    <template v-else>
      <TravelChatView
        v-show="activeView === 'chat'"
        :current-user="user"
        @open-transport="activeView = 'transport'"
        @open-attraction="activeView = 'attraction'"
        @open-users="activeView = 'users'"
        @open-models="activeView = 'models'"
        @open-guides="activeView = 'guides'"
        @open-itineraries="activeView = 'itineraries'"
        @open-food="activeView = 'food'"
        @open-hotel="activeView = 'hotel'"
        @logout="onLogout"
      />
      <TransportManagement v-show="activeView === 'transport'" @back="activeView = 'chat'" />
      <AttractionView v-show="activeView === 'attraction'" @back="activeView = 'chat'" />
      <UserManagement v-show="activeView === 'users'" @back="activeView = 'chat'" />
      <ModelManagement v-show="activeView === 'models'" @back="activeView = 'chat'" />
      <GuideLibrary v-show="activeView === 'guides'" @back="activeView = 'chat'" />
      <ItineraryList v-show="activeView === 'itineraries'" @back="activeView = 'chat'" />
      <FoodGuide v-show="activeView === 'food'" @back="activeView = 'chat'" />
      <HotelLink v-show="activeView === 'hotel'" @back="activeView = 'chat'" />
    </template>
  </NConfigProvider>
</template>

<style scoped>
.auth-checking {
  display: flex; align-items: center; justify-content: center; height: 100dvh;
  color: var(--muted); font-size: 13px; letter-spacing: 0.04em;
}
</style>
