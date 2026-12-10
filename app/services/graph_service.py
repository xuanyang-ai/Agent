"""攻略文档实体 / 关系解析、知识图谱构建与 GraphRAG 检索。

实体体系：城市 / 目的地 / 景点 / 酒店 / 交通站点 / 交通线路 / 地铁线路 /
地铁站 / 餐饮 / 旅行主题。
关系体系：包含景点、住宿推荐、邻近、交通枢纽、经停、换乘、接驳、
步行可达、可到达、市内轨道、连接城市、附近美食、适合主题、指向目的地等。

默认把节点与边写入内置 SQLite（保证离线联调）；配置 NEO4J_URI 后
同步 MERGE 到 Neo4j。travel_context() 把与目的地相关的子图压缩成
可注入 LLM Prompt 的上下文，实现「规划前先查图谱」的 GraphRAG 链路。
"""
from __future__ import annotations

import math
import re
from typing import Any

import httpx

from app.config import settings
from app.services.admin_store import admin_store
from app.services.region_service import all_cities, normalize_city
from app.utils.logger import get_logger

logger = get_logger(__name__)

TYPE_ORDER = (
    "城市", "目的地", "景点", "酒店", "交通站点", "交通线路",
    "地铁线路", "地铁站", "餐饮", "旅行主题",
)
TYPE_COLORS = {
    "城市": "#2f8f84", "目的地": "#f2763b", "景点": "#4b86c8",
    "酒店": "#d9534f", "交通站点": "#3f7f9d", "交通线路": "#896ac4",
    "地铁线路": "#6c4ba6", "地铁站": "#4b86c8", "餐饮": "#d3942a",
    "旅行主题": "#3f9d6d",
}

_ROUTE_RE = re.compile(r"\b(?:G|D|C|Z|K|TR|SC|MU|CA|HU|ZH|HO)\d{2,5}\b")
_SUBWAY_LINE_RE = re.compile(
    r"[\u4e00-\u9fa5A-Za-z0-9]{0,6}(?:地铁|轨道交通|轻轨)\s*[0-9一二三四五六七八九十]{1,3}\s*号线"
)
_HOTEL_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z0-9]{2,12}(?:酒店|宾馆|客栈|民宿)")
_SPOT_RE = re.compile(
    r"[\u4e00-\u9fa5A-Za-z0-9]{2,14}"
    r"(?:景区|公园|博物馆|博物院|古街|巷子|巷|古镇|广场|湖|草原|塔|寺|山|湿地|"
    r"基地|度假区|步行街|乐园|大世界|三塔|宫殿|遗址|海滨|动物园|文化区|冰雪大世界)"
)
_STATION_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z0-9]{2,14}(?:国际机场|机场|高铁站|火车站|站|口岸)")
_FOOD_RE = re.compile(
    r"[\u4e00-\u9fa5]{2,10}(?:小吃|美食|特色菜|烤鸭|火锅|豆腐|糕点|餐厅)"
)
_THEME_RE = re.compile(r"(?:亲子|美食|人文|自然风光|休闲|摄影|自驾|避暑|赏花|研学)")

_SUBWAY_STATIONS: tuple[str, ...] = (
    "人民广场站", "陆家嘴站", "南京东路站", "豫园站", "天安门东站",
    "颐和园北宫门站", "前门站", "奥林匹克公园站", "春熙路站", "宽窄巷子站",
    "龙翔桥站", "定安路站", "公园前站", "广州塔站", "钟楼站", "大雁塔站",
    "西湖景区站", "外滩站",
)
_SENTENCE_SPLIT = re.compile(r"[。！？!?；;\n]+")
_WORD_RE = re.compile(r"[\u4e00-\u9fa5]{2,6}")

# 正则容易把整句吞成「实体」，这些连词 / 动词出现时丢弃该候选
_NOISE_WORDS = (
    "建议", "抵达", "入住", "前往", "游览", "靠近", "推荐", "出发", "返回",
    "从", "到", "乘", "后", "再", "内", "与", "和", "按", "含", "可", "经",
    "在", "的", "或", "并", "先", "约", "由", "以", "为",
)
_LEADING_NOISE = re.compile(
    r"^(?:建议|抵达|入住|前往|游览|靠近|推荐|出发|返回|从|到|乘|后|再|内|"
    r"按|含|可|经|在|并|先|约|由|以|为|与|和|的|或)+"
)


