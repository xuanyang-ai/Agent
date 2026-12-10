"""管理模块存储：用户、模型平台、攻略文档与知识图谱（标准库 SQLite）。

独立使用 data/admin.db，避免与会话 / 班次表争抢锁；未配置 Neo4j 时
图谱节点与边也落在这里，保证前后端联调不依赖外部图数据库。
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sqlite3
import threading
import zipfile
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _hash_password(password: str) -> str:
    salt = hashlib.sha256(f"{password}|{_now()}".encode()).hexdigest()[:16]
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 60_000).hex()
    return f"{salt}${digest}"


def _mask(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{'*' * 8}{value[-4:]}"


PLATFORM_SEEDS: list[dict[str, Any]] = [
    {
        "code": "bailian",
        "name": "阿里云百炼",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "remark": "DashScope OpenAI 兼容模式；请在管理端填写 API Key",
    },
    {
        "code": "zhipu",
        "name": "智谱 AI",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "remark": "BigModel OpenAI 兼容接口；请在管理端填写 API Key",
    },
    {
        "code": "deepseek",
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "remark": "DeepSeek OpenAI 兼容接口；请在管理端填写 API Key",
    },
    {
        "code": "kimi",
        "name": "Kimi",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "remark": "Moonshot AI Kimi OpenAI 兼容接口；请在管理端填写 API Key",
    },
    {
        "code": "doubao",
        "name": "豆包",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "model": "doubao-pro-32k",
        "remark": "火山方舟豆包 OpenAI 兼容接口；模型也可填推理接入点 ID",
    },
]

CATEGORY_SEEDS = ["攻略分类", "城市经典线", "季节玩法"]

# 实体 / 关系体系版本：升级时同步示例攻略文本并重建图谱，保证 GraphRAG 立即可用
GRAPH_SCHEMA_VERSION = "4"
CURATED_VERSION = "1"
# 默认 Prompt 模板版本：升级时同步内置默认模板，不覆盖用户自建模板
PROMPT_TEMPLATE_VERSION = "2"

_DOC_TEMPLATES: list[tuple[int, str, str, str]] = [
    (1, "成都亲子四日游攻略", "TXT", "上海虹桥站乘 G1023 抵达成都东站，入住成都酒店与都江堰酒店。行程包含宽窄巷子、成都大熊猫繁育研究基地、都江堰景区、武侯祠、锦里古街，第二天经春熙路前往天府广场。目的地成都，预算 3000 元，建议节奏舒缓。"),
    (1, "北京两日游攻略", "PDF", "从上海虹桥站乘 G101 抵达北京南站，入住王府井酒店。第一天游览故宫博物院、天安门广场与景山公园，第二天前往颐和园、圆明园与南锣鼓巷。目的地北京，市内以地铁衔接。"),
    (1, "酒店选择与交通衔接", "WORD", "上海外滩酒店靠近外滩与南京路步行街，杭州西湖酒店邻近西湖景区。高铁 G7331 经停杭州东站，飞机 MU5101 抵达上海虹桥国际机场，机场巴士衔接市区。"),
    (2, "海南五日家庭度假方案", "PDF", "飞机 HU7181 抵达三亚凤凰国际机场，入住三亚湾酒店与亚龙湾酒店。游览亚龙湾、天涯海角、南山文化旅游区与蜈支洲岛，目的地三亚，建议预留亲子休息时段。"),
    (2, "高原旅行健康与应急指南", "TXT", "目的地拉萨，抵达拉萨贡嘎国际机场后入住布达拉宫酒店。行程覆盖布达拉宫、大昭寺、八廓街与纳木错，注意高原反应，建议配备常用药品与保险。"),
    (2, "川滇六日旅行方案", "WORD", "成都东站乘 D5101 到昆明南站，再乘 G2888 前往大理站。入住成都酒店、昆明酒店与大理古城客栈。景点含宽窄巷子、滇池、洱海、崇圣寺三塔与丽江古城。"),
    (2, "北京两日经典路线", "EXCEL", "北京南站集合，入住前门酒店。线路一：天安门广场 → 故宫博物院 → 景山公园 → 北海公园；线路二：颐和园 → 圆明园 → 北京大学 → 奥林匹克公园，末班地铁 G 线返回。"),
    (3, "新疆北疆八日自驾行程方案", "TXT", "抵达乌鲁木齐地窝堡国际机场，入住乌鲁木齐酒店、伊宁酒店与喀纳斯民宿。途经天山天池、赛里木湖、那拉提草原、喀纳斯湖与五彩滩，自驾 TR001 与 TR002 路线。"),
    (3, "旅游行程预算与班次测试数据", "EXCEL", "机场巴士衔接丽江机场与丽江酒店。城市成都、大理与丽江之间由 TR001、TR002、TR003、TR004 旅行路线串联。高铁 G1023 经停成都东站，飞机 SC4427 抵达上海虹桥国际机场。成都酒店、大理酒店、丽江酒店为推荐住宿，目的地大理与丽江。"),
    (3, "旅行安全与行前准备指南", "TXT", "出发前核对身份证、机票与酒店订单；抵达上海虹桥站或北京南站后优先寄存行李。热门景点如上海博物馆、西湖景区需提前预约，建议购买旅行保险并保存紧急联系人。"),
    (3, "四季旅行准备清单", "TXT", "春季推荐杭州西湖景区与苏州拙政园，入住杭州西湖酒店；夏季推荐三亚亚龙湾与青岛海滨；秋季推荐北京香山公园与大理洱海；冬季推荐哈尔滨冰雪大世界。"),
    (3, "杭州西湖两日游路线", "TXT", "高铁 G7331 抵达杭州东站，入住杭州西湖酒店。第一天西湖景区、断桥、雷峰塔与灵隐寺，第二天西溪湿地、宋城景区与河坊街，目的地杭州。"),
    (3, "上海城市深度五日攻略", "TXT", "飞机 MU5101 抵达上海虹桥国际机场，入住上海外滩酒店。游览外滩、东方明珠广播电视塔、上海博物馆、豫园、南京路步行街与上海迪士尼乐园。市内建议乘上海地铁2号线，在人民广场站换乘地铁1号线；南京东路站步行可达外滩，陆家嘴站可到达东方明珠广播电视塔，豫园站邻近豫园。"),
    (3, "大理自然风光四日行程", "TXT", "抵达大理站后入住大理古城客栈与洱海酒店。行程含洱海、苍山、崇圣寺三塔、喜洲古镇与双廊古镇，TR004 旅行路线串联主要景点，目的地大理。"),
]

# 内置精选攻略包：覆盖热门目的地的完整攻略（含逐日安排、地铁换乘、住宿与预算），
# 首次启动或点击「导入精选攻略」时按标题幂等写入，省去用户逐篇搜集。
CURATED_GUIDES: list[tuple[int, str, str, str]] = [
    (2, "精选·北京五日经典全攻略", "TXT",
     "第1天 抵达北京南站，乘地铁4号线到前门站，入住前门酒店。下午游览天安门广场与故宫博物院，晚餐前门小吃。"
     "第2天 地铁4号线到北宫门站，游览颐和园与圆明园，推荐海淀餐厅。"
     "第3天 地铁8号线到奥林匹克公园站，游览鸟巢、水立方与中国国家博物馆。"
     "第4天 乘市郊铁路 S2 线前往八达岭长城，返程游览什刹海与南锣鼓巷。"
     "第5天 恭王府与北海公园，地铁6号线北海北站步行可达，返程北京南站。"
     "预算 4500 元，2 人 5 天，偏好人文与美食。建议提前 7 天预约故宫与长城门票，早晚高峰避开地铁1号线。"),
    (2, "精选·上海四日地铁深度游", "TXT",
     "第1天 飞机 MU5101 抵达上海虹桥国际机场，乘地铁2号线到南京东路站，入住上海外滩酒店。傍晚游览外滩与南京路步行街。"
     "第2天 地铁2号线陆家嘴站，游览东方明珠广播电视塔与上海中心大厦上海之巅观光厅，午餐陆家嘴美食。"
     "第3天 地铁10号线豫园站，游览豫园、城隍庙与上海博物馆，晚餐本帮菜餐厅。"
     "第4天 地铁11号线到迪士尼站，全天上海迪士尼乐园，夜间烟花后乘地铁11号线返回市区。"
     "预算 6000 元，2 人 4 天，偏好美食与现代地标。建议人民广场站换乘地铁1号线，提前绑定迪士尼门票。"),
    (2, "精选·成都四日美食慢游", "TXT",
     "第1天 高铁 G1023 抵达成都东站，乘地铁2号线到春熙路站，入住成都酒店。下午宽窄巷子与人民公园，晚餐川菜火锅。"
     "第2天 地铁3号线熊猫大道站，游览成都大熊猫繁育研究基地，午后武侯祠与锦里古街。"
     "第3天 城际铁路到都江堰景区与青城山，返回市区品尝串串香小吃。"
     "第4天 杜甫草堂与天府广场，地铁2号线返程成都东站。"
     "预算 3000 元，2 人 4 天，偏好美食与人文。建议熊猫基地上午入园，火锅选择微辣更稳妥。"),
    (2, "精选·杭州三日西湖环线", "TXT",
     "第1天 高铁 G7331 抵达杭州东站，乘地铁1号线到龙翔桥站，入住杭州西湖酒店。环西湖景区步行，游览断桥、白堤与雷峰塔。"
     "第2天 公交或打车到灵隐寺与飞来峰，下午西溪湿地，晚餐河坊街小吃。"
     "第3天 宋城景区与杭州博物馆，地铁1号线返回杭州东站。"
     "预算 2600 元，2 人 3 天，偏好自然风光与人文。建议西湖周边步行或骑行，节假日避开苏堤高峰。"),
    (2, "精选·西安三日历史文化线", "TXT",
     "第1天 高铁 G88 抵达西安北站，乘地铁2号线到钟楼站，入住钟楼酒店。下午西安城墙与钟鼓楼，晚餐回民街小吃。"
     "第2天 地铁1号线转9号线到华清池站，游览秦始皇帝陵博物院（兵马俑）与华清宫，晚间大雁塔北广场。"
     "第3天 陕西历史博物馆与大慈恩寺，地铁2号线返程西安北站。"
     "预算 2800 元，2 人 3 天，偏好人文与美食。建议提前预约陕历博门票，兵马俑搭配官方讲解。"),
    (2, "精选·大理四日自然风光线", "TXT",
     "第1天 抵达大理站，入住大理古城客栈，游览大理古城与洋人街，晚餐白族特色菜。"
     "第2天 环洱海自驾或骑行，途经喜洲古镇、双廊古镇与小普陀，入住洱海酒店。"
     "第3天 苍山索道与崇圣寺三塔，下午周城扎染体验。"
     "第4天 大理站返程，顺路游览洱海公园。"
     "预算 5000 元，2 人 4 天，偏好自然风光与休闲。建议高原注意防晒，环海路段预留充足时间。"),
]

DEFAULT_PROMPT_TEMPLATE = {
    "name": "智游 Agent · 行程生成默认规范",
    "scene": "itinerary",
    "content": (
        "【智游 Agent · 行程生成补充规范（默认模板）】\n"
        "一、输入与知识来源\n"
        "1. PARAMS_JSON 是需求真值：目的地、出发日期、天数、人数、预算、偏好与特殊要求不得擅自改动。\n"
        "2. GRAPH_CONTEXT_JSON 来自攻略库 GraphRAG 检索，优先采用 sources / entities / relations 组织景点串联、酒店衔接、地铁线路与换乘站；图谱未覆盖的部分再用 MAP_CONTEXT_JSON 的真实 POI 与天气补充。\n"
        "3. 若图谱命中实体，方案至少体现 2 处来自图谱的景点或交通关系；不得杜撰图谱中不存在的车站与班次号。\n"
        "二、行程编排\n"
        "4. 每天安排 2-3 个主景点与 1 次正餐，上午 / 下午 / 晚间节奏均衡，避免同城景点来回折返。\n"
        "5. 相邻景点之间给出可执行衔接：需地铁时写明线路、上车站、下车站、站数与预计耗时；不需地铁时按距离选择步行 / 骑行 / 打车并写明预计耗时。\n"
        "6. 每天的市内交通 item 必须写出具体线路与换乘站，transport_summary 汇总主要线路，禁止只写「打车 / 市内交通」。\n"
        "7. 餐饮与住宿建议贴合目的地与预算，写明区域即可，不编造具体店名、票价与实时班次。\n"
        "三、预算与费用\n"
        "8. total_estimated_cost 与 daily_estimated_cost 必须贴合预算且不得超支；金额一律使用数字，单位与 currency 一致。\n"
        "9. 无法核实的门票、票价、车次用「以官方渠道为准」表述，estimated_cost 给出保守估算。\n"
        "四、输出契约（最高优先级）\n"
        "10. 只输出严格 JSON，不要 Markdown 代码块、解释文字或新增字段。\n"
        "11. 字段遵循 PLAN_SCHEMA：days_plan 覆盖每一天，每个 item 必须有 name / type / time / description / estimated_cost / tips。\n"
        "12. description 与 tips 每条不超过 30 字；notes 使用简体中文，务实具体。\n"
        "13. REVISION 非空时输出修改后的完整方案，而不是差异片段或注释。\n"
        "五、语言与风格\n"
        "14. 面向用户的全部内容使用简体中文，语气亲切克制，不用夸张营销词。\n"
        "15. 老人 / 儿童同行、忌口、节奏偏好等 special_requirements 必须在对应日期的安排中体现。"
    ),
}


def decode_upload(file_type: str, content_base64: str) -> str:
    """解析上传文档为纯文本：TXT/MD 直接解码，DOCX/XLSX 解压 XML，PDF 抽取文本片段。"""
    if not content_base64:
        return ""
    try:
        raw = base64.b64decode(content_base64)
    except Exception:
        return ""
    kind = file_type.upper()
    if kind in ("DOCX", "WORD", "XLSX", "EXCEL"):
        try:
            with zipfile.ZipFile(BytesIO(raw)) as archive:
                chunks: list[str] = []
                for name in archive.namelist():
                    if not name.endswith(".xml"):
                        continue
                    try:
                        root = ElementTree.fromstring(archive.read(name))
                        chunks.extend(text.strip() for text in root.itertext() if text.strip())
                    except ElementTree.ParseError:
                        continue
                return " ".join(chunks)[:200_000]
        except (zipfile.BadZipFile, OSError):
            return ""
    if kind == "PDF":
        text = raw.decode("latin-1", errors="ignore")
        pieces = re.findall(r"\(([^)]{2,200})\)", text)
        return " ".join(pieces)[:200_000] or text[:20_000]
    return raw.decode("utf-8", errors="ignore")[:200_000]


class AdminStore:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = Path(db_path or settings.data_dir / "admin.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._needs_graph_rebuild = False
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.db_path), timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _init_db(self) -> None:
        with self._lock, self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    real_name TEXT NOT NULL DEFAULT '',
                    phone TEXT NOT NULL DEFAULT '',
                    email TEXT NOT NULL DEFAULT '',
                    role TEXT NOT NULL DEFAULT '普通用户',
                    status TEXT NOT NULL DEFAULT '正常',
                    password_hash TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS model_platforms (
                    code TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    api_key TEXT NOT NULL DEFAULT '',
                    base_url TEXT NOT NULL DEFAULT '',
                    model TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    remark TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS guide_categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    parent_id INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS guide_docs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category_id INTEGER NOT NULL DEFAULT 1,
                    title TEXT NOT NULL,
                    file_name TEXT NOT NULL DEFAULT '',
                    file_type TEXT NOT NULL DEFAULT 'TXT',
                    size_kb REAL NOT NULL DEFAULT 0,
                    content TEXT NOT NULL DEFAULT '',
                    author TEXT NOT NULL DEFAULT '系统管理员',
                    created_at TEXT NOT NULL,
                    graph_built INTEGER NOT NULL DEFAULT 0,
                    keyword_count INTEGER NOT NULL DEFAULT 0,
                    entity_count INTEGER NOT NULL DEFAULT 0,
                    relation_count INTEGER NOT NULL DEFAULT 0,
                    invalid INTEGER NOT NULL DEFAULT 0,
                    source TEXT NOT NULL DEFAULT 'seed'
                );
                CREATE TABLE IF NOT EXISTS graph_nodes (
                    id TEXT PRIMARY KEY,
                    doc_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    type TEXT NOT NULL,
                    brief TEXT NOT NULL DEFAULT '',
                    x REAL NOT NULL DEFAULT 0,
                    y REAL NOT NULL DEFAULT 0,
                    size INTEGER NOT NULL DEFAULT 18,
                    properties TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS graph_edges (
                    id TEXT PRIMARY KEY,
                    doc_id INTEGER NOT NULL,
                    source TEXT NOT NULL,
                    target TEXT NOT NULL,
                    relation TEXT NOT NULL DEFAULT '关联'
                );
                CREATE INDEX IF NOT EXISTS idx_graph_nodes_doc ON graph_nodes(doc_id);
                CREATE INDEX IF NOT EXISTS idx_graph_edges_doc ON graph_edges(doc_id);
                CREATE TABLE IF NOT EXISTS guide_chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id INTEGER NOT NULL,
                    idx INTEGER NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    topic TEXT NOT NULL DEFAULT '概览',
                    content TEXT NOT NULL DEFAULT '',
                    char_count INTEGER NOT NULL DEFAULT 0,
                    entities TEXT NOT NULL DEFAULT '[]'
                );
                CREATE INDEX IF NOT EXISTS idx_guide_chunks_doc ON guide_chunks(doc_id, idx);
                CREATE TABLE IF NOT EXISTS prompt_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    scene TEXT NOT NULL DEFAULT 'itinerary',
                    content TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    is_default INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS itineraries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    destination TEXT NOT NULL DEFAULT '',
                    start_date TEXT NOT NULL DEFAULT '',
                    days INTEGER NOT NULL DEFAULT 0,
                    travelers INTEGER NOT NULL DEFAULT 0,
                    budget TEXT NOT NULL DEFAULT '',
                    plan TEXT,
                    status TEXT NOT NULL DEFAULT '已确定',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            # 兼容已有数据库：补 source 列，区分内置示例攻略与用户上传的真实文档
            columns = {
                item["name"] for item in connection.execute("PRAGMA table_info(guide_docs)").fetchall()
            }
            if "source" not in columns:
                connection.execute(
                    "ALTER TABLE guide_docs ADD COLUMN source TEXT NOT NULL DEFAULT 'seed'"
                )
                connection.execute(
                    "UPDATE guide_docs SET source = 'upload' WHERE author <> '系统管理员'"
                )
            row = connection.execute(
                "SELECT value FROM meta WHERE key = 'graph_schema_version'"
            ).fetchone()
            if row is None or row["value"] != GRAPH_SCHEMA_VERSION:
                # 同步最新示例攻略（含地铁线路 / 换乘站），并清空旧体系图谱
                connection.executemany(
                    "UPDATE guide_docs SET content = ?, size_kb = ? WHERE title = ?",
                    [
                        (text, round(len(text.encode()) / 1024, 2), title)
                        for _, title, _, text in _DOC_TEMPLATES
                    ],
                )
                connection.execute("DELETE FROM graph_edges")
                connection.execute("DELETE FROM graph_nodes")
                connection.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('graph_schema_version', ?)",
                    (GRAPH_SCHEMA_VERSION,),
                )
                self._needs_graph_rebuild = True
            now = _now()
            # 内置演示账号按用户名幂等补齐；已存在的账号（含用户改过的密码）不覆盖
            existing_users = {
                row[0] for row in connection.execute("SELECT username FROM users").fetchall()
            }
            seed_users = [
                ("test", "测试用户", "12345678902", "test@example.com", "普通用户", "正常", _hash_password("123456"), now),
                ("admin", "系统管理员", "12345678901", "admin@example.com", "管理员", "正常", _hash_password("admin123"), now),
            ]
            missing_users = [row for row in seed_users if row[0] not in existing_users]
            if missing_users:
                connection.executemany(
                    "INSERT INTO users (username, real_name, phone, email, role, status, password_hash, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    missing_users,
                )
            # 每次启动补齐新增平台；已存在（含用户编辑过的密钥）的记录不覆盖
            connection.executemany(
                "INSERT OR IGNORE INTO model_platforms "
                "(code, name, base_url, model, enabled, remark, updated_at) "
                "VALUES (?, ?, ?, ?, 1, ?, ?)",
                [
                    (row["code"], row["name"], row["base_url"], row["model"], row["remark"], now)
                    for row in PLATFORM_SEEDS
                ],
            )
            if connection.execute("SELECT COUNT(*) FROM guide_categories").fetchone()[0] == 0:
                connection.executemany(
                    "INSERT INTO guide_categories (id, name, parent_id) VALUES (?, ?, 0)",
                    [(index + 1, name) for index, name in enumerate(CATEGORY_SEEDS)],
                )
            if connection.execute("SELECT COUNT(*) FROM guide_docs").fetchone()[0] == 0:
                self._insert_guides(connection, _DOC_TEMPLATES, now)
            curated = connection.execute(
                "SELECT value FROM meta WHERE key = 'curated_version'"
            ).fetchone()
            if curated is None or curated["value"] != CURATED_VERSION:
                added = self._insert_guides(connection, CURATED_GUIDES, now)
                connection.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('curated_version', ?)",
                    (CURATED_VERSION,),
                )
                self._needs_graph_rebuild = True
                logger.info("精选攻略包已导入 | count=%d", added)
            if connection.execute("SELECT COUNT(*) FROM prompt_templates").fetchone()[0] == 0:
                connection.execute(
                    "INSERT INTO prompt_templates (name, scene, content, enabled, is_default, updated_at) "
                    "VALUES (?, 'itinerary', ?, 1, 1, ?)",
                    (DEFAULT_PROMPT_TEMPLATE["name"], DEFAULT_PROMPT_TEMPLATE["content"], now),
                )
            version = connection.execute(
                "SELECT value FROM meta WHERE key = 'prompt_template_version'"
            ).fetchone()
            if version is None or version["value"] != PROMPT_TEMPLATE_VERSION:
                # 只升级仍是旧内置文案的默认模板，用户自行编辑过的模板不覆盖
                connection.execute(
                    "UPDATE prompt_templates SET name = ?, content = ?, updated_at = ? "
                    "WHERE scene = 'itinerary' AND is_default = 1 "
                    "AND content LIKE '【用户自定义行程要求】%'",
                    (DEFAULT_PROMPT_TEMPLATE["name"], DEFAULT_PROMPT_TEMPLATE["content"], now),
                )
                connection.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('prompt_template_version', ?)",
                    (PROMPT_TEMPLATE_VERSION,),
                )
        logger.info("管理模块存储就绪 | path=%s", self.db_path)

    @staticmethod
    def _insert_guides(
        connection: sqlite3.Connection,
        guides: list[tuple[int, str, str, str]],
        now: str,
    ) -> int:
        """按标题幂等写入攻略文档，返回新增条数。"""
        existing = {row[0] for row in connection.execute("SELECT title FROM guide_docs").fetchall()}
        rows = []
        for category_id, title, file_type, text in guides:
            if title in existing:
                continue
            ext = {"TXT": "txt", "PDF": "pdf", "WORD": "docx", "EXCEL": "xlsx"}.get(file_type, "txt")
            rows.append((
                category_id, title, f"{title}.{ext}", file_type,
                round(len(text.encode()) / 1024, 2), text, now,
            ))
        if rows:
            connection.executemany(
                "INSERT INTO guide_docs (category_id, title, file_name, file_type, size_kb, content, author, created_at, graph_built, keyword_count, entity_count, relation_count) "
                "VALUES (?, ?, ?, ?, ?, ?, '系统管理员', ?, 0, 0, 0, 0)",
                rows,
            )
        return len(rows)

    def import_curated_guides(self) -> int:
        """界面「导入精选攻略」按钮：幂等补齐内置精选攻略。"""
        with self._lock, self._connect() as connection:
            return self._insert_guides(connection, CURATED_GUIDES, _now())

    # ---------------- 用户 ----------------
    @staticmethod
    def _user_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {key: row[key] for key in (
            "id", "username", "real_name", "phone", "email", "role", "status", "created_at"
        )}

    def list_users(
        self, *, username: str = "", real_name: str = "", role: str = "", status: str = "",
        page: int = 1, page_size: int = 10,
    ) -> tuple[list[dict[str, Any]], int]:
        clauses, params = [], []
        for column, value in (("username", username), ("real_name", real_name), ("role", role), ("status", status)):
            if value.strip():
                clauses.append(f"{column} LIKE ?")
                params.append(f"%{value.strip()}%")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock, self._connect() as connection:
            total = connection.execute(f"SELECT COUNT(*) FROM users {where}", params).fetchone()[0]
            rows = connection.execute(
                f"SELECT * FROM users {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                [*params, page_size, (page - 1) * page_size],
            ).fetchall()
        return [self._user_dict(row) for row in rows], total

    def create_user(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = _now()
        with self._lock, self._connect() as connection:
            try:
                cursor = connection.execute(
                    "INSERT INTO users (username, real_name, phone, email, role, status, password_hash, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        payload["username"].strip(), payload.get("real_name", "").strip(),
                        payload.get("phone", "").strip(), payload.get("email", "").strip(),
                        payload.get("role") or "普通用户", payload.get("status") or "正常",
                        _hash_password(payload.get("password") or "123456"), now,
                    ),
                )
                row = connection.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
            except sqlite3.IntegrityError as exc:
                raise ValueError("用户名已存在") from exc
        return self._user_dict(row)

    def update_user(self, user_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
        allowed = ("username", "real_name", "phone", "email", "role", "status")
        fields = [f"{key} = ?" for key in allowed if key in payload]
        values = [str(payload[key]).strip() for key in allowed if key in payload]
        if not fields:
            return self.get_user(user_id)
        with self._lock, self._connect() as connection:
            try:
                cursor = connection.execute(
                    f"UPDATE users SET {', '.join(fields)} WHERE id = ?", [*values, user_id]
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("用户名已存在") from exc
            if cursor.rowcount == 0:
                return None
            row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self._user_dict(row)

    def get_user(self, user_id: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self._user_dict(row) if row else None

    def delete_user(self, user_id: int) -> bool:
        with self._lock, self._connect() as connection:
            return connection.execute("DELETE FROM users WHERE id = ?", (user_id,)).rowcount > 0

    def reset_password(self, user_id: int, password: str) -> bool:
        with self._lock, self._connect() as connection:
            return connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (_hash_password(password or "123456"), user_id),
            ).rowcount > 0

    def toggle_user(self, user_id: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT status FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                return None
            status = "禁用" if row["status"] == "正常" else "正常"
            connection.execute("UPDATE users SET status = ? WHERE id = ?", (status, user_id))
        return self.get_user(user_id)

    # ---------------- 模型平台 ----------------
    def list_platforms(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute("SELECT * FROM model_platforms ORDER BY code").fetchall()
        result = []
        for row in rows:
            secret = row["api_key"]
            result.append({
                "code": row["code"], "name": row["name"],
                "api_key_masked": _mask(secret), "api_key_configured": bool(secret),
                "base_url": row["base_url"], "model": row["model"],
                "enabled": bool(row["enabled"]), "remark": row["remark"],
                "updated_at": row["updated_at"],
            })
        return result

    def get_platform(self, code: str) -> dict[str, Any] | None:
        return next((item for item in self.list_platforms() if item["code"] == code), None)

    def update_platform(self, code: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        mapping = {
            "name": "name", "api_key": "api_key", "base_url": "base_url",
            "model": "model", "enabled": "enabled", "remark": "remark",
        }
        fields, values = [], []
        for key, column in mapping.items():
            if key not in payload or payload[key] is None:
                continue
            value = payload[key]
            fields.append(f"{column} = ?")
            values.append(int(bool(value)) if key == "enabled" else str(value).strip())
        if not fields:
            return self.get_platform(code)
        fields.append("updated_at = ?")
        values.extend([_now(), code])
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                f"UPDATE model_platforms SET {', '.join(fields)} WHERE code = ?", values
            )
            if cursor.rowcount == 0:
                return None
        return self.get_platform(code)

    # ---------------- 攻略库 ----------------
    @staticmethod
    def _doc_dict(row: sqlite3.Row, category_name: str = "") -> dict[str, Any]:
        built = bool(row["graph_built"])
        return {
            "id": row["id"], "category_id": row["category_id"], "category_name": category_name,
            "title": row["title"], "file_name": row["file_name"], "file_type": row["file_type"],
            "size_kb": row["size_kb"], "content": row["content"], "author": row["author"],
            "created_at": row["created_at"], "graph_built": built,
            "status": "无有效知识" if row["invalid"] else ("已构建" if built else "未构建"),
            "keyword_count": row["keyword_count"], "entity_count": row["entity_count"],
            "relation_count": row["relation_count"],
            "source": row["source"] if "source" in row.keys() else "seed",
        }

    def list_categories(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT c.id, c.name, c.parent_id, COUNT(d.id) AS count "
                "FROM guide_categories c LEFT JOIN guide_docs d ON d.category_id = c.id "
                "GROUP BY c.id ORDER BY c.id"
            ).fetchall()
        return [dict(row) for row in rows]

    def list_docs(self, category_id: int = 0, keyword: str = "") -> list[dict[str, Any]]:
        clauses, params = [], []
        if category_id:
            clauses.append("d.category_id = ?")
            params.append(category_id)
        if keyword.strip():
            clauses.append("(d.title LIKE ? OR d.content LIKE ?)")
            params.extend([f"%{keyword.strip()}%"] * 2)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                f"SELECT d.*, c.name AS category_name FROM guide_docs d "
                f"LEFT JOIN guide_categories c ON c.id = d.category_id {where} ORDER BY d.id DESC",
                params,
            ).fetchall()
        return [self._doc_dict(row, row["category_name"] or "") for row in rows]

    def get_doc(self, doc_id: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT d.*, c.name AS category_name FROM guide_docs d "
                "LEFT JOIN guide_categories c ON c.id = d.category_id WHERE d.id = ?",
                (doc_id,),
            ).fetchone()
        return self._doc_dict(row, row["category_name"] or "") if row else None

    def create_doc(self, payload: dict[str, Any]) -> dict[str, Any]:
        raw = decode_upload(payload.get("file_type", "TXT"), payload.get("content_base64", ""))
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO guide_docs (category_id, title, file_name, file_type, size_kb, content, author, created_at, invalid, source) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'upload')",
                (
                    payload.get("category_id") or 1, payload["title"].strip(),
                    payload["file_name"].strip(), payload.get("file_type", "TXT").upper(),
                    round(len(raw.encode()) / 1024, 2), raw,
                    payload.get("author") or "系统管理员", _now(), int(not raw.strip()),
                ),
            )
            doc_id = int(cursor.lastrowid or 0)
        return self.get_doc(doc_id) or {}

    def delete_doc(self, doc_id: int) -> bool:
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM graph_nodes WHERE doc_id = ?", (doc_id,))
            connection.execute("DELETE FROM graph_edges WHERE doc_id = ?", (doc_id,))
            return connection.execute("DELETE FROM guide_docs WHERE id = ?", (doc_id,)).rowcount > 0

    def stats(self) -> dict[str, Any]:
        docs = self.list_docs()
        by_type: dict[str, int] = {}
        for doc in docs:
            by_type[doc["file_type"]] = by_type.get(doc["file_type"], 0) + 1
        return {
            "total": len(docs), "by_type": by_type,
            "built": sum(1 for doc in docs if doc["status"] == "已构建"),
            "unbuilt": sum(1 for doc in docs if doc["status"] == "未构建"),
            "invalid": sum(1 for doc in docs if doc["status"] == "无有效知识"),
            "categories": len(self.list_categories()),
        }

    # ---------------- 图谱 ----------------
    def save_graph(
        self, doc_id: int, nodes: list[dict[str, Any]], edges: list[dict[str, Any]],
        *, keyword_count: int = 0,
    ) -> None:
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM graph_nodes WHERE doc_id = ?", (doc_id,))
            connection.execute("DELETE FROM graph_edges WHERE doc_id = ?", (doc_id,))
            connection.executemany(
                "INSERT INTO graph_nodes (id, doc_id, name, type, brief, x, y, size, properties) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        node["id"], doc_id, node["name"], node["type"], node.get("brief", ""),
                        node.get("x", 0), node.get("y", 0), node.get("size", 18),
                        json.dumps(node.get("properties", {}), ensure_ascii=False),
                    )
                    for node in nodes
                ],
            )
            connection.executemany(
                "INSERT INTO graph_edges (id, doc_id, source, target, relation) VALUES (?, ?, ?, ?, ?)",
                [(edge["id"], doc_id, edge["source"], edge["target"], edge["relation"]) for edge in edges],
            )
            connection.execute(
                "UPDATE guide_docs SET graph_built = 1, invalid = ?, keyword_count = ?, "
                "entity_count = ?, relation_count = ? WHERE id = ?",
                (int(not nodes), keyword_count, len(nodes), len(edges), doc_id),
            )

    def get_graph(self, doc_id: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        with self._lock, self._connect() as connection:
            node_rows = connection.execute(
                "SELECT id, name, type, brief, x, y, size, properties FROM graph_nodes WHERE doc_id = ?",
                (doc_id,),
            ).fetchall()
            edge_rows = connection.execute(
                "SELECT id, source, target, relation FROM graph_edges WHERE doc_id = ?", (doc_id,)
            ).fetchall()
        nodes = []
        for row in node_rows:
            item = dict(row)
            try:
                item["properties"] = json.loads(item["properties"] or "{}")
            except json.JSONDecodeError:
                item["properties"] = {}
            nodes.append(item)
        return nodes, [dict(row) for row in edge_rows]

    def node_detail(self, doc_id: int, node_id: str) -> dict[str, Any] | None:
        nodes, edges = self.get_graph(doc_id)
        node = next((item for item in nodes if item["id"] == node_id), None)
        if node is None:
            return None
        by_id = {item["id"]: item for item in nodes}
        neighbors = []
        for edge in edges:
            if edge["source"] != node_id and edge["target"] != node_id:
                continue
            other_id = edge["target"] if edge["source"] == node_id else edge["source"]
            other = by_id.get(other_id)
            if other:
                neighbors.append({
                    "name": other["name"], "type": other["type"],
                    "relation": edge["relation"],
                })
        properties = {str(key): str(value) for key, value in (node.get("properties") or {}).items()}
        return {
            "id": node["id"], "name": node["name"], "type": node["type"],
            "brief": node.get("brief", ""), "properties": properties, "neighbors": neighbors,
        }

    def all_graph_data(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """跨全部攻略文档聚合图数据，供 GraphRAG 检索。"""
        with self._lock, self._connect() as connection:
            nodes = [
                dict(row) for row in connection.execute(
                    "SELECT id, doc_id, name, type, brief FROM graph_nodes"
                ).fetchall()
            ]
            edges = [
                dict(row) for row in connection.execute(
                    "SELECT id, doc_id, source, target, relation FROM graph_edges"
                ).fetchall()
            ]
        return nodes, edges

    # ---------------- 语义切分 ----------------
    def save_chunks(self, doc_id: int, chunks: list[dict[str, Any]]) -> None:
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM guide_chunks WHERE doc_id = ?", (doc_id,))
            connection.executemany(
                "INSERT INTO guide_chunks (doc_id, idx, title, topic, content, char_count, entities) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        doc_id, chunk["index"], chunk.get("title", ""), chunk.get("topic", "概览"),
                        chunk.get("content", ""), chunk.get("char_count", 0),
                        json.dumps(chunk.get("entities", []), ensure_ascii=False),
                    )
                    for chunk in chunks
                ],
            )

    def get_chunks(self, doc_id: int) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT idx, title, topic, content, char_count, entities FROM guide_chunks "
                "WHERE doc_id = ? ORDER BY idx ASC", (doc_id,)
            ).fetchall()
        result = []
        for row in rows:
            try:
                entities = json.loads(row["entities"] or "[]")
            except json.JSONDecodeError:
                entities = []
            result.append({
                "index": row["idx"], "title": row["title"], "topic": row["topic"],
                "content": row["content"], "char_count": row["char_count"], "entities": entities,
            })
        return result

    # ---------------- Prompt 模板 ----------------
    @staticmethod
    def _prompt_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"], "name": row["name"], "scene": row["scene"],
            "content": row["content"], "enabled": bool(row["enabled"]),
            "is_default": bool(row["is_default"]), "updated_at": row["updated_at"],
        }

    def list_prompt_templates(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM prompt_templates ORDER BY is_default DESC, id ASC"
            ).fetchall()
        return [self._prompt_dict(row) for row in rows]

    def create_prompt_template(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock, self._connect() as connection:
            if payload.get("is_default"):
                connection.execute(
                    "UPDATE prompt_templates SET is_default = 0 WHERE scene = ?",
                    (payload.get("scene") or "itinerary",),
                )
            cursor = connection.execute(
                "INSERT INTO prompt_templates (name, scene, content, enabled, is_default, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    payload["name"].strip(), payload.get("scene") or "itinerary",
                    payload.get("content", ""), int(bool(payload.get("enabled", True))),
                    int(bool(payload.get("is_default"))), _now(),
                ),
            )
            row = connection.execute(
                "SELECT * FROM prompt_templates WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        return self._prompt_dict(row)

    def update_prompt_template(
        self, template_id: int, payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            if payload.get("is_default"):
                connection.execute("UPDATE prompt_templates SET is_default = 0")
            fields, values = [], []
            for key in ("name", "scene", "content", "enabled", "is_default"):
                if key not in payload:
                    continue
                fields.append(f"{key} = ?")
                value = payload[key]
                values.append(int(bool(value)) if key in ("enabled", "is_default") else str(value))
            if not fields:
                row = connection.execute(
                    "SELECT * FROM prompt_templates WHERE id = ?", (template_id,)
                ).fetchone()
                return self._prompt_dict(row) if row else None
            connection.execute(
                f"UPDATE prompt_templates SET {', '.join(fields)}, updated_at = ? WHERE id = ?",
                [*values, _now(), template_id],
            )
            row = connection.execute(
                "SELECT * FROM prompt_templates WHERE id = ?", (template_id,)
            ).fetchone()
        return self._prompt_dict(row) if row else None

    def delete_prompt_template(self, template_id: int) -> bool:
        with self._lock, self._connect() as connection:
            return connection.execute(
                "DELETE FROM prompt_templates WHERE id = ?", (template_id,)
            ).rowcount > 0

    def activate_prompt_template(self, template_id: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT scene FROM prompt_templates WHERE id = ?", (template_id,)
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "UPDATE prompt_templates SET is_default = 0 WHERE scene = ?", (row["scene"],)
            )
            connection.execute(
                "UPDATE prompt_templates SET is_default = 1, enabled = 1, updated_at = ? WHERE id = ?",
                (_now(), template_id),
            )
            updated = connection.execute(
                "SELECT * FROM prompt_templates WHERE id = ?", (template_id,)
            ).fetchone()
        return self._prompt_dict(updated)

    def active_prompt(self, scene: str = "itinerary") -> str:
        """Agent 生成行程时读取的默认启用模板。"""
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT content FROM prompt_templates WHERE scene = ? AND enabled = 1 "
                "AND is_default = 1 ORDER BY id DESC LIMIT 1",
                (scene,),
            ).fetchone()
        return (row["content"] if row else "") or ""

    # ---------------- 行程单 ----------------
    @staticmethod
    def _itinerary_dict(row: sqlite3.Row, with_plan: bool = False) -> dict[str, Any]:
        plan = None
        if row["plan"]:
            try:
                plan = json.loads(row["plan"])
            except json.JSONDecodeError:
                plan = None
        item_count = sum(
            len(day.get("items") or []) for day in (plan or {}).get("days_plan") or []
        )
        data = {
            "id": row["id"], "session_id": row["session_id"], "title": row["title"],
            "destination": row["destination"], "start_date": row["start_date"],
            "days": row["days"], "travelers": row["travelers"], "budget": row["budget"],
            "status": row["status"], "created_at": row["created_at"],
            "updated_at": row["updated_at"], "item_count": item_count,
            "total_estimated_cost": (plan or {}).get("total_estimated_cost") or 0,
        }
        if with_plan:
            data["plan"] = plan
        return data

    def upsert_itinerary(self, session_id: str, plan: dict[str, Any]) -> int:
        """同一会话只保留一份「最终确定」行程，方案更新时覆盖。"""
        title = str(plan.get("title") or "旅行行程")
        now = _now()
        payload = json.dumps(plan, ensure_ascii=False)
        with self._lock, self._connect() as connection:
            existing = connection.execute(
                "SELECT id, created_at FROM itineraries WHERE session_id = ?", (session_id,)
            ).fetchone()
            if existing:
                connection.execute(
                    "UPDATE itineraries SET title = ?, destination = ?, start_date = ?, days = ?, "
                    "travelers = ?, budget = ?, plan = ?, updated_at = ? WHERE session_id = ?",
                    (
                        title, str(plan.get("destination") or ""), str(plan.get("start_date") or ""),
                        int(plan.get("days") or 0), int(plan.get("travelers") or 0),
                        str(plan.get("budget") or ""), payload, now, session_id,
                    ),
                )
                return int(existing["id"])
            cursor = connection.execute(
                "INSERT INTO itineraries (session_id, title, destination, start_date, days, "
                "travelers, budget, plan, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, '已确定', ?, ?)",
                (
                    session_id, title, str(plan.get("destination") or ""),
                    str(plan.get("start_date") or ""), int(plan.get("days") or 0),
                    int(plan.get("travelers") or 0), str(plan.get("budget") or ""),
                    payload, now, now,
                ),
            )
            return int(cursor.lastrowid or 0)

    def list_itineraries(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM itineraries ORDER BY updated_at DESC, id DESC"
            ).fetchall()
        return [self._itinerary_dict(row) for row in rows]

    def get_itinerary(self, itinerary_id: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM itineraries WHERE id = ?", (itinerary_id,)
            ).fetchone()
        return self._itinerary_dict(row, with_plan=True) if row else None

    def delete_itinerary(self, itinerary_id: int) -> bool:
        with self._lock, self._connect() as connection:
            return connection.execute(
                "DELETE FROM itineraries WHERE id = ?", (itinerary_id,)
            ).rowcount > 0

    def delete_itineraries(self, itinerary_ids: list[int]) -> int:
        """批量删除行程单，返回实际删除条数；不存在的 id 自动忽略。"""
        unique = list(dict.fromkeys(itinerary_ids))
        if not unique:
            return 0
        placeholders = ",".join("?" for _ in unique)
        with self._lock, self._connect() as connection:
            return connection.execute(
                f"DELETE FROM itineraries WHERE id IN ({placeholders})", unique
            ).rowcount


admin_store = AdminStore()
