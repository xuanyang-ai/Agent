import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  // 不启用脚手架遗留的 devtools 集成：其 inspect 插件会在 dev 启动时清理
  // node_modules/.vite/devtools/inspect，部分 IDE 环境会拦截删除操作导致 dev server 崩溃
  plugins: [vue()],
  server: {
    // 同时监听 IPv4 / IPv6，保证 localhost 与 127.0.0.1 都能访问
    host: true,
    port: 5173,
    strictPort: true,
    watch: {
      ignored: ['**/node_modules/**', '**/dist/**', '**/.edge-check/**'],
    },
  },
  build: {
    rollupOptions: {
      output: {
        // 把 Naive UI 及其运行时依赖拆成独立 chunk，主业务 chunk 更小
        manualChunks(id: string) {
          if (
            id.includes('node_modules/naive-ui/') ||
            id.includes('node_modules/@css-render/') ||
            id.includes('node_modules/vueuc/') ||
            id.includes('node_modules/vooks/') ||
            id.includes('node_modules/seemly/') ||
            id.includes('node_modules/evtd/') ||
            id.includes('node_modules/vdirs/') ||
            id.includes('node_modules/date-fns/') ||
            id.includes('node_modules/lodash-es/')
          ) {
            return 'ui-vendor'
          }
          if (id.includes('node_modules/vue/') || id.includes('node_modules/@vue/')) {
            return 'vue-vendor'
          }
          return undefined
        },
      },
    },
  },
})