def normalize_candidate(name: str) -> str:
    """把「游览中山陵景区」「乘…到新街口站」等长候选裁成干净的实体名。"""
    text = _LEADING_NOISE.sub("", name).strip()
    for _ in range(3):
        best = ""
        for word in _NOISE_WORDS:
            index = text.rfind(word)
            if index < 0:
                continue
            tail = text[index + len(word):].strip()
            if tail and len(tail) <= 10 and len(tail) > len(best):
                best = tail
        if not best or best == text:
            break
        text = best
    return text


def keywords(text: str, limit: int = 24) -> list[str]:
    """按词频抽取文档关键词，供「提取内容」与图谱统计使用。"""
    counts: dict[str, int] = {}
    for word in _WORD_RE.findall(text or ""):
        if len(word) >= 2:
            counts[word] = counts.get(word, 0) + 1
    return [word for word, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]]


def _relation(type_a: str, type_b: str) -> str:
    """按实体类型推断关系语义；同句共现时调用。"""
    pair = {type_a, type_b}
    if "地铁线路" in pair and "地铁站" in pair:
        return "经停"
    if "地铁站" in pair and "景点" in pair:
        return "步行可达"
    if "地铁线路" in pair and "景点" in pair:
        return "可到达"
    if "地铁线路" in pair and "交通线路" in pair:
        return "换乘"
    if "城市" in pair and "地铁线路" in pair:
        return "市内轨道"
    if "交通线路" in pair and "交通站点" in pair:
        return "经停"
    if "交通线路" in pair and "城市" in pair:
        return "连接城市"
    if "城市" in pair and "景点" in pair:
        return "包含景点"
    if "城市" in pair and "酒店" in pair:
        return "住宿推荐"
    if "城市" in pair and "交通站点" in pair:
        return "交通枢纽"
    if "酒店" in pair and "景点" in pair:
        return "邻近"
    if "酒店" in pair and "交通站点" in pair:
        return "接驳"
    if "交通站点" in pair and "景点" in pair:
        return "接驳"
    if "餐饮" in pair and "景点" in pair:
        return "附近美食"
    if "旅行主题" in pair:
        return "适合主题"
    if "目的地" in pair:
        return "指向目的地"
    return "关联"


