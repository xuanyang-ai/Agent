# 智游Agent助手

前后端分离的 AI 旅游规划 Agent。后端 FastAPI + LangGraph + ModelScope（OpenAI 兼容协议），前端 Vue 3 + TypeScript + Vite + Naive UI，界面为米白暖底 + 橙珊瑚主色的三栏工作台。

> 当前版本 `0.3.0`：三栏界面（任务列表 / 问答 / Agent 工作台）、模型名称展示、目的地简报、SQLite 会话持久化、任务增删改、可选鉴权与限流、自动化测试与容器化部署均已接通。

## 1. 界面布局与配色

| 区域 | 内容 |
| --- | --- |
| 左上角 | 圆形**卡通小羊**标识 + 品牌名「智游Agent助手」，顶栏带橙色细边 |
| 左侧 | **任务列表**：所有询问记录（首条提问自动作为任务标题），支持切换、新建、重命名、删除；**选中任务为橙色背景 + 橙色左边条** |
| 顶栏 | 小羊品牌 + **居中且加大**的模块导航：「对话规划」「交通查询」「景点介绍」，后面预留后续模块插位 |
| 中间 | **用户询问与模型回答框**：左右两栏等宽且收窄使聊天框更宽；用户直接在底部「提交任务」聊天框提问，信息齐全即生成初版计划；每轮方案后在**对话里**出现可修改的基础信息卡与额外信息输入框（同行人年龄、节奏偏好、必去景点、忌口、交通偏好等，不填的不纳入思考），改一次或补一次都会重新思考、与上一版反思对比并择优；回复逐字流式输出 + 结构化行程卡 + 方案对比卡。消息区白色背景，用户消息浅青色气泡，Agent 头像橙色边框 |
| 交通查询界面 | 全宽表格页：出发/到达城市、交通方式、班次号、日期（今天起一周）筛选；每页 10 行、底部分页；飞机/高铁/动车/大巴用不同颜色边框与字体区分；每行可编辑、删除；顶部可新增班次，按钮均为中文；固定列宽 + 左右对称留白 |
| 景点介绍界面 | 输入城市或省份 + 8 类景点类型下拉筛选，查询旁有「清空」；主体按**每行 4 张**展示景点卡片（名称、真实代表图片或类型 SVG 插画、类型、推荐指数），点击卡片在右侧查看详细介绍、看点亮点、推荐游玩指数（进度条 + 星级）、**箭头串联的游玩路线**、行前提示与建议时长。知识库覆盖**全国 34 个省级行政区**，未收录地区给出明确标注的通用建议 |
| 右侧 | **Agent 工作台**：识别到旅游地点后，展示当前任务上下文、目的地信息、景点概况、酒店建议、交通、美食与贴士，标签使用橙 / 绿 / 蓝 / 琥珀等柔和配色 |

配色集中在 `frontend/src/styles/global.css`：米白底 `--bg-app`、橙珊瑚 `--brand`、绿色 / 蓝色 / 琥珀 / 紫色浅色标签；正文保持深色文字。智能体回复中 `Day1 / 第 2 天` 等行自动加粗；行程卡片里 `DAY 01/02` 加粗，景点 / 餐饮 / 交通 / 提示小标识分别填充蓝 / 琥珀 / 绿 / 紫浅色。

窄屏（≤1120px）右侧工作台变为抽屉，≤760px 左侧任务列表也变为抽屉，由顶栏按钮切换。

## 2. 目录结构

