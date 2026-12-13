# 智游Agent助手

前后端分离的 AI 旅游规划 Agent。后端 FastAPI + LangGraph，前端 Vue 3 + TypeScript + Vite + Naive UI；
默认调用 **DeepSeek（`deepseek-flash`）**，使用**标准 function calling + ReAct** 规划行程，
并带**跨轮工具缓存与对话缓存**，避免重复/相似提问造成重复调用。

界面为米白暖底 + 橙珊瑚主色的三栏工作台：左侧任务列表、中间对话与逐字流式回复、
右侧 Agent 工作台；另含交通查询、景点介绍、美食、酒店、用户/模型管理、攻略库与行程单模块。

## 1. 快速开始

```powershell
# 后端（Python 3.12+；本机依赖装在 D:\conda\envs\ai）
Copy-Item .env.example .env          # 已有 .env 可跳过
& 'D:\conda\envs\ai\python.exe' -m pip install -r requirements.txt
& 'D:\conda\envs\ai\python.exe' -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
# 若终端已激活 ai 环境，也可直接：python -m uvicorn app.main:app --reload

# 前端（另一个终端）
cd frontend
Copy-Item .env.example .env
npm ci
npm run dev                          # http://localhost:5173

# 或者一键容器启动
docker compose up --build            # 后端 :8000，前端 :8080
```

密钥**不需要写进代码或 `.env`**：系统环境变量 `deepseek` 会被自动读取（也可用
`LLM_API_KEY` / `DEEPSEEK_API_KEY` 覆盖）。离线、无 Key、不消耗额度时：

```powershell
$env:LLM_PROVIDER='mock'
python -m uvicorn app.main:app --reload
```

已实测真实模型：`LLM_PROVIDER=deepseek`、`LLM_MODEL=deepseek-flash`、
`LLM_BASE_URL=https://api.deepseek.com` 下，普通回复与 `chat_with_tools` 的
function calling 均成功，完整 Agent 一轮返回 `status=done` 与 3 天结构化行程。

## 2. 目录结构

```text
Travel_agent/
├── app/
│   ├── main.py                    # FastAPI 应用工厂、中间件、统一异常
│   ├── config.py                  # 配置单例（LLM / 缓存 / 数据源）
│   ├── agent/
│   │   ├── graph.py               # LangGraph 四节点图与运行入口
│   │   ├── nodes.py               # 参数收集、校验追问、方案整理与反思
│   │   ├── react_node.py          # ★ ReAct 生成节点：工具/对话缓存、增量生成
│   │   ├── tools.py               # ★ function calling 工具定义、执行器、TTL 缓存
│   │   ├── cache.py               # ★ 对话缓存、关键信息签名、强制刷新识别
│   │   ├── prompts.py             # system prompt 与上下文拼装
│   │   └── state.py               # 状态与 SSE 事件桥
│   ├── api/v1/                    # travel / transport / attraction / auth / life / admin
│   ├── schemas/  services/  data/  utils/
├── frontend/src/                  # api / components / views / types / styles
├── tests/
│   ├── demo_common.py             # 两个 demo 共用的离线夹具与统计口径
│   ├── test_demo_1_tool_cache.py  # ★ Demo 1：连续相同提问的工具缓存对比
│   ├── test_demo_2_incremental.py # ★ Demo 2：修改信息时的增量生成对比
│   └── test_*.py                  # 项目原有功能回归测试
├── .env.example / requirements.txt / Dockerfile / docker-compose.yml
└── README.md
```

## 3. 配置

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `LLM_PROVIDER` | `deepseek` | `deepseek` / `modelscope` / `openai` / `dashscope` / `qianfan` / `mock` |
| `LLM_MODEL` / `LLM_BASE_URL` | `deepseek-flash` / `https://api.deepseek.com` | 模型名显示在前端中间栏底部 |
| 系统环境变量 `deepseek` | — | 真实密钥，优先级最高；不落盘、不硬编码 |
| `LLM_API_KEY` / `DEEPSEEK_API_KEY` | 空 | 可选的显式密钥来源 |
| `AGENT_CACHE_MODE` | `incremental` | `incremental`=工具+对话缓存；`full`=关闭缓存、每轮全量重跑（demo 对照基线） |
| `AGENT_MAX_TOOL_ROUNDS` | `6` | 单次请求内工具决策轮次上限，防无限调用 |
| `AGENT_TOOL_CACHE_TTL` | `1800` | 天气 TTL；POI/图谱 86400s、班次 600s |
| `AMAP_WEB_API_KEY` | 空 | 留空走内置知识库；填写后天气 / POI 工具返回高德真实数据 |
| `TRANSPORT_TOOL_ENABLED` | `false` | 授权交通接口开关；未启用返回 `enabled=false`，绝不虚构车次 |
| `GRAPH_RAG_ENABLED` | `true` | 攻略知识图谱检索 |
| `SESSION_BACKEND` / `DATA_DIR` | `sqlite` / `data/` | 会话与 SQLite 持久化 |
| `API_AUTH_TOKEN` / `RATE_LIMIT_PER_MINUTE` | 空 / `120` | 可选鉴权与单 IP 限流 |
| `VITE_API_BASE_URL` / `VITE_API_TOKEN` | `http://127.0.0.1:8000/api/v1` / 空 | 前端后端地址与可选 Token |