def extract_entities(text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """从文档中抽取地点 / 酒店 / 景点 / 地铁交通实体，并按同句共现建立关系。"""
    cities = sorted(all_cities(), key=len, reverse=True)
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[str, dict[str, Any]] = {}
    seen_pairs: set[tuple[str, str]] = set()

    def add(name: str, kind: str, sentence: str) -> bool:
        name = name.strip()
        if not name or len(name) > 14:
            return False
        # 词典命中的城市 / 地铁站可信，其余类型过滤掉整句式候选
        if kind not in ("城市", "目的地", "地铁站") and any(
            word in name for word in _NOISE_WORDS
        ):
            return False
        if name not in nodes:
            nodes[name] = {
                "id": f"n{len(nodes) + 1}", "name": name, "type": kind,
                "brief": sentence.strip()[:70], "size": 18,
                "properties": {"类别": kind, "来源": "攻略文档解析"},
            }
        elif kind == "城市" and nodes[name]["type"] in ("景点", "餐饮"):
            nodes[name]["type"] = "城市"
        return True

    for sentence in _SENTENCE_SPLIT.split(text or ""):
        if not sentence.strip():
            continue
        found: list[tuple[str, str]] = []

        def collect(pattern: re.Pattern[str], kind: str) -> None:
            for match in list(pattern.finditer(sentence))[:6]:
                raw = match.group(0)
                cleaned = normalize_candidate(raw)
                # 同时尝试原始匹配与清洗后的短名，兼顾准确率与召回率
                for name in dict.fromkeys((raw, cleaned)):
                    if not any(existing == name for existing, _ in found) and add(name, kind, sentence):
                        found.append((name, kind))

        def collect_names(names: list[str], kind: str) -> None:
            for name in names[:6]:
                if name in sentence and not any(existing == name for existing, _ in found):
                    if add(name, kind, sentence):
                        found.append((name, kind))

        def collect_subway(sentence_text: str) -> None:
            """地铁线路名去掉「内建议乘」等前缀，尽量保留城市名。"""
            for match in list(_SUBWAY_LINE_RE.finditer(sentence_text))[:6]:
                raw = match.group(0)
                marker = re.search(r"(?:地铁|轨道交通|轻轨)", raw)
                if not marker:
                    continue
                prefix, core = raw[: marker.start()], raw[marker.start():]
                city = next((name for name in cities if prefix.endswith(name)), "")
                name = f"{city}{core}" if city else core
                if not any(existing == name for existing, _ in found) and add(name, "地铁线路", sentence):
                    found.append((name, "地铁线路"))

        collect_subway(sentence)
        collect(_ROUTE_RE, "交通线路")
        collect_names([name for name in _SUBWAY_STATIONS if name in sentence], "地铁站")
        collect(_HOTEL_RE, "酒店")
        collect(_SPOT_RE, "景点")
        collect(_STATION_RE, "交通站点")
        collect(_FOOD_RE, "餐饮")
        collect(_THEME_RE, "旅行主题")
        for city in cities:
            if len(city) >= 2 and city in sentence and len([n for n, _ in found if city in n]) == 0:
                if add(city, "城市", sentence):
                    found.append((city, "城市"))
                if len(found) > 14:
                    break
        if "目的地" in sentence:
            tail = sentence.split("目的地", 1)[1][:12]
            target = re.split(r"[，,。、\s]", tail)[0]
            if target and len(target) >= 2 and add(target, "目的地", sentence):
                found.append((target, "目的地"))

        # 同句共现建立关系，每句最多 6 条，避免完全图
        unique = list(dict.fromkeys(found))[:8]
        for index, (name_a, type_a) in enumerate(unique):
            for name_b, type_b in unique[index + 1:]:
                if name_a == name_b or name_a not in nodes or name_b not in nodes or len(edges) >= 120:
                    continue
                key = (name_a, name_b)
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)
                edges[f"e{len(edges) + 1}"] = {
                    "id": f"e{len(edges) + 1}", "source": nodes[name_a]["id"],
                    "target": nodes[name_b]["id"], "relation": _relation(type_a, type_b),
                }
            if len(edges) >= 120:
                break

    node_list = list(nodes.values())
    edge_list = list(edges.values())
    degree: dict[str, int] = {}
    for edge in edge_list:
        degree[edge["source"]] = degree.get(edge["source"], 0) + 1
        degree[edge["target"]] = degree.get(edge["target"], 0) + 1
    for node in node_list:
        node["size"] = 16 + min(degree.get(node["id"], 0), 8) * 2

    grouped: dict[str, list[dict[str, Any]]] = {kind: [] for kind in TYPE_ORDER}
    for node in node_list:
        grouped.setdefault(node["type"], []).append(node)
    for type_index, kind in enumerate(TYPE_ORDER):
        group = grouped.get(kind, [])
        radius = 12 + type_index * 4.6
        for index, node in enumerate(group):
            angle = 2 * math.pi * index / max(len(group), 1) + type_index * 0.35
            node["properties"]["颜色"] = TYPE_COLORS.get(kind, "#8d8378")
            node["x"] = round(50 + radius * 1.45 * math.cos(angle), 2)
            node["y"] = round(50 + radius * math.sin(angle), 2)

    return node_list, edge_list, len({w for w in _WORD_RE.findall(text or "") if len(w) >= 2})


