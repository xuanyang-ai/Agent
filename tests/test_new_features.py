"""本轮新增能力的接口回归：城市首字母、登录注册、行程单批量删除、GraphRAG 来源。

不联网、不消耗模型额度；测试产生的用户 / 文档 / 行程单均会清理。
"""
from __future__ import annotations

import base64
import os
import unittest
import uuid

os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("SESSION_BACKEND", "memory")
os.environ.setdefault("ATTRACTION_ONLINE_IMAGES", "false")
os.environ.setdefault("TRANSPORT_PROVIDER", "local")
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["API_AUTH_TOKEN"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.admin_store import _hash_password, admin_store  # noqa: E402
from app.services.auth_service import _verify_password  # noqa: E402
from app.services.graph_service import travel_context  # noqa: E402


class CityInitialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_city_options_sorted_by_initial(self) -> None:
        response = self.client.get("/api/v1/transport/options")
        self.assertEqual(response.status_code, 200, response.text)
        items = response.json()["city_options"]
        self.assertGreater(len(items), 300)
        self.assertEqual(len({item["value"] for item in items}), len(items))
        for item in items:
            self.assertRegex(item["initial"], r"^[A-Z#]$")
        letters = [item["initial"] for item in items]
        self.assertEqual(letters, sorted(letters, key=lambda value: (value == "#", value)))

        for path in ("/api/v1/attractions/options", "/api/v1/admin/regions"):
            other = self.client.get(path)
            self.assertEqual(other.status_code, 200, other.text)
            self.assertEqual(other.json()["city_options"], items)

    def test_pinyin_initial_examples(self) -> None:
        from app.services.region_service import pinyin_initial

        self.assertEqual(pinyin_initial("北京"), "B")
        self.assertEqual(pinyin_initial("上海"), "S")
        self.assertEqual(pinyin_initial("广州"), "G")
        self.assertEqual(pinyin_initial("123"), "#")


class AuthApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_password_hash_compatibility(self) -> None:
        stored = _hash_password("admin123")
        self.assertTrue(_verify_password("admin123", stored))
        self.assertFalse(_verify_password("wrong", stored))

    def test_register_login_me_logout_and_user_list(self) -> None:
        name = "qa" + uuid.uuid4().hex[:8]
        invalid = self.client.post(
            "/api/v1/auth/register", json={"username": name + "-x", "password": "ab1234"}
        )
        self.assertIn(invalid.status_code, (400, 422))

        created = self.client.post("/api/v1/auth/register", json={
            "username": name, "password": "ab1234", "real_name": "联调注册用户",
        })
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        self.assertTrue(body["token"])
        self.assertEqual(body["user"]["username"], name)
        self.assertEqual(body["user"]["role"], "普通用户")
        user_id = body["user"]["id"]

        try:
            headers = {"X-Auth-Token": body["token"]}
            me = self.client.get("/api/v1/auth/me", headers=headers)
            self.assertEqual(me.status_code, 200, me.text)
            self.assertEqual(me.json()["username"], name)

            listed = self.client.get("/api/v1/admin/users", params={"username": name}).json()
            self.assertTrue(any(item["username"] == name for item in listed["items"]))

            duplicate = self.client.post(
                "/api/v1/auth/register", json={"username": name, "password": "ab1234"}
            )
            self.assertEqual(duplicate.status_code, 400)

            wrong = self.client.post(
                "/api/v1/auth/login", json={"username": name, "password": "wrong1"}
            )
            self.assertEqual(wrong.status_code, 400)

            ok = self.client.post(
                "/api/v1/auth/login", json={"username": name, "password": "ab1234"}
            )
            self.assertEqual(ok.status_code, 200, ok.text)
            self.assertTrue(ok.json()["token"])

            self.assertEqual(
                self.client.post("/api/v1/auth/logout", headers=headers).status_code, 200
            )
            self.assertEqual(
                self.client.get("/api/v1/auth/me", headers=headers).status_code, 404
            )
        finally:
            self.client.delete(f"/api/v1/admin/users/{user_id}")


class ItineraryBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_batch_delete(self) -> None:
        plan = {
            "title": "联调测试行程", "destination": "上海", "start_date": "2026-12-20",
            "days": 2, "travelers": 2, "budget": "3000元",
            "days_plan": [{"items": [{"name": "外滩"}]}],
        }
        ids = [
            admin_store.upsert_itinerary(f"batch_{uuid.uuid4().hex}", plan)
            for _ in range(2)
        ]
        try:
            listed = {item["id"] for item in self.client.get("/api/v1/admin/itineraries").json()}
            self.assertTrue(set(ids).issubset(listed))

            empty = self.client.post("/api/v1/admin/itineraries/batch-delete", json={"ids": []})
            self.assertEqual(empty.status_code, 400)

            result = self.client.post(
                "/api/v1/admin/itineraries/batch-delete", json={"ids": ids}
            )
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["data"]["deleted"], 2)

            remaining = {item["id"] for item in self.client.get("/api/v1/admin/itineraries").json()}
            self.assertFalse(set(ids) & remaining)
        finally:
            admin_store.delete_itineraries(ids)


class GraphRagSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_uploaded_guide_enters_graph_rag(self) -> None:
        title = "联调·" + uuid.uuid4().hex[:6] + "上海攻略"
        text = "第1天 上海外滩 乘坐地铁2号线到陆家嘴，游览东方明珠，晚餐品尝小笼包。"
        payload = {
            "title": title, "file_name": "guide.txt", "file_type": "TXT",
            "content_base64": base64.b64encode(text.encode("utf-8")).decode("ascii"),
            "category_id": 1,
        }
        created = self.client.post("/api/v1/admin/guide/docs", json=payload)
        self.assertEqual(created.status_code, 201, created.text)
        doc_id = created.json()["id"]
        try:
            self.assertEqual(created.json()["source"], "upload")
            built = self.client.post(f"/api/v1/admin/guide/docs/{doc_id}/graph/build")
            self.assertEqual(built.status_code, 200, built.text)

            context = self.client.get(
                "/api/v1/admin/graph/travel-context", params={"destination": "上海"}
            )
            self.assertEqual(context.status_code, 200, context.text)
            body = context.json()
            self.assertGreater(body["entity_count"], 0)
            self.assertIsInstance(body["sources"], list)

            direct = travel_context("上海")
            self.assertIn("sources", direct)
        finally:
            self.client.delete(f"/api/v1/admin/guide/docs/{doc_id}")


if __name__ == "__main__":
    unittest.main()