```text
AI_Program/
├── app/
│   ├── main.py                # 应用工厂、CORS、日志、限流 / 可选鉴权、统一异常
│   ├── config.py              # 读取 .env，模型展示名、数据目录等配置
│   ├── exceptions.py
│   ├── agent/                  # LangGraph 四节点 Agent（state / nodes / graph / prompts）
│   ├── api/v1/travel.py       # 任务、对话、SSE、方案、历史、元信息、工作台接口
│   ├── api/v1/transport.py    # 交通查询：班次筛选、分页与增删改
│   ├── api/v1/attraction.py   # 景点介绍：城市 / 类型筛选与景点列表
│   ├── schemas/travel.py      # 请求 / 响应 / 行程 / 工作台 Pydantic 模型
│   ├── schemas/transport.py   # 交通班次请求 / 响应模型
│   ├── schemas/attraction.py  # 景点卡片 / 详情 / 筛选项模型
│   ├── services/
│   │   ├── llm_service.py        # ModelScope / OpenAI 兼容协议 + mock
│   │   ├── amap_service.py       # 高德 POI / 天气（可选增强）
│   │   ├── session_store.py      # SQLite 持久化 + 内存实现
│   │   ├── transport_store.py    # 交通班次 SQLite / 内存存储 + 演示数据
│   │   ├── attraction_service.py # 景点知识库检索、类型筛选与通用兜底
│   │   └── destination_service.py# 目的地简报：知识库 + 高德 + 可选 LLM
│   ├── data/destinations.json # 内置目的地知识库（12 个城市）
│   ├── data/attractions.json  # 城市景点知识库（12 城 / 173 个景点）
│   ├── data/province_attractions.json # 省级景点知识库（31 个省级行政区）
│   └── utils/logger.py
├── frontend/
│   ├── src/
│   │   ├── views/TravelChatView.vue      # 三栏布局与状态编排（流式回复 / 表单交互）
│   │   ├── views/TransportManagement.vue # 交通查询界面（筛选 / 分页 / 增删改）
│   │   ├── views/AttractionView.vue      # 景点介绍界面（城市 / 类型 / 四列卡片 / 详情）
│   │   ├── api/attraction.ts  types/attraction.ts  utils/attractionImage.ts
│   │   ├── components/TripInfoCard.vue   # 对话内可修改基础信息 + 额外信息卡
│   │   ├── components/TaskSidebar.vue    # 左侧任务列表
│   │   ├── components/ChatBox.vue        # 中间问答 + 提交任务 + 模型名称
│   │   ├── components/AgentWorkspace.vue # 右侧工作台
│   │   ├── components/SheepLogo.vue     # 卡通小羊标识 / 助手头像
│   │   ├── components/MessageItem.vue / TravelPlanCard.vue
│   │   ├── utils/export.ts             # 对话 / 行程 Markdown 导出
│   │   ├── api/  types/  styles/
│   ├── Dockerfile / nginx.conf
│   └── package.json
├── tests/test_api.py          # unittest 回归测试（mock 模型，不联网）
├── .github/workflows/ci.yml   # 后端测试 + 前端构建
├── Dockerfile / docker-compose.yml
├── .env.example / requirements.txt
└── README.md
```

运行时数据写入 `data/travel.db`（SQLite，启动时自动创建；`data/` 与 `*.db*` 已在 `.gitignore` 中忽略）。

## 3. 本地启动

后端（Python 3.12，README 假定 conda 环境 `ai`）：

```powershell
Copy-Item .env.example .env      # 已有 .env 可跳过
& 'D:\conda\envs\ai\python.exe' -m pip install -r requirements.txt
& 'D:\conda\envs\ai\python.exe' -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

前端：

```powershell
cd frontend
Copy-Item .env.example .env      # 已有 .env 可跳过
npm ci
npm run dev                     # http://localhost:5173
```

无网络 / 不消耗额度时用本地模拟模型跑通全流程：

```powershell
$env:LLM_PROVIDER='mock'
& 'D:\conda\envs\ai\python.exe' -m uvicorn app.main:app --reload
```

## 4. 配置项

| 变量 | 说明 / 默认值 |
| --- | --- |
| `APP_NAME` / `APP_VERSION` | `智游Agent助手` / `0.3.0` |
| `APP_ENV` | `development` 时 CORS 放行任意 Origin；`production` 使用 `CORS_ORIGINS` 白名单 |
| `LLM_PROVIDER` | `modelscope` / `openai` / `dashscope` / `qianfan` / `mock` |
| `LLM_MODEL` / `LLM_BASE_URL` / `LLM_API_KEY` | 当前实测 `deepseek-ai/DeepSeek-V4.1-Flash-1017`、`https://api-inference.modelscope.cn/v1`；模型名会显示在前端中间栏底部 |
| `LLM_MAX_TOKENS` | `8192`，避免多天行程 JSON 被截断 |
| `AMAP_WEB_API_KEY` | 留空时工作台使用内置知识库；填写后追加真实 POI 与天气 |
| `SESSION_BACKEND` | `sqlite`（默认持久化）/ `memory`（无状态联调与测试） |
| `DATA_DIR` | 留空使用项目根目录下的 `data/` |
| `DESTINATION_USE_LLM` | `false`；知识库未收录的城市是否调用 LLM 生成简报 |
| `API_AUTH_TOKEN` | 留空关闭鉴权；填写后前端需配置相同的 `VITE_API_TOKEN` |
| `RATE_LIMIT_PER_MINUTE` | `120`，单 IP 滑动窗口；`0` 关闭 |
| `VITE_API_BASE_URL` | 前端后端地址，默认 `http://127.0.0.1:8000/api/v1`（代码内置同值回退） |
| `VITE_API_TOKEN` | 可选，与后端 `API_AUTH_TOKEN` 一致 |
| `ATTRACTION_ONLINE_IMAGES` | 默认 `true`：按景点名在线查询真实代表图片（维基百科摘要接口优先、必应图片搜索兜底），带缓存与失败熔断；全部失败时前端回退到按类型生成的内联 SVG 插画，设为 `false` 可完全离线 |