def _neo4j_sync(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> bool:
    """Neo4j 为可选增强：未配置 / 未安装驱动 / 连接失败时静默降级。"""
    if not settings.NEO4J_URI.strip():
        return False
    try:
        from neo4j import GraphDatabase  # type: ignore[import-not-found]
    except ImportError:
        logger.warning("未安装 neo4j 驱动，知识图谱仅写入内置 SQLite")
        return False
    driver = None
    try:
        driver = GraphDatabase.driver(
            settings.NEO4J_URI.strip(),
            auth=(settings.NEO4J_USER.strip(), settings.NEO4J_PASSWORD.strip()),
        )
        by_id = {node["id"]: node for node in nodes}
        with driver.session(database=settings.NEO4J_DATABASE.strip() or "neo4j") as session:
            for node in nodes:
                session.run(
                    "MERGE (n:TravelEntity {name: $name}) SET n.type = $type, n.brief = $brief",
                    name=node["name"], type=node["type"], brief=node.get("brief", ""),
                )
            for edge in edges:
                source, target = by_id.get(edge["source"]), by_id.get(edge["target"])
                if not source or not target:
                    continue
                session.run(
                    "MATCH (a:TravelEntity {name: $source}), (b:TravelEntity {name: $target}) "
                    "MERGE (a)-[r:RELATES {type: $relation}]->(b)",
                    source=source["name"], target=target["name"], relation=edge["relation"],
                )
        return True
    except Exception as exc:
        logger.warning("Neo4j 同步失败，已降级到内置图存储 | error=%s", exc)
        return False
    finally:
        if driver is not None:
            try:
                driver.close()
            except Exception:
                pass


CYPHER_EXAMPLE = (
    "MATCH (c:TravelEntity {name:'上海'})-[r:RELATES]->(s:TravelEntity) "
    "WHERE r.type IN ['包含景点','市内轨道','住宿推荐'] RETURN c, r, s"
)


def _scope_ids(
    doc_id: int, nodes: list[dict[str, Any]], edges: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """节点 / 边主键按文档加前缀，避免多篇文档的 n1 / e1 互相冲突。"""
    prefix = f"d{doc_id}-"
    id_map = {node["id"]: f"{prefix}{node['id']}" for node in nodes}
    scoped_nodes = [{**node, "id": id_map[node["id"]]} for node in nodes]
    scoped_edges = [
        {
            **edge,
            "id": f"{prefix}{edge['id']}",
            "source": id_map.get(edge["source"], f"{prefix}{edge['source']}"),
            "target": id_map.get(edge["target"], f"{prefix}{edge['target']}"),
        }
        for edge in edges
    ]
    return scoped_nodes, scoped_edges


def build(doc_id: int) -> dict[str, Any] | None:
    """解析文档 → 保存节点/边 → 可选同步 Neo4j → 返回图谱数据。"""
    doc = admin_store.get_doc(doc_id)
    if doc is None:
        return None
    nodes, edges, keyword_count = extract_entities(doc["content"])
    nodes, edges = _scope_ids(doc_id, nodes, edges)
    admin_store.save_graph(doc_id, nodes, edges, keyword_count=keyword_count)
    backend = "neo4j" if _neo4j_sync(nodes, edges) else "sqlite"
    return {
        "doc_id": doc_id, "nodes": nodes, "edges": edges,
        "backend": backend, "cypher": CYPHER_EXAMPLE,
    }


def read(doc_id: int) -> dict[str, Any] | None:
    if admin_store.get_doc(doc_id) is None:
        return None
    nodes, edges = admin_store.get_graph(doc_id)
    return {
        "doc_id": doc_id, "nodes": nodes, "edges": edges,
        "backend": "neo4j" if settings.NEO4J_URI.strip() else "sqlite",
        "cypher": CYPHER_EXAMPLE,
    }


def rebuild_all() -> int:
    """重建全部攻略图谱：实体体系升级或首次启动时调用。"""
    count = 0
    for doc in admin_store.list_docs():
        if build(doc["id"]) is not None:
            count += 1
    return count


def travel_context(destination: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """GraphRAG 检索：按目的地抽取相关子图，压缩成可注入 Prompt 的上下文。

    优先命中名称含目的地的实体，其次命中简介含目的地的实体；用户上传攻略
    的图谱节点与命中偏好的实体额外加权，并汇总来源文档、地铁线路与路线。
    """
    dest = normalize_city(destination or "")
    empty = {
        "destination": dest, "entity_count": 0, "relation_count": 0,
        "entities": [], "relations": [], "subway_lines": [], "routes": [],
        "sources": [], "text": "",
    }
    if not dest or not settings.GRAPH_RAG_ENABLED:
        return empty

    nodes, edges = admin_store.all_graph_data()
    if not nodes:
        return empty

    doc_meta = {item["id"]: item for item in admin_store.list_docs()}
    preferences = [
        str(item) for item in (params or {}).get("preferences") or []
        if str(item).strip()
    ]

    max_entities = max(settings.GRAPH_RAG_MAX_ENTITIES, 8)
    max_relations = max(settings.GRAPH_RAG_MAX_RELATIONS, 10)
    scored: list[tuple[int, dict[str, Any]]] = []
    for node in nodes:
        name = str(node.get("name") or "")
        haystack = f"{name} {node.get('brief') or ''}"
        score = 3 if dest in name else (2 if dest in haystack else 0)
        if not score:
            continue
        meta = doc_meta.get(node.get("doc_id")) or {}
        if meta.get("source") == "upload":
            score += 2
        if any(word and word in haystack for word in preferences):
            score += 1
        scored.append((score, node))
    if not scored:
        return empty

    scored.sort(key=lambda item: (-item[0], str(item[1].get("name") or "")))
    selected: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for _, node in scored:
        name = str(node.get("name") or "")
        if name in seen_names:
            continue
        seen_names.add(name)
        selected.append(node)
        if len(selected) >= max_entities:
            break
    by_id = {node["id"]: node for node in nodes}
    relations: list[dict[str, str]] = []
    seen_relations: set[tuple[str, str, str]] = set()
    for edge in edges:
        source, target = by_id.get(edge["source"]), by_id.get(edge["target"])
        if not source or not target:
            continue
        if source["name"] not in seen_names or target["name"] not in seen_names:
            continue
        key = (source["name"], edge["relation"], target["name"])
        if key in seen_relations:
            continue
        seen_relations.add(key)
        relations.append({
            "source": source["name"], "relation": edge["relation"], "target": target["name"],
        })
        if len(relations) >= max_relations:
            break

    subway_lines = [
        node["name"] for node in selected
        if node["type"] in ("地铁线路", "地铁站", "交通线路", "交通站点")
    ][:10]
    routes = [
        f"{node['name']}：{node.get('brief') or ''}" for node in selected
        if node["type"] in ("旅行路线", "交通线路")
    ][:4]
    sources: list[str] = []
    for node in selected:
        title = str((doc_meta.get(node.get("doc_id")) or {}).get("title") or "")
        if title and title not in sources:
            sources.append(title)
        if len(sources) >= 5:
            break
    entity_brief = "、".join(
        f"{node['name']}({node['type']})" for node in selected[:18]
    )
    relation_brief = "；".join(
        f"{item['source']} -{item['relation']}-> {item['target']}"
        for item in relations[:16]
    )
    parts = [f"目的地 {dest} 的攻略知识图谱共命中 {len(selected)} 个实体、{len(relations)} 条关系。"]
    if sources:
        parts.append(f"知识来源（攻略库）：{'、'.join(sources)}。")
    if entity_brief:
        parts.append(f"实体：{entity_brief}。")
    if relation_brief:
        parts.append(f"关系：{relation_brief}。")
    if subway_lines:
        parts.append(f"可用轨道交通与站点：{'、'.join(subway_lines)}。")
    if routes:
        parts.append("参考路线：" + " / ".join(routes))
    if preferences:
        parts.append(f"用户偏好：{'、'.join(preferences)}。")

    return {
        "destination": dest,
        "entity_count": len(selected),
        "relation_count": len(relations),
        "entities": [
            {"name": node["name"], "type": node["type"]} for node in selected[:12]
        ],
        "relations": relations[:12],
        "subway_lines": subway_lines,
        "routes": routes,
        "sources": sources,
        "text": " ".join(parts),
    }


async def test_connection() -> bool:
    """仅用于轻量连通性探测（不影响业务链路）。"""
    if not settings.NEO4J_URI.strip():
        return False
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            response = await client.get(settings.NEO4J_URI.strip().replace("bolt://", "http://"))
            return response.status_code < 500
    except Exception:
        return False
