"""景点介绍接口回归测试：全国省份覆盖、详情字段、城市归一化与通用兜底。

运行：
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import unittest

os.environ["LLM_PROVIDER"] = "mock"
os.environ["LLM_MODEL"] = ""
os.environ["LLM_API_KEY"] = ""
os.environ["SESSION_BACKEND"] = "memory"
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["API_AUTH_TOKEN"] = ""
os.environ["ATTRACTION_ONLINE_IMAGES"] = "false"
os.environ["APP_ENV"] = "development"
os.environ["DEBUG"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.attraction_service import PROVINCES  # noqa: E402

BASE = "/api/v1/attractions"
TYPES = [
    "自然生态", "现代地标", "商业休闲", "历史古迹",
    "主题游乐", "宗教文化", "文旅综合体", "文博展馆",
]


class AttractionApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_options_covers_all_provinces(self) -> None:
        response = self.client.get(f"{BASE}/options")
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["types"], TYPES)
        self.assertEqual(len(data["provinces"]), 34)
        self.assertGreaterEqual(data["total"], 280)
        self.assertGreaterEqual(len(data["cities"]), 40)

    def test_every_province_has_attractions(self) -> None:
        self.assertEqual(len(PROVINCES), 34)
        for province in PROVINCES:
            with self.subTest(province=province):
                response = self.client.get(BASE, params={"city": province})
                self.assertEqual(response.status_code, 200, response.text)
                data = response.json()
                self.assertTrue(data["matched"], province)
                self.assertGreater(data["total"], 0, province)

    def test_province_suffix_normalization(self) -> None:
        for name, expected in (
            ("浙江省", "浙江"),
            ("内蒙古自治区", "内蒙古"),
            ("新疆维吾尔自治区", "新疆"),
            ("上海市", "上海"),
        ):
            with self.subTest(name=name):
                data = self.client.get(BASE, params={"city": name}).json()
                self.assertEqual(data["city"], expected)
                self.assertTrue(data["matched"])

    def test_city_list_is_complete_sorted_and_detailed(self) -> None:
        response = self.client.get(BASE, params={"city": "上海"})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertTrue(data["matched"])
        self.assertGreaterEqual(data["total"], 20)
        ratings = [item["rating"] for item in data["items"]]
        self.assertEqual(ratings, sorted(ratings, reverse=True))
        for item in data["items"]:
            self.assertIn(item["type"], TYPES)
            self.assertTrue(item["id"])
            self.assertTrue(item["intro"])
            self.assertIn("→", item["route"])
            self.assertTrue(item["detail"])
            self.assertGreaterEqual(len(item["detail"]), len(item["intro"]))
            self.assertTrue(item["highlights"])
            self.assertTrue(item["tips"])

    def test_type_filter(self) -> None:
        response = self.client.get(BASE, params={"city": "北京", "type": "文博展馆"})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertGreater(data["total"], 0)
        self.assertTrue(all(item["type"] == "文博展馆" for item in data["items"]))

    def test_unknown_region_falls_back_to_generic_items(self) -> None:
        response = self.client.get(BASE, params={"city": "星海城"})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertFalse(data["matched"])
        self.assertEqual(data["total"], 8)
        self.assertIn("通用建议", data["source"])
        self.assertTrue(data["items"][0]["detail"])

    def test_invalid_type_and_missing_city(self) -> None:
        bad_type = self.client.get(BASE, params={"city": "上海", "type": "太空基地"})
        self.assertEqual(bad_type.status_code, 400)
        self.assertEqual(bad_type.json()["code"], "bad_request")
        missing = self.client.get(BASE)
        self.assertEqual(missing.status_code, 422)
        self.assertEqual(missing.json()["code"], "validation_error")


if __name__ == "__main__":
    unittest.main()
