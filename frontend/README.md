# 智游Agent助手 · 前端

Vue 3 + TypeScript + Vite + Naive UI，白底黑字的三栏工作台界面。

## 启动

```powershell
Copy-Item .env.example .env
npm ci
npm run dev        # http://localhost:5173
npm run build      # vue-tsc 类型检查 + 生产构建
```

环境变量：

- `VITE_API_BASE_URL`：后端地址，默认 `http://127.0.0.1:8000/api/v1`（代码内置同值回退）。
- `VITE_API_TOKEN`：仅当后端配置 `API_AUTH_TOKEN` 时填写。

## 结构

| 文件 | 作用 |
| --- | --- |
| `src/views/TravelChatView.vue` | 三栏布局、会话/任务编排、SSE 事件处理与工作台联动 |
| `src/components/TaskSidebar.vue` | 左侧任务列表（切换 / 新建 / 重命名 / 删除） |
| `src/components/ChatBox.vue` | 中间问答框、「提交任务」、停止生成、底部当前模型名称 |
| `src/components/AgentWorkspace.vue` | 右侧工作台（目的地信息 / 景点 / 酒店 / 交通） |
| `src/components/MessageItem.vue` | 用户与助手消息气泡、流式进度、待补充标签 |
| `src/components/TravelPlanCard.vue` | 逐日行程卡片、Markdown 导出与复制 |
| `src/api/travel.ts` | REST 与 SSE 客户端 |
| `src/types/travel.ts` | 与后端 `app/schemas/travel.py` 对齐的类型 |
| `src/styles/global.css` | 全局白底黑字主题 |

容器部署见 `frontend/Dockerfile` 与 `frontend/nginx.conf`，nginx 反代 `/api/` 并关闭缓冲以支持 SSE。