真实密钥只放在 `.env`，已被 `.gitignore` 忽略。

## 5. 接口清单（前缀 `/api/v1`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/travel/meta` | 当前调用模型、LLM / 地图 / 存储状态（前端底部展示） |
| GET | `/travel/workspace?destination=成都&session_id=...` | 目的地工作台简报 |
| GET | `/travel/sessions` | 任务列表（按最近更新排序） |
| POST | `/travel/sessions` | 新建任务 |
| PATCH | `/travel/sessions/{id}` | 重命名任务 |
| DELETE | `/travel/sessions/{id}` | 删除任务及对话 |
| GET | `/travel/sessions/{id}/context` | 任务上下文（工作台顶部） |
| POST | `/travel/sessions/{id}/messages` | 提交任务（非流式兜底）；可带 `profile`（表单信息）与 `mode`（`chat`/`form`/`refine`） |
| DELETE | `/travel/sessions/{id}/messages` | 清空任务对话、参数与方案（回答框「清除」按钮，任务保留） |
| POST | `/travel/sessions/{id}/messages/stream` | 提交任务（SSE 流式） |
| GET | `/travel/sessions/{id}/plan` | 结构化行程 |
| GET | `/travel/sessions/{id}/messages` | 历史对话 |
| GET | `/health`、`/api/v1/health` | 健康检查 |
| GET | `/transport/options` | 交通管理筛选项（城市、方式、今天起 7 天日期） |
| GET | `/transport/schedules` | 班次分页查询（10 行/页，支持城市、方式、班次号、日期筛选） |
| POST | `/transport/schedules` | 新增班次 |
| PUT | `/transport/schedules/{id}` | 编辑班次 |
| DELETE | `/transport/schedules/{id}` | 删除班次 |
| GET | `/attractions/options` | 景点筛选项（34 个省级行政区、可查询地区、8 种类型、总数） |
| GET | `/attractions?city=&type=` | 按城市 / 类型查询推荐景点（含介绍、指数与路线） |
| POST | `/auth/register`、`/auth/login`、`/auth/logout` | 注册 / 登录 / 退出；用户名 3-20 位字母数字，密码 6-8 位，注册用户出现在用户管理 |
| GET | `/auth/me` | 用 `X-Auth-Token` 恢复登录态 |
| POST | `/admin/itineraries/batch-delete` | 批量删除行程单，body 为 `{"ids":[1,2]}` |

统一错误响应：`{"code","message","data","request_id"}`；401（鉴权）、429（限流）、422、404、502 均使用同一结构。

### SSE 事件

| event | data | 说明 |
| --- | --- | --- |
| `status` | `{node,status,message}` | 节点进度 |
| `destination` | `{destination,travel_params}` | **识别到目的地，前端据此加载右侧工作台** |
| `token` | `{delta}` | LLM 增量（行程 JSON，前端用来更新进度） |
| `reply_delta` | `{delta[, reset]}` | 可展示的流式回复增量；`reset=true` 表示清空草稿、开始逐字输出正式回复 |
| `clarification` | `{message,missing_fields}` | 信息不全时追问，前端高亮表单缺失项 |
| `reflection` | `{winner,reason,improvements,tradeoffs,advice,changes,previous,current}` | 新旧方案反思对比与择优结论 |
| `extra_prompt` | `{message,fields,profile}` | 每次出方案后在对话里生成可修改基础信息卡与额外信息输入项（不阻断结果） |
| `plan` | `{plan,reply}` | 最终结构化方案与自然语言摘要 |
| `error` / `done` | ... | 异常 / 本轮结束 |

### 工作台数据来源

1. `app/data/destinations.json` 内置知识库（离线可用，含 12 个热门城市的景点 / 住宿区域 / 交通 / 饮食）。
2. 配置高德 Key 后，`amap_service.enrich` 追加真实 POI 与实况天气。
3. 未收录城市返回明确标注的通用建议；`DESTINATION_USE_LLM=true` 时可改用大模型生成简报。
4. 所有外部调用失败都会静默降级，不影响对话与行程生成。

## 6. Agent 流程

```text
START → collect_info → validate_and_complete ──信息不全──> 追问 → END
                              │ 信息完整
                              ↓
                    generate_itinerary → format_output → END
```

