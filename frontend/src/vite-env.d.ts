/// <reference types="vite/client" />

/** 自定义环境变量类型；后端地址与可选 Token 统一从 .env 读取。 */
interface ImportMetaEnv {
  readonly VITE_API_BASE_URL: string
  readonly VITE_API_TOKEN?: string
}