## 4. Agent 流程

```text
START → collect_info → validate_and_complete ──信息不全──> 追问 → END
                              │ 信息完整
                              ↓
                   react_generate_itinerary → format_output → END
```

`react_generate_itinerary` 是标准 OpenAI function calling 循环：

```text
system(行程 JSON 规范 + ReAct 规范) + user(PARAMS_JSON)
  → assistant(Thought + tool_calls) → tool(Observation) → 下一轮思考
  → chat_stream 输出结构化行程 JSON
```

四个工具与缓存 key（只放真正影响结果的字段）：

| 工具 | 实现 | key 字段 | TTL |
| --- | --- | --- | --- |
| `get_weather` | `AmapService.weather` | destination, start_date | 1800s |
| `search_pois` | `AmapService.search_pois` | destination, preferences, `indoor`（由天气观测推导） | 86400s |
| `search_guides` | `graph_service.travel_context` | destination, preferences | 86400s |
| `search_trains` | `transport_tool.query` | departure_city, destination, start_date | 600s |

`budget` / `travelers` / `days` 不进入任何工具 key；换目的地会自然改变所有含
`destination` 的 key，实现依赖感知的失效，无需手工维护级联失效表。

缓存决策（`app/agent/cache.py` + `react_node.py`）：

| 情况 | 行为 | 工具调用 | 模型轮次 |
| --- | --- | --- | --- |
| 用户明确说「重新查询 / 重新生成 / 刷新」 | 清空工具缓存与本会话对话记录，走完整 ReAct | 全部重查 | 完整轮次 |
| 相同提问或关键信息未变的相似提问 | 命中对话缓存，直接复用上轮结果 | 0 | 0 |
| 只改预算 / 人数 / 天数 | 增量生成：复用工具观测，只重新生成方案 | 0 | 1 |
| 改日期 / 目的地 / 偏好 | 完整 ReAct，但工具缓存只让失效的 key 重查 | 部分重查 | 完整轮次 |
| `AGENT_CACHE_MODE=full` | 关闭两类缓存，每轮全量重查重生成 | 全部重查 | 完整轮次 |

## 5. 接口与 SSE 事件