必填信息：目的地、出发日期、天数、人数、预算、偏好。表单提交时直接采用用户填写值、跳过二次抽取；缺项走追问，首版后主动询问额外信息。修改任意信息（表单 `refine` 或自然语言修改）会带上参数差异重新生成，并由反思节点对上一版与新方案做 LLM 评审 + 预算规则兜底，选出最优方案后输出对比卡。模型输出经过三重 JSON 容错、一次 LLM 修复与结构清洗。

## 7. 验证

```powershell
# 后端语法 + 回归测试（30 项，mock 模型，不联网）
& 'D:\conda\envs\ai\python.exe' -m compileall -q app
& 'D:\conda\envs\ai\python.exe' -m unittest discover -s tests -v

# 前端类型检查 + 生产构建
cd frontend; npm run build

# 一键容器启动（默认 mock 模型，可覆盖环境变量）
docker compose up --build
```

覆盖点：健康检查、模型元信息、任务增删改查、清除对话、目的地工作台（已知 / 未知城市）、信息不全追问、完整方案与持久化、SSE 的 `status/destination/token/plan/done`、422/404 统一错误、CORS 预检。

## 8. 工程项说明

- **开箱即用**：前端 `VITE_API_BASE_URL` 有内置回退；后端未配 LLM 时启动日志告警，可切 `mock` 跑通全流程。
- **持久化**：`SqliteSessionStore` 基于标准库 `sqlite3`，无新增依赖；切换 `SESSION_BACKEND` 无需改 API。
- **安全**：可选 Bearer Token 鉴权 + 单 IP 每分钟限流；生产环境收敛 CORS 白名单。
- **测试 / 部署 / CI**：`tests/test_api.py`、`Dockerfile`、`docker-compose.yml`、`.github/workflows/ci.yml`。
- **一致性**：`LLM_MAX_TOKENS` 代码与文档统一为 8192；清除了 Vite 脚手架残留副本与未引用模板文件。
- **体验**：卡通小羊标识、橙珊瑚主题与柔和多色标签、选中任务橙色高亮、`DAY` 与类型小标识强化、回答框「导出 / 清除」、行程 Markdown 导出与复制、「停止生成」、任务重命名/删除、工作台抽屉适配窄屏。

## 9. 排障

- 前端提示无法连接后端：确认 8000 端口已启动、`VITE_API_BASE_URL` 指向 `/api/v1`、CORS 已放行。
- `npm run dev` 启动即崩溃 / 页面空白：早期 `vite.config.ts` 里的脚手架 `devtools` 配置会让 `@vitejs/devtools-vite` 在启动时清理 `node_modules/.vite/devtools/inspect`，部分 IDE 会拦截该删除操作导致 dev server 退出；现已移除该配置，如仍遇到可删除 `node_modules/.vite` 后重启。
- 生成接口返回 `502 / llm_error`：核对 `LLM_PROVIDER / LLM_MODEL / LLM_API_KEY`；ModelScope 模型 ID 需带日期后缀且挂有 provider。
- 前端底部模型名称为空：检查 `GET /api/v1/travel/meta` 是否正常返回，以及是否配置了 `VITE_API_TOKEN`。
- 工作台一直显示「等待识别目的地」：确认 SSE 收到 `destination` 事件；也可直接请求 `/travel/workspace?destination=成都` 验证。

## 10. 本轮新增模块（前后端联调版）

### 10.1 需求对应

| 需求 | 实现位置 | 说明 |
| --- | --- | --- |
| 一、暖橙气泡文字对比度 | `frontend/src/components/MessageItem.vue`、`styles/global.css` | 「待补充」字段标签与 `Day` 行改为白底 + 深色字 + 橙色描边，新增 `--amber-strong` 高对比度变量 |
| 二、交通省市 + 一周真实班次 | `app/services/region_service.py`、`app/services/transport_provider.py`、`app/api/v1/transport.py`、`frontend/src/views/TransportManagement.vue` | 城市下拉覆盖 34 个省级行政区及全部地级市（可搜索）；`POST /transport/sync` 同步今天起 7 天逐日班次，选择日期后表格展示具体运行日期 |
| 三、景点省市 + 真实图 + 路线 | `app/services/attraction_service.py`、`frontend/src/views/AttractionView.vue`、`utils/attractionImage.ts` | 城市改为可搜索的全国省市下拉；优先在线真实代表图，取不到时生成带景点名的专属代表图并标注来源；推荐路线改为竖向时间线 |
| 四、用户管理 | `app/api/v1/admin.py`、`app/services/admin_store.py`、`frontend/src/views/UserManagement.vue` | 搜索、分页、增改删、重置密码、启用/禁用；密码 pbkdf2 加盐存储 |
| 五、模型管理 | 同上 + `frontend/src/views/ModelManagement.vue` | API 平台密钥脱敏编辑、连通性测试、运行时模型配置展示（阿里云百炼 / 智谱 AI / DeepSeek） |
| 六、Agent 回答方式 | `frontend/src/components/MessageItem.vue`、`components/AgentWorkspace.vue` | 知识调用条（关键词 / 实体 / 查询次数）、分段标题与要点渲染、工作台景点代表图，「任务上下文 / 预算参考」改为可点击面板 |
| 七、攻略库 + 知识图谱 | `app/services/graph_service.py`、`app/api/v1/admin.py`、`frontend/src/views/GuideLibrary.vue` | 文档上传（TXT/PDF/WORD/EXCEL，base64 + 标准库解析）、分类树、内容提取、实体关系解析、SVG 图谱（节点点击查看简信息与邻接）、可选 Neo4j 同步 |

