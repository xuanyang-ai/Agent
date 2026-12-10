"""本轮优化的接口回归：站间交通、默认 Prompt、常见城市对演示班次。

不联网、不消耗模型额度。
"""
from __future__ import annotations

import os
import unittest

os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("SESSION_BACKEND", "memory")
os.environ.setdefault("ATTRACTION_ONLINE_IMAGES", "false")
os.environ.setdefault("TRANSPORT_PROVIDER", "local")
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["API_AUTH_TOKEN"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


class RouteLegTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_route_legs_describe_each_transfer(self) -> None:
        response = self.client.get("/api/v1/attractions", params={"city": "上海"})
        self.assertEqual(response.status_code, 200, response.text)
        item = response.json()["items"][0]
        self.assertIn("→", item["route"])
        steps = [step.strip() for step in item["route"].split("→") if step.strip()]
        legs = item["route_legs"]
        self.assertEqual(len(legs), len(steps) - 1)
        for leg in legs:
            self.assertIn(leg["mode"], ("地铁", "步行", "骑行", "打车"))
            self.assertTrue(leg["text"])
            self.assertGreater(leg["duration_min"], 0)
            self.assertGreater(leg["distance_km"], 0)

        metro = [leg for leg in legs if leg["mode"] == "地铁"]
        self.assertTrue(metro, "长距离段应给出地铁方案")
        for leg in metro:
            self.assertTrue(leg["line"])
            self.assertTrue(leg["from_station"])
            self.assertTrue(leg["to_station"])
            self.assertGreater(leg["stops"], 0)
            self.assertIn("站", leg["text"])
            self.assertIn("分钟", leg["text"])

    def test_ground_legs_pick_mode_by_distance(self) -> None:
        response = self.client.get("/api/v1/attractions", params={"city": "上海"})
        legs = response.json()["items"][0]["route_legs"]
        ground = [leg for leg in legs if leg["mode"] != "地铁"]
        self.assertTrue(ground)
        for leg in ground:
            if leg["distance_km"] < 1.2:
                self.assertEqual(leg["mode"], "步行")
            elif leg["distance_km"] < 3.5:
                self.assertEqual(leg["mode"], "骑行")
            else:
                self.assertEqual(leg["mode"], "打车")


class DefaultPromptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_active_prompt_is_detailed_project_spec(self) -> None:
        response = self.client.get(
            "/api/v1/admin/prompt-templates/active", params={"scene": "itinerary"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        content = response.json()["content"]
        self.assertGreater(len(content), 500)
        for keyword in (
            "GRAPH_CONTEXT_JSON", "PARAMS_JSON", "MAP_CONTEXT_JSON",
            "transport_summary", "JSON", "简体中文", "预算",
        ):
            self.assertIn(keyword, content)

    def test_default_template_visible_in_admin_list(self) -> None:
        response = self.client.get("/api/v1/admin/prompt-templates")
        self.assertEqual(response.status_code, 200, response.text)
        defaults = [item for item in response.json() if item["is_default"]]
        self.assertTrue(defaults)
        self.assertIn("智游 Agent", defaults[0]["name"])


class TransportDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_common_city_pair_has_demo_schedules(self) -> None:
        response = self.client.get(
            "/api/v1/transport/schedules",
            params={"departure_city": "安庆", "arrival_city": "上海"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertGreater(data["total"], 0)
        for item in data["items"]:
            self.assertEqual(item["departure_city"], "安庆")
            self.assertEqual(item["arrival_city"], "上海")
            self.assertTrue(item["schedule_no"].startswith(("G9", "D9")))

    def test_source_labels_demo_data(self) -> None:
        response = self.client.get("/api/v1/transport/options")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("安庆", response.json()["departure_cities"])

    def test_sync_reports_non_realtime_source(self) -> None:
        response = self.client.post("/api/v1/transport/sync")
        self.assertEqual(response.status_code, 200, response.text)
        source = response.json()["source"]
        self.assertIn("演示排班", source)
        self.assertIn("非", source)


if __name__ == "__main__":
    unittest.main()