统一前缀 `/api/v1`，主要端点：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/travel/meta` | 当前模型、缓存模式与运行时能力 |
| GET/POST | `/travel/sessions` | 任务列表 / 新建任务 |
| POST | `/travel/sessions/{id}/messages` | 提交任务（非流式兜底，返回 `agent_metrics` / `tool_trace`） |
| POST | `/travel/sessions/{id}/messages/stream` | 提交任务（SSE 流式） |
| GET | `/travel/sessions/{id}/plan`、`/context`、`/messages` | 结构化行程 / 任务上下文 / 历史对话 |
| GET | `/travel/workspace?destination=成都` | 右侧工作台简报 |
| GET/POST | `/transport/schedules`、`/attractions`、`/admin/*` | 交通、景点与管理模块 |

SSE 事件：`status`、`destination`、`token`、`reply_delta`、`clarification`、
`reflection`、`extra_prompt`、`graph_context`、`plan`、`error`、`done` 保持不变，新增：

| event | 说明 |
| --- | --- |
| `react_thought` | 第 N 轮 Thought，前端显示在进度条 |
| `tool_call` | 标准 tool_calls 的一次调用，前端建轨迹条目 |
| `tool_result` | Observation 回灌；`cache` = `miss` / `hit` / `stale` |
| `agent_metrics` | 本轮真实工具调用、命中、决策模式与模型轮次 |

前端据此展示工具调用轨迹卡（轮次 / 工具 / 命中或重查 / 结果摘要），
并把原先硬编码的「查询次数」替换为真实统计；非流式兜底路径同样可用。

## 6. 验证

```powershell
python -m compileall -q app tests
python -m unittest discover -s tests -v   # 回归测试（demo 在 mock 导入顺序下自动跳过）
python tests/test_demo_1_tool_cache.py    # Demo 1：真实 DeepSeek + 对比表
python tests/test_demo_2_incremental.py  # Demo 2：真实 DeepSeek + 对比表
cd frontend; npm run build                # vue-tsc 类型检查 + 生产构建
```

**两个 demo 全部使用真实模型**，不使用任何 mock：LLM 走默认 `deepseek` / `deepseek-flash`，
密钥读系统环境变量 `deepseek`；工具走项目真实实现（无高德 Key 时按项目语义降级，调用照样计数）。
请求经由真实 API 路径 `/messages/stream`，统计来自后端 SSE 事件与最终 `plan`。
因此 demo 较慢（各约 4–9 分钟），CI 未配置 `DEEPSEEK_API_KEY` secret 时会自动跳过而非用 mock 代替。

**两个测试文件分别测什么**

| 文件 | 场景 | 对照 | 核心结论 |
| --- | --- | --- | --- |
| `test_demo_1_tool_cache.py` | 连续多次询问相同信息（首次 → 相同 → 强制重新查询） | `full` 每轮全量重查 vs `incremental` 工具/对话缓存 | 相同提问不重复调用工具与模型，强制刷新时重新走完整流程 |
| `test_demo_2_incremental.py` | 第二轮修改某个信息（只改预算 / 换目的地，走信息卡 `refine` 提交） | 全量重生成 vs 只针对修改信息生成 | 未修改的信息从缓存获取；换目的地时只重查依赖该字段的工具 |

**对比结果在哪看**：表格由 `tearDownClass` 打印，终端执行脚本或在 PyCharm 里直接右键运行测试文件
都会输出：每个工具调用次数（表 1-1 / 2-1）、逐轮调用与耗时（表 1-2 / 2-2）、
改动前后汇总（表 1-3 / 2-3）及结论行；静态版本见第 7 章，CI 也会把对比表写进构建日志。
耗时是真实模型的端到端墙钟时间（含推理、SSE 流式与反思），每次运行略有波动。

## 7. 两个测试 demo 与改动对比结果

### 7.1 统计口径（真实 DeepSeek）

两个 demo 均使用真实模型与真实工具实现，走真实 `/messages/stream` 路径。
后端 `tool_result` 事件按工具名分别计：`miss` / `stale` = 真实调用，`hit` = 命中缓存（未发起调用）；
耗时为每轮请求的端到端墙钟时间（含模型推理、SSE 流式与反思）；结果取最终 `plan` 的预算、目的地与首日景点。
`AGENT_CACHE_MODE=full` 为改动前（每轮重新调用工具并完整生成），`incremental` 为改动后。
真实模型每次的输出与耗时略有波动，因此**改动前后的具体数值以运行输出的表格为准**。

### 7.2 运行后会看到什么

| 表格 | 内容 |
| --- | --- |
| 表 1-1 / 2-1 | 每个工具（`get_weather` / `search_pois` / `search_guides` / `search_trains`）的真实调用次数 |
| 表 1-2 / 2-2 | 逐轮：工具真实调用、缓存命中、决策模式、模型轮次、本轮耗时(s)、预算、首日景点 |
| 表 1-3 / 2-3 | 改动前后汇总：调用数、模型轮次、缓存命中、累计耗时(s) |
| 结论行 | 合计调用数与降幅、缓存与强制刷新行为说明 |

表格由 `tearDownClass` 打印，终端运行脚本、PyCharm 右键运行测试文件、CI 日志都会输出；
格式已是 Markdown，可直接粘进交付文档。

### 7.3 一次真实模型实测：Demo 1（2026-12-13，deepseek-flash）

场景：首次提问 → 相同提问 → 强制重新查询。真实模型的工具决策有波动，
`search_trains` 本轮未被模型选中，`search_pois` 有一轮被重复调用，故数字不再固定为 4 次/轮。

**表 1-1 每个工具的真实调用次数（3 轮累计）**

| 工具 | 改前 `full` | 改后 `incremental` | 工具结果示例 |
| --- | --- | --- | --- |
| `get_weather` | 3 | **2** | 未配置高德 Key，按语义降级 |
| `search_pois` | 4 | **3** | 常规 POI 0 个 |
| `search_guides` | 3 | **2** | 28 实体 / 40 关系 |
| `search_trains` | 0 | 0 | 本轮模型未选择该工具 |

**表 1-2 逐轮调用次数、命中、耗时与结果**

| 模式 | 请求 | 真实调用 | 缓存命中 | 决策 | 模型轮次 | 本轮耗时(s) | 预算 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| full | 首次提问 | 3 | 0 | full | 4 | 45.50 | 3000 元 |
| full | 相同提问 | 4 | 0 | full | 4 | 40.54 | 3000 元 |
| full | 强制重新查询 | 3 | 0 | full | 4 | 43.91 | 3000 元 |
| incremental | 首次提问 | 3 | 0 | cache | 4 | 45.79 | 3000 元 |
| incremental | 相同提问 | **0** | **3** | conversation_hit | **0** | **1.29** | 3000 元 |
| incremental | 强制重新查询 | 4 | 0 | cache | 4 | 50.33 | 3000 元 |

**表 1-3 改动前后汇总**

| 模式 | 工具真实调用 | 模型轮次 | 缓存命中 | 累计耗时(s) |
| --- | --- | --- | --- | --- |
| full（改前） | 10 | 12 | 0 | 129.95 |
| incremental（改后） | **7** | **8** | 3 | **97.41** |

最显著的一轮是**相同提问：45 秒 / 4 轮模型 / 3-4 次工具 → 1.29 秒 / 0 轮模型 / 0 次工具**，
回复结果一致；强制重新查询时自动重新走完整流程（4 次工具、50 秒）。

### 7.4 预期结论（工程判断）

- **连续相同提问**：改前每轮全量重查；改后第 2 次起命中对话缓存，0 次工具调用、0 次模型调用，
  回复结果一致；用户明确说「重新查询 / 重新生成」时自动清空缓存并重新走完整流程。
- **只改预算 / 人数 / 天数**：这些字段不进入任何工具 key，未修改的信息全部从缓存获取，
  只重新生成方案（0 次工具调用、1 次模型调用）；换目的地时依赖 `destination` 的工具必须重查，
  改动前后调用次数相同 —— 缓存不会伪造收益。
- 增量模式的价值是「按依赖精确失效」，而不是笼统地少调工具；`full` 保留为可随时切换的对照基线。

## 8. 工程说明与排障

- **开箱即用**：未配 LLM Key 时启动日志告警；`LLM_PROVIDER=mock` 可跑通全流程；前端 API 地址有内置回退。
- **合规**：12306 / 高铁管家无免授权公开接口，`search_trains` 只在配置授权接口后返回真实班次，
  未启用时明确 `enabled=false`；图谱与内置知识库为本地数据，不抓取第三方站点。
- **健壮性**：`AGENT_MAX_TOOL_ROUNDS` 防死循环；工具异常降级为 `enabled=false` 不中断本轮；
  模型输出经 JSON 容错、一次修复与结构清洗；外部调用失败静默降级。
- **真实模型兼容**：DeepSeek thinking 模式要求回传的 `assistant` 消息带 `reasoning_content`，
  因此 `chat_with_tools` 会保留该字段、ReAct 循环与缓存观测回灌时一并带上；
  若流式只返回推理内容而没有 `delta.content`，会用一次非流式补生成，再兜底复用缓存方案，
  保证「更新信息并优化方案」这类请求始终能收到 `plan` / `done`，不会出现点了没反应。
- **部署**：`docker compose up --build` 默认 DeepSeek + `incremental`，通过 `${deepseek}` 把系统环境变量
  传入容器；`frontend/nginx.conf` 关闭缓冲以支持 SSE。
- **信息卡「更新信息并优化方案」**：该按钮走 `profile` + `mode=refine` 的 SSE 请求；
  前端在旧流未收尾时会先中止旧请求再发起本次点击，旧卡即时禁用，避免静默忽略；
  后端对缓存复用轮次跳过额外 LLM 反思、对不完整流式 JSON 在生成节点补生成/复用缓存方案，
  并在出错时仍发 `done`，因此不会再出现「点了没反应」或停在「执行中」。
  未修改的信息由工具/对话缓存提供，只针对改动字段重新生成。
- **排障**：`502 / llm_error` 检查 `LLM_PROVIDER / LLM_MODEL` 与系统环境变量 `deepseek`；
  工作台一直显示「等待识别目的地」检查 SSE `destination` 事件；前端连不上后端检查 `VITE_API_BASE_URL`。
- **解释器/环境**：`conda env list` 显示 `ai -> D:\conda\envs\ai`，而系统默认 `uvicorn` 来自
  `D:\Anaconda\Scripts\uvicorn.exe`（base，未装项目依赖），直接跑会报
  `ModuleNotFoundError: No module named 'fastapi'`；请用上面的完整解释器路径或激活 `ai` 环境。
  PyCharm 里「类型=Conda + 选择 ai」可能因 `envs_dirs` 指向 `D:\conda\envs` 而显示「无解释器」：
  改用「系统解释器 / 现有环境」并手动指定 `D:\conda\envs\ai\python.exe` 即可。
- **本地残留**：`frontend/node_modules.broken*` 是历史依赖副本，已加入 `.gitignore` 不进入交付；
  本机安全策略阻止了自动批量删除，可在交付前手动移除。`frontend/dist/` 为构建产物，可随时 `npm run build` 重建。