### 10.2 新增接口（前缀 `/api/v1`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/admin/regions` | 全国 34 省 + 全部城市 |
| GET/POST/PATCH/DELETE | `/admin/users`、`/admin/users/{id}` | 用户列表 / 新增 / 编辑 / 删除 |
| POST | `/admin/users/{id}/reset-password`、`/toggle` | 重置密码 / 启停 |
| GET | `/admin/model-platforms` | 平台配置列表（密钥脱敏） |
| PATCH / POST | `/admin/model-platforms/{code}`、`/{code}/test`、`/refresh` | 编辑 / 连通性测试 / 刷新 |
| GET | `/admin/guide/categories`、`/guide/docs`、`/guide/stats` | 分类 / 文档列表 / 统计 |
| POST / DELETE | `/admin/guide/docs`、`/guide/docs/{id}` | 上传（base64）/ 删除 |
| POST | `/guide/docs/{id}/extract`、`/graph/build` | 内容关键词提取 / 实体关系构图 |
| GET | `/guide/docs/{id}/graph`、`/graph/nodes/{node_id}` | 图谱 / 节点简信息 |
| POST | `/transport/sync` | 同步未来 7 天班次 |

`GET /transport/options` 与 `/transport/schedules` 增加 `cities`、`regions`、`source`、`synced_at`、`provider`、`live`、`travel_date` 字段；`/attractions` 的景点增加 `image_source`（`real` / `generated`）。

### 10.3 数据源与降级策略（重要）

- **真实交通数据**：携程 / 高铁管家 / 12306 等平台没有免授权公开接口，本项目**默认不调用它们**，也不内置绕过授权的抓取。默认展示的是「本地演示排班」（车次号仅为示例，非实时数据），界面顶部醒目标注并提供「12306 官方查询」入口，真实车次与余票请以 12306 官方渠道为准。若已获得服务商授权，设置 `TRANSPORT_PROVIDER=ctrip|gt12306|custom` + `TRANSPORT_API_BASE_URL`（服务商授权的 `{base}/schedules?date=...` 接口）+ `TRANSPORT_API_KEY` 即接入真实一周班次；未配置或调用失败时自动降级为本地排班并给出 fallback 提示。演示班次额外补齐了安庆→上海、合肥→上海、北京→西安等常见城市对，避免任意城市组合查询结果为空，但这些仍是示例数据。
- **知识图谱**：从攻略文档解析「城市 / 目的地 / 景点 / 酒店 / 交通站点 / 交通线路」实体与同句共现关系，默认落 `data/admin.db`（保证离线联调）；配置 `NEO4J_URI` 并安装 `neo4j` 驱动后，构图时同步 `MERGE` 到 Neo4j，界面显示 `neo4j` 后端与 Cypher 示例。容器启用：`NEO4J_URI=bolt://neo4j:7687 NEO4J_PASSWORD=travel123456 docker compose --profile neo4j up --build`。
- **景点图片**：在线图来自维基百科摘要 / 必应图片，带缓存与失败熔断；不可用时按景点名生成内联 SVG 代表图（`ATTRACTION_GENERATED_IMAGE=false` 可关闭）。

### 10.4 联调验证

```powershell
& 'D:\conda\envs\ai\python.exe' -m compileall -q app
& 'D:\conda\envs\ai\python.exe' -m unittest discover -s tests -v   # 36 项
cd frontend; npm run build                                          # vue-tsc + vite build
```

新增 `tests/test_admin_modules.py` 覆盖全国省市、用户 CRUD、模型平台、攻略图谱节点详情、一周交通同步与景点代表图；测试进程自动关闭限流，避免全量回归时累计 429。界面入口位于顶栏「用户管理 / 模型管理 / 攻略库」，各页提供「返回对话」。

