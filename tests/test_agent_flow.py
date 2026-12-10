"""聊天框提问、对话内信息卡与反思择优的回归测试（mock 模型 / 内存存储）。

运行：
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import unittest

os.environ["LLM_PROVIDER"] = "mock"
os.environ["LLM_MODEL"] = ""
os.environ["LLM_API_KEY"] = ""
os.environ["SESSION_BACKEND"] = "memory"
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["API_AUTH_TOKEN"] = ""
os.environ["DESTINATION_USE_LLM"] = "false"
os.environ["ATTRACTION_ONLINE_IMAGES"] = "false"
os.environ["APP_ENV"] = "development"
os.environ["DEBUG"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

BASE = "/api/v1/travel"
PROFILE = {
    "destination": "上海",
    "start_date": "2026-12-15",
    "days": 5,
    "travelers": 1,
    "budget": "10000 元",
    "preferences": ["美食", "人文"],
    "special_requirements": "",
    "extra_notes": "",
    "extra_info": {},
}
FULL_MESSAGE = "去成都，2026-12-20 出发，3 天，2 人，预算 3000 元，偏好美食和人文"


def sse_payload(text: str, event: str) -> dict:
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line == f"event: {event}" and index + 1 < len(lines):
            return json.loads(lines[index + 1][6:])
    raise AssertionError(f"缺少 SSE 事件：{event}")


class AgentFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def _create_session(self) -> str:
        response = self.client.post(f"{BASE}/sessions", json={})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["session_id"]

    def test_chat_box_message_generates_initial_plan(self) -> None:
        """用户直接在聊天框提交完整信息，即可生成初版计划。"""
        session_id = self._create_session()
        response = self.client.post(
            f"{BASE}/sessions/{session_id}/messages",
            json={"message": FULL_MESSAGE},
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["status"], "done")
        self.assertEqual(data["destination"], "成都")
        self.assertIsNotNone(data["plan"])
        self.assertEqual(len(data["plan"]["days_plan"]), 3)

    def test_chat_box_incomplete_message_asks_for_missing_fields(self) -> None:
        session_id = self._create_session()
        response = self.client.post(
            f"{BASE}/sessions/{session_id}/messages",
            json={"message": "想去成都玩"},
        )
        data = response.json()
        self.assertEqual(data["status"], "clarifying")
        self.assertIn("budget", data["missing_fields"])
        self.assertIsNone(data["plan"])

    def test_first_plan_offers_editable_info_card_in_chat(self) -> None:
        session_id = self._create_session()
        response = self.client.post(
            f"{BASE}/sessions/{session_id}/messages/stream",
            json={"message": FULL_MESSAGE},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("event: extra_prompt", response.text)
        prompt = sse_payload(response.text, "extra_prompt")
        self.assertTrue(prompt["message"])
        self.assertEqual(len(prompt["fields"]), 6)
        self.assertTrue(all("key" in field and "label" in field for field in prompt["fields"]))
        self.assertEqual(prompt["profile"]["destination"], "成都")

    def test_refine_with_extra_info_compares_plans(self) -> None:
        session_id = self._create_session()
        first = self.client.post(
            f"{BASE}/sessions/{session_id}/messages",
            json={"message": FULL_MESSAGE},
        )
        self.assertEqual(first.json()["status"], "done", first.text)

        profile = {
            **PROFILE,
            "destination": "成都",
            "start_date": "2026-12-20",
            "days": 3,
            "travelers": 2,
            "budget": "6000 元",
            "preferences": ["美食", "人文"],
            "extra_info": {
                "age_group": "带 65 岁老人同行",
                "must_visit": "宽窄巷子",
            },
        }
        response = self.client.post(
            f"{BASE}/sessions/{session_id}/messages/stream",
            json={
                "message": "我更新了行程信息并补充了同行人与必去景点",
                "profile": profile,
                "mode": "refine",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        text = response.text
        for event in (
            "destination", "reply_delta", "reflection", "extra_prompt",
            "token", "plan", "done",
        ):
            self.assertIn(f"event: {event}", text)

        reflection = sse_payload(text, "reflection")
        self.assertIn(reflection["winner"], ("new", "previous"))
        self.assertTrue(reflection["changes"])
        self.assertTrue(
            any("补充信息" in change["field"] for change in reflection["changes"])
        )
        self.assertEqual(reflection["budget"], "6000 元")

        plan_event = sse_payload(text, "plan")
        self.assertIsNotNone(plan_event["plan"])
        context = self.client.get(
            f"{BASE}/sessions/{session_id}/context"
        ).json()
        self.assertIn("老人", str(context["travel_params"].get("special_requirements", "")))

        prompt = sse_payload(text, "extra_prompt")
        self.assertEqual(len(prompt["fields"]), 6)

    def test_natural_language_revision_still_reflects(self) -> None:
        session_id = self._create_session()
        self.client.post(
            f"{BASE}/sessions/{session_id}/messages",
            json={"message": FULL_MESSAGE},
        )
        response = self.client.post(
            f"{BASE}/sessions/{session_id}/messages/stream",
            json={"message": "把预算改成 8000 元"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("event: reflection", response.text)
        self.assertIn("event: plan", response.text)


if __name__ == "__main__":
    unittest.main()
