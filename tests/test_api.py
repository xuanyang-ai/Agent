"""后端接口回归测试：不联网、不消耗模型额度。

运行：
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import unittest

# 必须在导入 app 之前固定测试环境，避免读取本机 .env 的真实模型配置
os.environ["LLM_PROVIDER"] = "mock"
os.environ["LLM_MODEL"] = ""
os.environ["LLM_API_KEY"] = ""
os.environ["SESSION_BACKEND"] = "memory"
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["API_AUTH_TOKEN"] = ""
os.environ["DESTINATION_USE_LLM"] = "false"
os.environ["APP_ENV"] = "development"
os.environ["DEBUG"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

FULL_MESSAGE = (
    "去成都，2026-12-20 出发，3 天，2 人，预算 3000 元，偏好美食和人文，无特殊需求"
)


class TravelApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def _create_session(self) -> str:
        response = self.client.post("/api/v1/travel/sessions", json={})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["session_id"]

    def test_health_and_root(self) -> None:
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/health").status_code, 200)
        root = self.client.get("/").json()
        self.assertIn("api_v1_meta", root)

    def test_meta_reports_current_model(self) -> None:
        data = self.client.get("/api/v1/travel/meta").json()
        self.assertIn("mock", data["model_label"])
        self.assertEqual(data["session_backend"], "memory")
        self.assertFalse(data["auth_required"])
        self.assertEqual(data["rate_limit_per_minute"], 0)

    def test_session_crud(self) -> None:
        session_id = self._create_session()
        listed = self.client.get("/api/v1/travel/sessions").json()
        self.assertGreaterEqual(listed["total"], 1)
        self.assertTrue(any(item["session_id"] == session_id for item in listed["sessions"]))

        renamed = self.client.patch(
            f"/api/v1/travel/sessions/{session_id}", json={"title": "周末去成都"}
        )
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.json()["title"], "周末去成都")

        deleted = self.client.delete(f"/api/v1/travel/sessions/{session_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertTrue(deleted.json()["deleted"])

        missing = self.client.get(f"/api/v1/travel/sessions/{session_id}/context")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["code"], "not_found")

    def test_clear_messages_keeps_session(self) -> None:
        session_id = self._create_session()
        self.client.post(
            f"/api/v1/travel/sessions/{session_id}/messages",
            json={"message": FULL_MESSAGE},
        )
        self.assertEqual(
            self.client.get(f"/api/v1/travel/sessions/{session_id}/messages").json()[
                "total"
            ],
            2,
        )

        response = self.client.delete(
            f"/api/v1/travel/sessions/{session_id}/messages"
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["cleared"])

        self.assertEqual(
            self.client.get(f"/api/v1/travel/sessions/{session_id}/messages").json()[
                "total"
            ],
            0,
        )
        self.assertIsNone(
            self.client.get(f"/api/v1/travel/sessions/{session_id}/plan").json()["plan"]
        )
        context = self.client.get(
            f"/api/v1/travel/sessions/{session_id}/context"
        ).json()
        self.assertEqual(context["destination"], "")
        self.assertFalse(context["has_plan"])
        listed = self.client.get("/api/v1/travel/sessions").json()
        self.assertTrue(
            any(item["session_id"] == session_id for item in listed["sessions"])
        )
        self.assertEqual(
            self.client.delete("/api/v1/travel/sessions/not-exist/messages").status_code,
            404,
        )

    def test_workspace_for_known_city(self) -> None:
        response = self.client.get(
            "/api/v1/travel/workspace", params={"destination": "成都市"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertTrue(data["matched"])
        self.assertEqual(data["destination"], "成都")
        self.assertGreaterEqual(len(data["highlights"]), 4)
        self.assertGreaterEqual(len(data["hotels"]), 3)
        self.assertTrue(data["transport"]["arrival"])
        self.assertIn("内置目的地知识库", data["source"])

    def test_workspace_for_unknown_city(self) -> None:
        response = self.client.get(
            "/api/v1/travel/workspace", params={"destination": "星海城"}
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertFalse(data["matched"])
        self.assertGreater(len(data["highlights"]), 0)
        self.assertTrue(data["disclaimer"])

    def test_workspace_requires_destination(self) -> None:
        response = self.client.get("/api/v1/travel/workspace")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["code"], "validation_error")

    def test_chat_clarifies_when_info_missing(self) -> None:
        session_id = self._create_session()
        response = self.client.post(
            f"/api/v1/travel/sessions/{session_id}/messages",
            json={"message": "想去成都玩"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["status"], "clarifying")
        self.assertTrue(data["missing_fields"])
        self.assertIsNone(data["plan"])

    def test_chat_generates_plan_and_persists(self) -> None:
        session_id = self._create_session()
        response = self.client.post(
            f"/api/v1/travel/sessions/{session_id}/messages",
            json={"message": FULL_MESSAGE},
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["status"], "done")
        self.assertEqual(data["destination"], "成都")
        self.assertIsNotNone(data["plan"])
        self.assertEqual(len(data["plan"]["days_plan"]), 3)

        plan = self.client.get(f"/api/v1/travel/sessions/{session_id}/plan").json()
        self.assertIsNotNone(plan["plan"])
        history = self.client.get(
            f"/api/v1/travel/sessions/{session_id}/messages"
        ).json()
        self.assertEqual(history["total"], 2)
        context = self.client.get(
            f"/api/v1/travel/sessions/{session_id}/context"
        ).json()
        self.assertEqual(context["destination"], "成都")
        self.assertTrue(context["has_plan"])

        listed = self.client.get("/api/v1/travel/sessions").json()
        item = next(
            row for row in listed["sessions"] if row["session_id"] == session_id
        )
        self.assertNotEqual(item["title"], "新的旅行规划")
        self.assertTrue(item["has_plan"])

    def test_sse_stream_events(self) -> None:
        session_id = self._create_session()
        response = self.client.post(
            f"/api/v1/travel/sessions/{session_id}/messages/stream",
            json={"message": FULL_MESSAGE},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("text/event-stream", response.headers["content-type"])
        text = response.text
        for event in ("status", "destination", "token", "reply_delta", "plan", "done"):
            self.assertIn(f"event: {event}", text)
        self.assertGreater(text.count("event: reply_delta"), 3)
        self.assertLess(text.index("event: reply_delta"), text.index("event: plan"))
        self.assertIn('"reset": true', text)
        self.assertIn("成都", text)

    def test_validation_and_unified_error(self) -> None:
        session_id = self._create_session()
        invalid = self.client.post(
            f"/api/v1/travel/sessions/{session_id}/messages", json={"message": ""}
        )
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(invalid.json()["code"], "validation_error")
        missing = self.client.get("/api/v1/travel/sessions/not-exist/plan")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["code"], "not_found")

    def test_cors_preflight(self) -> None:
        response = self.client.options(
            "/api/v1/travel/sessions",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )
        self.assertIn(response.status_code, (200, 204))
        self.assertIn("access-control-allow-origin", response.headers)


if __name__ == "__main__":
    unittest.main()