## 11. 体验优化与 GraphRAG（本轮）

### 11.1 改动清单

| 需求 | 实现 |
| --- | --- |
| 欢迎语精简 | `WELCOME_TEXT` 改为一句话：说明身份、能力与需要的信息 |
| 交通筛选框 | 出发 / 到达两个下拉首项分别显示「出发城市」「到达城市」，仍覆盖全国 34 省 376 城市 |
| 景点卡片与图片 | 卡片增加简介与推荐指数进度条；真实图按景点名逐条并发检索（授权图搜 API → Commons → Wikipedia → Bing，解析 `murl`），**同批次 URL 去重**杜绝所有卡片共用一张图；未命中时生成带景点名的专属代表图并标注来源。配置 `ATTRACTION_IMAGE_API_URL`（`{query}` 占位）即可接入自有授权图片库，提升真实图覆盖率 |
| 推荐游玩路线 | 改为 SVG 虚线折线 + `marker-mid` 转向箭头 + 站点序号/说明的路线图 |
| 模型平台 | 新增 Kimi（`moonshot`）与豆包（`doubao`），启动时用 `INSERT OR IGNORE` 自动补齐已有数据库 |
| 攻略库按钮 | 统计条「PDF / WORD / EXCEL / TXT / 已构建 / 未构建 / 无有效知识」全部可点击筛选，左侧树同步过滤 |
| 动态图谱 | 上传文档成功后立即解析实体关系、重建图谱并切到图谱视图，节点随上传内容实时变化 |
| 交通方式 | 新增「地铁」：交通查询 5 种方式 + 8 条城市内地铁样例班次；图谱与行程 Prompt 同步纳入地铁换乘 |

### 11.2 图谱实体与关系设计（GraphRAG）

| 实体 | 示例 | 作用 |
| --- | --- | --- |
| 城市 / 目的地 | 上海、大理 | 按目的地检索子图的锚点 |
| 景点 | 外滩、豫园、洱海 | 行程主体与串联顺序 |
| 酒店 / 住宿 | 外滩酒店、大理古城客栈 | 住宿推荐与邻近关系 |
| 交通站点 | 虹桥站、首都国际机场 | 抵达 / 离开节点 |
| 交通线路 | G1023、TR001、MU5101 | 城际交通与旅行路线 |
| **地铁线路 / 地铁站** | 地铁 2 号线、人民广场站、陆家嘴站 | 市内换乘与步行可达（本轮新增） |
| 餐饮 | 当地特色小吃 | 美食偏好匹配 |
| 旅行主题 | 亲子、美食、自然风光、自驾 | 个性化排序 |

| 关系 | 语义 | 规划用途 |
| --- | --- | --- |
| 包含景点 / 推荐游览 | 城市 → 景点 | 选点 |
| 住宿推荐 / 邻近 | 城市/景点 → 酒店 | 住宿安排 |
| 经停 / 换乘 / 步行可达 / 可到达 | 线路 ↔ 站点 ↔ 景点 | **市内地铁换乘，无需再查地图** |
| 连接城市 / 交通枢纽 | 城际班次 ↔ 城市 | 往返大交通 |
| 接驳 / 衔接 | 枢纽 → 酒店/景点 | 落地交通 |
| 适合主题 / 附近美食 | 主题 / 餐饮 ↔ 景点 | 按偏好调整 |
| 来源于 | 实体 → 攻略文档 | 结果可溯源 |

### 11.3 Agent 规划链路

```text
collect_info（确定目的地）
  → generate_itinerary：graph_service.travel_context(目的地) 检索跨文档子图
  → 压缩为 GRAPH_CONTEXT_JSON 注入 ITINERARY_SYSTEM_PROMPT
  → Prompt 要求每日市内交通写出具体地铁线路与换乘站，transport_summary 汇总
  → SSE 新增 graph_context 事件，前端回答中展示「已参考攻略知识图谱」卡
```

`GET /api/v1/admin/graph/travel-context?destination=上海` 可查看与 Agent 完全一致的检索结果；攻略库图谱视图内置同一检索面板。开关：`GRAPH_RAG_ENABLED`（默认 true），规模上限 `GRAPH_RAG_MAX_ENTITIES` / `GRAPH_RAG_MAX_RELATIONS`；关闭或没有相关图谱时上下文为空，不影响原有规划流程。

### 11.4 已有数据库兼容

