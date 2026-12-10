"""中国行政区划服务：为交通与景点下拉框提供完整省份 / 城市选项。

数据来自 app/data/regions.json（34 个省级行政区及其地级市），
调用方无需关心文件位置，也不需要在前端内置一份静态列表。
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import BASE_DIR
from app.utils.logger import get_logger

logger = get_logger(__name__)

REGIONS_PATH = BASE_DIR / "app" / "data" / "regions.json"


@lru_cache(maxsize=1)
def load_regions() -> list[dict[str, Any]]:
    """返回 [{'province': 省, 'cities': [城市...]}, ...]。"""
    try:
        data = json.loads(REGIONS_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [
                {
                    "province": str(row.get("province") or ""),
                    "cities": [str(city) for city in row.get("cities") or []],
                }
                for row in data
                if isinstance(row, dict) and row.get("province")
            ]
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("行政区划数据读取失败 | path=%s | error=%s", REGIONS_PATH, exc)
    return []


def all_provinces() -> list[str]:
    return [row["province"] for row in load_regions()]


def all_cities() -> list[str]:
    """所有省份名称 + 所有城市名称，去重后按行政区划顺序返回。"""
    result: list[str] = []
    seen: set[str] = set()
    for row in load_regions():
        for name in [row["province"], *row["cities"]]:
            if name and name not in seen:
                seen.add(name)
                result.append(name)
    return result


MUNICIPALITIES = {"北京", "天津", "上海", "重庆"}
SPECIAL_REGIONS = {"香港", "澳门"}

# 各省级行政区省会 / 首府 / 核心城市：下拉分组时排在省内第一位，方便筛选。
PROVINCE_CAPITALS: dict[str, str] = {
    "北京": "北京", "天津": "天津", "河北": "石家庄", "山西": "太原",
    "内蒙古": "呼和浩特", "辽宁": "沈阳", "吉林": "长春", "黑龙江": "哈尔滨",
    "上海": "上海", "江苏": "南京", "浙江": "杭州", "安徽": "合肥",
    "福建": "福州", "江西": "南昌", "山东": "济南", "河南": "郑州",
    "湖北": "武汉", "湖南": "长沙", "广东": "广州", "广西": "南宁",
    "海南": "海口", "重庆": "重庆", "四川": "成都", "贵州": "贵阳",
    "云南": "昆明", "西藏": "拉萨", "陕西": "西安", "甘肃": "兰州",
    "青海": "西宁", "宁夏": "银川", "新疆": "乌鲁木齐", "台湾": "台北",
    "香港": "香港", "澳门": "澳门",
}

# GB2312 一级汉字按拼音排序的区段边界；无需引入 pypinyin 等第三方依赖。
_PINYIN_BOUNDARIES: tuple[tuple[int, str], ...] = (
    (0xB0A1, "A"), (0xB0C5, "B"), (0xB2C1, "C"), (0xB4EE, "D"),
    (0xB6EA, "E"), (0xB7A2, "F"), (0xB8C1, "G"), (0xB9FE, "H"),
    (0xBBF7, "J"), (0xBFA6, "K"), (0xC0AC, "L"), (0xC2E8, "M"),
    (0xC4C3, "N"), (0xC5B6, "O"), (0xC5BE, "P"), (0xC6DA, "Q"),
    (0xC8BB, "R"), (0xC8F6, "S"), (0xCBFA, "T"), (0xCDDA, "W"),
    (0xCEF4, "X"), (0xD1B9, "Y"), (0xD4D1, "Z"),
)


def pinyin_initial(text: str) -> str:
    """返回名称首字的拼音首字母（A-Z；无法识别时返回 '#'）。"""
    char = (text or "").strip()[:1]
    if not char:
        return "#"
    if char.isascii():
        return char.upper() if char.isalpha() else "#"
    try:
        code = int.from_bytes(char.encode("gb2312"), "big")
    except (UnicodeEncodeError, ValueError):
        return "#"
    initial = "#"
    for boundary, letter in _PINYIN_BOUNDARIES:
        if code < boundary:
            break
        initial = letter
    return initial


def city_options() -> list[dict[str, str]]:
    """去重、扁平的城市下拉选项：直辖市 / 特别行政区 / 地级市。

    附带 initial（拼音首字母）并按 A-Z 排序，供前端字母索引栏快速检索；
    「#」组（无法识别的字符）统一排在最后。
    """
    result: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in load_regions():
        province = row["province"]
        for city in row["cities"]:
            if not city or city in seen:
                continue
            seen.add(city)
            if province in SPECIAL_REGIONS:
                kind = "特别行政区"
            elif province in MUNICIPALITIES:
                kind = "直辖市"
            else:
                kind = "地级市"
            label = city if city == province else f"{city}（{province}）"
            result.append({
                "value": city, "label": label,
                "province": province, "type": kind,
                "initial": pinyin_initial(city),
            })
    result.sort(key=lambda item: (
        item["initial"] == "#", item["initial"], item["label"]
    ))
    return result


def _province_kind(province: str) -> str:
    if province in SPECIAL_REGIONS:
        return "特别行政区"
    if province in MUNICIPALITIES:
        return "直辖市"
    return "省"


def province_city_options() -> list[dict[str, Any]]:
    """按省 / 直辖市 / 港澳台的首字母分组的城市下拉结构。

    字母索引只对应省级行政区首字母（安徽=A、上海=S…）；组内先列省份，
    省份下挂该省全部城市，且省会 / 首府排在第一位，便于按字母快速定位筛选。
    """
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in load_regions():
        province = str(row.get("province") or "").strip()
        cities = [str(city) for city in row.get("cities") or [] if city]
        if not province or not cities:
            continue
        capital = PROVINCE_CAPITALS.get(province, "")
        ordered = ([capital] + [c for c in cities if c != capital]) if capital in cities else cities
        grouped.setdefault(pinyin_initial(province), []).append({
            "province": province,
            "type": _province_kind(province),
            "initial": pinyin_initial(province),
            "cities": [
                {"value": city, "label": city, "is_capital": city == capital}
                for city in ordered
            ],
        })

    result: list[dict[str, Any]] = []
    for letter in sorted(grouped):
        provinces = grouped[letter]
        result.append({
            "initial": letter,
            "provinces": provinces,
            "city_count": sum(len(item["cities"]) for item in provinces),
        })
    return result


def normalize_city(value: str) -> str:
    """把「上海市 / 云南省」等写法归一化为区划表中的名称。"""
    text = (value or "").strip()
    for suffix in ("特别行政区", "维吾尔自治区", "壮族自治区", "回族自治区", "自治区", "省", "市"):
        if text.endswith(suffix) and len(text) > len(suffix):
            return text[: -len(suffix)]
    return text
