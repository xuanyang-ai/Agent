"""本轮优化回归：联网景点检索降级、阿勒泰知识库、专属图、Agent 交通工具。

测试环境统一关闭外部请求（ATTRACTION_ONLINE_IMAGES=false），不依赖网络。
"""
from __future__ import annotations

import asyncio
import os
import unittest

os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("SESSION_BACKEND", "memory")
os.environ.setdefault("TRANSPORT_PROVIDER", "local")
os.environ["ATTRACTION_ONLINE_IMAGES"] = "false"
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["API_AUTH_TOKEN"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.attraction_service import attraction_service  # noqa: E402
from app.services.geo_provider import geo_provider  # noqa: E402
from app.services.transport_tool import transport_tool  # noqa: E402


class OnlineFallbackTests(unittest.TestCase):
    def test_offline_mode_disables_external_requests(self) -> None:
        self.assertFalse(geo_provider.online_enabled())

    def test_unknown_city_falls_back_to_generic_advice(self) -> None:
        client = TestClient(app)
        response = client.get("/api/v1/attractions", params={"city": "星海城"})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertFalse(data["matched"])
        self.assertEqual(data["total"], 8)
        self.assertIn("通用建议", data["source"])

    def test_build_online_items_maps_real_pois(self) -> None:
        pois = [
            {"name": "示例湖景区", "intro": "自然风光与湖泊", "location": "121.1,31.2"},
            {"name": "示例历史街区", "intro": "古镇与老街", "location": "121.2,31.3"},
        ]
        items, source = attraction_service.build_online_items("示例市", pois, "高德地图实时检索")
        self.assertEqual(len(items), 2)
        self.assertEqual(source, "高德地图实时检索")
        self.assertEqual(items[0].type, "自然生态")
        self.assertIn("→", items[0].route)
        self.assertTrue(items[0].route_legs)


class CatalogTests(unittest.TestCase):
    def test_aleitai_has_real_attractions(self) -> None:
        client = TestClient(app)
        response = client.get("/api/v1/attractions", params={"city": "阿勒泰"})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertTrue(data["matched"])
        self.assertGreaterEqual(data["total"], 8)
        names = {item["name"] for item in data["items"]}
        self.assertIn("喀纳斯景区", names)
        self.assertIn("禾木村", names)
        self.assertIn("可可托海景区", names)

    def test_each_attraction_has_distinct_image(self) -> None:
        client = TestClient(app)
        data = client.get("/api/v1/attractions", params={"city": "阿勒泰"}).json()
        images = [item["image"] for item in data["items"][:4]]
        self.assertTrue(all(images))
        self.assertEqual(len(set(images)), len(images))


class TransportToolTests(unittest.TestCase):
    def test_tool_is_disabled_by_default(self) -> None:
        self.assertFalse(transport_tool.configured())
        result = asyncio.run(transport_tool.query("安庆", "上海", "2026-12-20"))
        self.assertFalse(result["enabled"])
        self.assertEqual(result["trains"], [])
        self.assertIn("TRANSPORT_API_BASE_URL", result["reason"])

    def test_contract_is_documented(self) -> None:
        contract = transport_tool.contract()
        self.assertEqual(contract["method"], "GET")
        self.assertIn("date=YYYY-MM-DD", contract["query"])


if __name__ == "__main__":
    unittest.main()