启动时通过 `GRAPH_SCHEMA_VERSION` 自动迁移：补齐 Kimi / 豆包平台（`INSERT OR IGNORE`，不覆盖已保存密钥）、补齐地铁演示班次（按班次号去重，不动用户新增/编辑的数据）、同步最新示例攻略文本（含地铁换乘）并清空旧体系图谱；随后 `graph_service.rebuild_all()` 重建全部攻略图谱，确保 GraphRAG 启动即可用。实体抽取增加噪声词清洗，避免「抵达…后入住…」这类整句被误识别成节点；检索结果按实体名去重并合并跨文档关系。

## 12. 下拉去重、景点卡册、GraphRAG 交互、Prompt 模板与行程单

### 12.1 本轮需求

| 需求 | 实现 |
| --- | --- |
| 城市下拉重复 + 卡顿 | 后端 `region_service.city_options()` 输出**去重、扁平**的直辖市 / 特别行政区 / 地级市选项（不再单独插入「省级」项，`value` 唯一），`/admin/regions`、`/transport/options`、`/attractions/options` 统一返回 `city_options`；前端二次去重并开启 `NSelect virtual-scroll`，去掉景点页 `tag` 模式造成的重复 value |
| 景点介绍改名 | 页面与顶栏统一改为「景点卡册」 |
| 推荐路线 | 改回**竖向排列**、全部站点直接可见（无横向滚动条），相邻站点之间用向下箭头 + 虚线标注交通方式；优先取 GraphRAG 检索到的真实地铁线路，否则给出步行 / 公交推断 |
| 攻略库 GraphRAG | 「提取内容」返回**结构化旅游攻略**（目的地、天数、人数、预算、偏好、逐日安排、景点/酒店/地铁/美食/贴士）；新增「语义切分」按钮按行程标题与主题切块并持久化；「导入精选攻略」一键补齐 6 篇热门城市完整攻略；上传文档后自动构图，图谱**节点可拖拽**、边虚线流动动画、节点入场/选中脉冲动效，点击节点显示简信息 |
| Prompt 模板管理 | 模型管理新增 Tab：自行编写 / 编辑 / 删除模板、设为默认；`admin_store.active_prompt('itinerary')` 在 `generate_itinerary` 中作为**额外 system 指令**传给 Agent，SSE 会推送「已应用自定义 Prompt 模板」 |
| 行程单模块 | 新增顶栏入口与 `views/ItineraryList.vue`：每次方案生成/优化由 `_persist_round` 按 `session_id` upsert，保留最新「最终确定」行程；支持查看完整逐日方案与删除，提供 `POST /admin/itineraries/from-session/{id}` 手动保存 |

### 12.2 新增接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/admin/regions`、`/transport/options`、`/attractions/options` | 新增 `city_options`（value/label/province/type，去重） |
| GET | `/admin/guide/docs/{id}/structured` | 结构化旅游攻略 |
| POST / GET | `/admin/guide/docs/{id}/segment`、`/segments` | 语义切分并保存 / 读取 |
| POST | `/admin/guide/curated/import` | 一键导入内置精选攻略（按标题幂等） |
| GET/POST/PATCH/DELETE | `/admin/prompt-templates` | Prompt 模板 CRUD |
| POST | `/admin/prompt-templates/{id}/activate` | 设为 Agent 默认模板 |
| GET | `/admin/prompt-templates/active?scene=itinerary` | 查看 Agent 实际收到的模板内容 |
| GET/DELETE | `/admin/itineraries`、`/admin/itineraries/{id}` | 行程单列表 / 详情 / 删除 |
| POST | `/admin/itineraries/from-session/{session_id}` | 从会话方案保存行程单 |

### 12.3 说明

- 精选攻略是项目内置的完整攻略模板（北京 / 上海 / 成都 / 杭州 / 西安 / 大理），不抓取第三方站点内容，避免版权与合规问题；用户仍可自行上传任意 TXT / PDF / Word / Excel 攻略，上传后立即构图并进入 GraphRAG 检索范围。
- 图谱拖拽与动效在前端实现，与 Neo4j 是否配置无关；配置 `NEO4J_URI` 后同一份节点/关系会同步写入 Neo4j。
- 数据库通过 `CURATED_VERSION` 幂等导入一次精选攻略；用户删除后不会在重启时自动恢复，可点界面按钮手动重新导入。
- 「行程单」按会话去重，方案每次反思优化后覆盖同一条记录，不会堆出重复历史；需要保留多版本时可后续扩展快照表。

## 13. 外部数据、Agent 工具与联网景点（本轮）

### 13.1 把 12306 / 高铁管家做成 Agent 工具

