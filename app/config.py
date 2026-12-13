"""全局配置：统一从环境变量 / .env 读取，禁止在代码中硬编码密钥。"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# app/config.py 的上一级目录即项目根目录 AI_Program
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """应用配置；.env 中未配置的字段使用下面的安全默认值。"""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---------- 应用基础配置 ----------
    APP_NAME: str = "智游Agent助手"
    APP_VERSION: str = "0.3.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    # ---------- 安全与限流 ----------
    # 留空表示关闭接口鉴权；配置后前端需带 Authorization: Bearer <token>
    API_AUTH_TOKEN: str = Field(default="", repr=False)
    # 单 IP 每分钟请求上限，0 表示关闭限流
    RATE_LIMIT_PER_MINUTE: int = 120

    # ---------- CORS ----------
    CORS_ORIGINS: str = (
        "http://localhost:5173,http://localhost:3000,"
        "http://127.0.0.1:5173,http://127.0.0.1:3000"
    )
    CORS_ALLOW_CREDENTIALS: bool = True

    # ---------- LLM 配置 ----------
    # 默认 DeepSeek（OpenAI 兼容协议）；mock 仅用于离线测试 demo
    LLM_PROVIDER: str = "deepseek"  # deepseek / modelscope / openai / dashscope / qianfan / mock
    LLM_MODEL: str = "deepseek-flash"
    LLM_BASE_URL: str = "https://api.deepseek.com"
    LLM_API_KEY: str = Field(default="", repr=False)
    LLM_TEMPERATURE: float = 0.7
    LLM_TIMEOUT: int = 60
    LLM_MAX_TOKENS: int = 8192

    # 服务商专用密钥（全部留空，由使用者在 .env 中按实际服务商填写）
    MODELSCOPE_API_TOKEN: str = Field(default="", repr=False)
    OPENAI_API_KEY: str = Field(default="", repr=False)
    DASHSCOPE_API_KEY: str = Field(default="", repr=False)
    QIANFAN_API_KEY: str = Field(default="", repr=False)
    # 密钥也可用系统环境变量 `deepseek` 提供（不落盘、不硬编码）
    DEEPSEEK_API_KEY: str = Field(default="", repr=False)

    # ---------- 高德地图 Web 服务 ----------
    AMAP_WEB_API_KEY: str = Field(default="", repr=False)
    AMAP_WEB_API_BASE_URL: str = "https://restapi.amap.com"
    AMAP_TIMEOUT: int = 10

    # ---------- 会话存储与工作台 ----------
    SESSION_BACKEND: str = "sqlite"  # sqlite（默认持久化） / memory（无状态联调）
    # 留空时使用 BASE_DIR/data；SQLite 文件与内置目的地知识库所在目录
    DATA_DIR: str = ""
    # 目的地不在内置知识库时，是否调用 LLM 生成简报（默认关闭，避免额外耗时/额度）
    DESTINATION_USE_LLM: bool = False
    DESTINATION_CACHE_TTL: int = 300

    # ---------- 实时交通数据源 ----------
    # local：按开行星期把班次展开为「今天起 7 天」的具体日期排班（离线可跑）
    # ctrip / gt12306 / custom：调用 TRANSPORT_API_BASE_URL 提供的第三方开放接口
    TRANSPORT_PROVIDER: str = "local"
    TRANSPORT_API_BASE_URL: str = ""
    TRANSPORT_API_KEY: str = Field(default="", repr=False)
    TRANSPORT_SYNC_TIMEOUT: int = 8

    # ---------- 攻略知识图谱（可选 Neo4j） ----------
    # 留空时使用内置 SQLite 图存储，配置后同步写入 Neo4j 并可展示 Cypher
    NEO4J_URI: str = ""
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = Field(default="", repr=False)
    NEO4J_DATABASE: str = "neo4j"

    # ---------- 景点图片 ----------
    ATTRACTION_ONLINE_IMAGES: bool = True
    # 找不到真实代表图时，生成一张带景点名的专属代表图（内联 SVG，离线可用）
    ATTRACTION_GENERATED_IMAGE: bool = True
    # 真实图片检索源：auto（Commons → Wikipedia → Bing）/ commons / wikipedia / bing / off
    ATTRACTION_IMAGE_PROVIDER: str = "auto"
    # 可选的授权图搜 API：URL 中用 {query} 占位，返回 {"url": "..."} 即为该景点真实图
    ATTRACTION_IMAGE_API_URL: str = ""
    ATTRACTION_IMAGE_API_KEY: str = Field(default="", repr=False)

    # ---------- 外部地理数据 / Agent 交通工具 ----------
    # 未收录城市是否联网检索景点与地铁站点；ATTRACTION_ONLINE_IMAGES=false 时一并关闭
    GEO_ONLINE_ENABLED: bool = True
    # 维基百科 API 基址；留空用官方地址，网络不通时可填可访问的镜像/代理
    GEO_WIKI_API_BASE: str = ""
    GEO_TIMEOUT: float = 4.0
    GEO_CACHE_TTL: int = 3600
    # 授权铁路查询作为 Agent 工具；默认关闭，配置 TRANSPORT_API_BASE_URL 后再开启
    TRANSPORT_TOOL_ENABLED: bool = False

    # ---------- Agent 缓存模式 ----------
    # incremental：工具缓存 + 对话缓存；相似提问直接复用记录、只针对修改信息增量生成
    # full：关闭两类缓存，每轮重新调用全部工具并完整生成（两个测试 demo 的对照基线）
    AGENT_CACHE_MODE: str = "incremental"
    # 单次请求内最多允许几轮「模型决策 → 工具执行」，防止死循环
    AGENT_MAX_TOOL_ROUNDS: int = 6
    # 天气/班次/POI/图谱按各自 TTL 失效（见 app/agent/tools.py::TOOL_TTLS）
    AGENT_TOOL_CACHE_TTL: int = 1800

    # ---------- GraphRAG ----------
    # 生成行程前先从攻略知识图谱检索相关实体与关系（含地铁换乘）注入 Prompt
    GRAPH_RAG_ENABLED: bool = True
    GRAPH_RAG_MAX_ENTITIES: int = 28
    GRAPH_RAG_MAX_RELATIONS: int = 40

    @property
    def data_dir(self) -> Path:
        """运行时数据目录（SQLite 文件等），不存在时由存储层创建。"""
        return Path(self.DATA_DIR.strip()) if self.DATA_DIR.strip() else BASE_DIR / "data"

    @property
    def cors_origins(self) -> list[str]:
        """开发环境放行任意 Origin；生产环境严格使用域名白名单。"""
        origins = [
            origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()
        ]
        if self.APP_ENV.strip().lower() != "production":
            return ["*"]
        return origins

    @property
    def llm_configured(self) -> bool:
        """是否已配置可用的 LLM；mock 模式不需要密钥。"""
        if self.LLM_PROVIDER.strip().lower() == "mock":
            return True
        return bool(
            self.LLM_PROVIDER.strip()
            and self.LLM_MODEL.strip()
            and self.get_llm_api_key()
        )

    @property
    def llm_display_name(self) -> str:
        """前端中间栏底部展示的当前调用模型名称。"""
        provider = self.LLM_PROVIDER.strip().lower()
        model = self.LLM_MODEL.strip()
        if provider == "mock":
            return "本地模拟模型 | mock"
        if model:
            return f"{model} | {provider or '自定义端点'}"
        return "未配置模型"

    @property
    def auth_required(self) -> bool:
        return bool(self.API_AUTH_TOKEN.strip())

    def get_llm_api_key(self) -> str:
        """按 provider 选择密钥：优先通用 LLM_API_KEY，其次服务商专用变量。"""
        provider_keys: dict[str, tuple[str, ...]] = {
            "modelscope": (self.LLM_API_KEY, self.MODELSCOPE_API_TOKEN),
            "openai": (self.LLM_API_KEY, self.OPENAI_API_KEY),
            "dashscope": (self.LLM_API_KEY, self.DASHSCOPE_API_KEY),
            "qianfan": (self.LLM_API_KEY, self.QIANFAN_API_KEY),
            # 系统环境把密钥存在名为 `deepseek` 的变量里，优先级最高
            "deepseek": (os.environ.get("deepseek", ""), self.DEEPSEEK_API_KEY, self.LLM_API_KEY),
        }
        candidates = provider_keys.get(
            self.LLM_PROVIDER.strip().lower(), (self.LLM_API_KEY,)
        )
        return next((key.strip() for key in candidates if key and key.strip()), "")

    def get_llm_base_url(self) -> str:
        """返回 OpenAI 兼容端点；.env 中显式配置优先。"""
        if self.LLM_BASE_URL.strip():
            return self.LLM_BASE_URL.strip().rstrip("/")
        defaults = {
            "modelscope": "https://api-inference.modelscope.cn/v1",
            "openai": "https://api.openai.com/v1",
            "deepseek": "https://api.deepseek.com",
        }
        return defaults.get(self.LLM_PROVIDER.strip().lower(), "")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """缓存配置单例，避免重复解析 .env。"""
    return Settings()


settings = get_settings()