合规前提：两者都**没有面向个人开发者的免授权公开 API**（官方接口有 WAF、动态 Token 与频率风控，逆向抓包违反服务条款）。合法路径只有三条：① 国铁集团授权的开放平台（企业白名单）；② 持牌聚合服务商 API（聚合数据、阿里云市场等，需企业资质与 Key）；③ 引导用户到 12306 官方渠道自查（界面已有入口）。

项目已内置工具骨架 `app/services/transport_tool.py`：

```dotenv
TRANSPORT_TOOL_ENABLED=true
TRANSPORT_API_BASE_URL=https://your-authorized-provider.example.com
TRANSPORT_API_KEY=your_key
```

- 契约：`GET {base}/schedules?date=YYYY-MM-DD&from=出发地&to=目的地`，返回数组或 `{items|data|schedules:[...]}`，行字段与 `/transport/sync` 一致。
- `generate_itinerary` 节点在生成方案前调用；命中真实车次时注入 `TRANSPORT_CONTEXT_JSON` 并在 SSE `status` 事件里提示。未启用/未配置返回明确 `enabled=false`，**绝不生成虚构车次**。
- 若要真正的 function calling：给 `llm_service.py` 的 `create()` 增加 `tools`/`tool_choice`，用 LangGraph `ToolNode` + `tools_condition` 组成「生成 ↔ 工具」循环（依赖已具备），并把 `state.messages` 扩展为可承载 tool_calls 的消息列表。

### 13.2 有高德 Key 后，哪些路程 / 路线能拿到真实数据

| 模块 | 是否能用高德 | 说明 |
| --- | --- | --- |
| 工作台目的地简报 | 已支持 | `amap_service.enrich()` 的 POI 与实况天气 |
| Agent 行程 POI / 天气 | 已支持 | `MAP_CONTEXT_JSON` |
| 景点间步行 / 骑行 / 打车距离与耗时 | 本轮新增 | `geo_provider.route_plan()`，需两端坐标（在线 POI 自带） |
| 市内公交换乘、上下车站、站数 | 本轮新增 | `/v3/direction/transit/integrated` 解析 `buslines` |
| 地铁线路真实站序 | 本轮新增 | `/v3/bus/linename` 取 `busstops`，无 Key 时用维基百科条目兜底 |
| 未收录城市的真实景点 | 本轮新增 | `/v3/place/text` POI 检索 |
| 城际车次 / 余票 / 票价 | **不能** | 高德 Web 服务不提供，仍需 12306 授权渠道 |
| 景点知识库文本、攻略图谱 | **不能** | 来自本地 JSON 与 SQLite，不属于地图服务 |

结论：高德 Key 能覆盖「市内路程、路线与换乘」，不能覆盖「城际车次」和「景点知识内容」；因此两类数据分别由授权交通接口与本地知识库/联网检索提供。

### 13.3 未收录城市与景点图片

- `geo_provider.search_attractions()`：有高德 Key 走 POI 检索，无 Key 走维基百科公开 API；全部失败才回退「通用建议」，`source` 会标明数据来源。
- 地铁站点：`geo_provider.metro_stations()` 在线获取（高德公交线路优先 / 维基百科兜底），替换内置简化站序；`RouteLeg.source` 标出 `amap` / `wikipedia` / `estimate`。
- 图片：优先按景点名检索真实图（Commons → Wikipedia → Bing，或 `ATTRACTION_IMAGE_API_URL` 授权图搜）；失败时生成**按景点名 hash 差异化**的专属代表图（色相、山形、点缀、名称与首字母都不同），同批次还会去重，杜绝多张卡片共用一张图。
- 联网查到的阿勒泰真实景点（喀纳斯、禾木、可可托海、五彩滩、将军山、白哈巴、白沙湖、布尔津夜市）已写入 `app/data/attractions.json`，离线也能查。
- 开关：`GEO_ONLINE_ENABLED` / `GEO_WIKI_API_BASE`（官方百科不可达时填可访问镜像）/ `GEO_TIMEOUT` / `GEO_CACHE_TTL`；`ATTRACTION_ONLINE_IMAGES=false` 会同时关闭外部请求，便于离线与测试。
- 考虑到部分运行环境无法访问境外百科与图源，本轮另把联网检索到的真实景点写入静态知识库：阿勒泰、阿克苏、喀什、敦煌、香格里拉、桂林、张家界（离线即可查）；为东方明珠、故宫、西湖、喀纳斯生成专属写实图片放在 `frontend/public/attraction-images/`。地铁站点统一外置到 `app/data/metro_lines.json`（上海 2 号线为官方真实站序），联网成功时会被在线站点覆盖。
