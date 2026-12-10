"""新增管理模块的接口联调测试：用户、模型平台、攻略图谱、省市与一周交通。

运行不依赖外网：LLM_PROVIDER=mock、景点在线图片关闭、交通走本地排班。
"""
from __future__ import annotations

import os
import unittest
import uuid

os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("SESSION_BACKEND", "memory")
os.environ.setdefault("ATTRACTION_ONLINE_IMAGES", "false")
os.environ.setdefault("TRANSPORT_PROVIDER", "local")
# 全量 discover 时新旧测试共用一个应用实例，关闭限流避免累计触发 429（仅测试进程）
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


class AdminModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_regions_cover_all_provinces(self) -> None:
        response = self.client.get("/api/v1/admin/regions")
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(len(data["provinces"]), 34)
        self.assertIn("上海", data["cities"])
        self.assertGreater(data["total"], 300)

    def test_user_crud(self) -> None:
        response = self.client.get("/api/v1/admin/users", params={"page_size": 10})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertGreaterEqual(response.json()["total"], 2)

        name = f"qa_{uuid.uuid4().hex[:8]}"
        created = self.client.post("/api/v1/admin/users", json={
            "username": name, "real_name": "联调测试", "phone": "13800000000",
            "email": f"{name}@example.com", "role": "普通用户", "status": "正常",
            "password": "test1234",
        })
        self.assertEqual(created.status_code, 201, created.text)
        user_id = created.json()["id"]

        patched = self.client.patch(f"/api/v1/admin/users/{user_id}", json={
            "username": name, "real_name": "联调测试2", "role": "管理员",
        })
        self.assertEqual(patched.status_code, 200, patched.text)
        self.assertEqual(patched.json()["real_name"], "联调测试2")

        toggled = self.client.post(f"/api/v1/admin/users/{user_id}/toggle")
        self.assertEqual(toggled.json()["status"], "禁用")
        self.assertEqual(self.client.post(f"/api/v1/admin/users/{user_id}/reset-password").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/v1/admin/users/{user_id}").status_code, 200)

    def test_model_platforms(self) -> None:
        response = self.client.get("/api/v1/admin/model-platforms")
        self.assertEqual(response.status_code, 200, response.text)
        codes = {item["code"] for item in response.json()["items"]}
        self.assertGreaterEqual(response.json()["total"], 5)
        self.assertTrue({"kimi", "doubao"}.issubset(codes))
        patched = self.client.patch("/api/v1/admin/model-platforms/deepseek", json={
            "remark": "联调测试备注", "enabled": True,
        })
        self.assertEqual(patched.status_code, 200, patched.text)
        self.assertEqual(patched.json()["remark"], "联调测试备注")
        self.assertEqual(self.client.post("/api/v1/admin/model-platforms/refresh").status_code, 200)
        tested = self.client.post("/api/v1/admin/model-platforms/deepseek/test")
        self.assertEqual(tested.status_code, 200, tested.text)
        self.assertIn("success", tested.json())

    def test_guide_graph(self) -> None:
        docs = self.client.get("/api/v1/admin/guide/docs")
        self.assertEqual(docs.status_code, 200, docs.text)
        self.assertGreaterEqual(docs.json()["total"], 14)
        self.assertEqual(self.client.get("/api/v1/admin/guide/stats").status_code, 200)
        self.assertGreaterEqual(len(self.client.get("/api/v1/admin/guide/categories").json()), 3)

        # 全部文档逐一构图：节点 / 边主键需按文档隔离，不能互相冲突
        first_graph = None
        for item in docs.json()["items"]:
            built = self.client.post(f"/api/v1/admin/guide/docs/{item['id']}/graph/build")
            self.assertEqual(built.status_code, 200, built.text)
            if first_graph is None and built.json()["nodes"]:
                first_graph = (item["id"], built.json()["nodes"][0]["id"])
        self.assertIsNotNone(first_graph)
        doc_id, node_id = first_graph

        graph = self.client.get(f"/api/v1/admin/guide/docs/{doc_id}/graph")
        self.assertEqual(graph.status_code, 200, graph.text)
        self.assertGreater(len(graph.json()["nodes"]), 0)
        # build 返回的节点 id 必须可直接用于节点详情查询
        detail = self.client.get(f"/api/v1/admin/guide/docs/{doc_id}/graph/nodes/{node_id}")
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertIn("name", detail.json())
        self.assertEqual(
            self.client.post(f"/api/v1/admin/guide/docs/{doc_id}/extract").status_code, 200
        )

    def test_transport_week_and_attraction_images(self) -> None:
        sync = self.client.post("/api/v1/transport/sync")
        self.assertEqual(sync.status_code, 200, sync.text)
        self.assertEqual(len(sync.json()["dates"]), 7)
        self.assertGreater(sync.json()["count"], 0)

        options = self.client.get("/api/v1/transport/options")
        self.assertEqual(options.status_code, 200, options.text)
        self.assertGreater(len(options.json()["cities"]), 300)
        self.assertIn("地铁", options.json()["modes"])
        subway = self.client.get("/api/v1/transport/schedules", params={"mode": "地铁"})
        self.assertEqual(subway.status_code, 200, subway.text)
        self.assertGreater(subway.json()["total"], 0)

        target = options.json()["dates"][0]["value"]
        live = self.client.get("/api/v1/transport/schedules", params={"date": target})
        self.assertEqual(live.status_code, 200, live.text)
        self.assertTrue(live.json()["live"])
        if live.json()["items"]:
            self.assertEqual(live.json()["items"][0]["travel_date"], target)

        attractions = self.client.get("/api/v1/attractions", params={"city": "上海"})
        self.assertEqual(attractions.status_code, 200, attractions.text)
        items = attractions.json()["items"]
        self.assertGreater(len(items), 0)
        self.assertTrue(all(item["image"] for item in items[:3]))
        self.assertIn(items[0]["image_source"], ("real", "generated"))
        # 不同景点不得共用同一张图（在线图源返回通用图时会被去重并替换为专属代表图）
        images = [item["image"] for item in items[:4]]
        self.assertEqual(len(set(images)), len(images))

    def test_graph_rag_travel_context_and_stream(self) -> None:
        """上传 / 构图后的图谱要能被 Agent 规划前检索到，并出现在 SSE 事件里。"""
        docs = self.client.get("/api/v1/admin/guide/docs").json()["items"]
        shanghai = next((doc for doc in docs if "上海" in doc["title"]), docs[0])
        built = self.client.post(f"/api/v1/admin/guide/docs/{shanghai['id']}/graph/build")
        self.assertEqual(built.status_code, 200, built.text)

        context = self.client.get(
            "/api/v1/admin/graph/travel-context", params={"destination": "上海"}
        )
        self.assertEqual(context.status_code, 200, context.text)
        self.assertGreater(context.json()["entity_count"], 0)
        self.assertTrue(context.json()["text"])
        self.assertTrue(
            any("地铁" in name for name in context.json()["subway_lines"])
            or context.json()["relation_count"] > 0
        )

        session = self.client.post("/api/v1/travel/sessions", json={}).json()
        stream = self.client.post(
            f"/api/v1/travel/sessions/{session['session_id']}/messages/stream",
            json={
                "message": "请生成行程",
                "mode": "form",
                "profile": {
                    "destination": "上海", "start_date": "2026-12-20", "days": 2,
                    "travelers": 2, "budget": "3000 元", "preferences": ["美食"],
                    "special_requirements": "", "extra_notes": "", "extra_info": {},
                },
            },
        )
        self.assertEqual(stream.status_code, 200, stream.text)
        self.assertIn("graph_context", stream.text)
        self.assertIn("event: plan", stream.text)

    def test_city_options_are_deduplicated(self) -> None:
        """下拉城市选项 value 必须唯一，避免重复渲染与卡顿。"""
        regions = self.client.get("/api/v1/admin/regions").json()
        values = [item["value"] for item in regions["city_options"]]
        self.assertGreater(len(values), 300)
        self.assertEqual(len(values), len(set(values)))
        self.assertTrue(all("type" in item for item in regions["city_options"]))

        for path in ("/api/v1/transport/options", "/api/v1/attractions/options"):
            data = self.client.get(path)
            self.assertEqual(data.status_code, 200, data.text)
            options = [item["value"] for item in data.json()["city_options"]]
            self.assertEqual(len(options), len(set(options)), path)

    def test_structured_guide_segments_and_curated(self) -> None:
        docs = self.client.get("/api/v1/admin/guide/docs").json()["items"]
        doc_id = next(
            (doc["id"] for doc in docs if len(doc.get("content") or "") > 40),
            docs[0]["id"],
        )
        extracted = self.client.post(f"/api/v1/admin/guide/docs/{doc_id}/extract")
        self.assertEqual(extracted.status_code, 200, extracted.text)
        structured = extracted.json()["data"]["structured"]
        self.assertIn("daily_plans", structured)
        self.assertIn("summary", structured)
        self.assertGreater(structured["entity_count"], 0)

        direct = self.client.get(f"/api/v1/admin/guide/docs/{doc_id}/structured")
        self.assertEqual(direct.status_code, 200, direct.text)
        self.assertEqual(direct.json()["title"], structured["title"])

        chunks = self.client.post(f"/api/v1/admin/guide/docs/{doc_id}/segment")
        self.assertEqual(chunks.status_code, 200, chunks.text)
        self.assertGreater(len(chunks.json()), 0)
        self.assertIn("topic", chunks.json()[0])
        saved = self.client.get(f"/api/v1/admin/guide/docs/{doc_id}/segments")
        self.assertEqual(len(saved.json()), len(chunks.json()))

        imported = self.client.post("/api/v1/admin/guide/curated/import")
        self.assertEqual(imported.status_code, 200, imported.text)
        self.assertIn("count", imported.json()["data"])
        curated = self.client.get("/api/v1/admin/guide/docs").json()["items"]
        self.assertTrue(any("精选·" in doc["title"] for doc in curated))

    def test_prompt_templates(self) -> None:
        templates = self.client.get("/api/v1/admin/prompt-templates")
        self.assertEqual(templates.status_code, 200, templates.text)
        self.assertGreaterEqual(len(templates.json()), 1)
        original_default = next(
            (item["id"] for item in templates.json() if item["is_default"]), None
        )
        active = self.client.get("/api/v1/admin/prompt-templates/active")
        self.assertTrue(active.json()["content"])

        created = self.client.post("/api/v1/admin/prompt-templates", json={
            "name": "联调测试模板", "scene": "itinerary",
            "content": "每天只安排 2 个景点，并标注地铁换乘。",
            "enabled": True, "is_default": False,
        })
        self.assertEqual(created.status_code, 201, created.text)
        template_id = created.json()["id"]
        patched = self.client.patch(f"/api/v1/admin/prompt-templates/{template_id}", json={
            "name": "联调测试模板2", "scene": "itinerary",
            "content": "预算必须严格控制。", "enabled": True, "is_default": False,
        })
        self.assertEqual(patched.json()["name"], "联调测试模板2")
        activated = self.client.post(f"/api/v1/admin/prompt-templates/{template_id}/activate")
        self.assertTrue(activated.json()["is_default"])
        self.assertEqual(
            self.client.get("/api/v1/admin/prompt-templates/active").json()["content"],
            "预算必须严格控制。",
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/admin/prompt-templates/{template_id}").status_code, 200
        )
        if original_default is not None:
            self.client.post(f"/api/v1/admin/prompt-templates/{original_default}/activate")

    def test_itinerary_records(self) -> None:
        session = self.client.post("/api/v1/travel/sessions", json={}).json()
        session_id = session["session_id"]
        chat = self.client.post(
            f"/api/v1/travel/sessions/{session_id}/messages",
            json={
                "message": "请生成行程", "mode": "form",
                "profile": {
                    "destination": "上海", "start_date": "2026-12-20", "days": 2,
                    "travelers": 2, "budget": "3000 元", "preferences": ["美食"],
                    "special_requirements": "", "extra_notes": "", "extra_info": {},
                },
            },
        )
        self.assertEqual(chat.status_code, 200, chat.text)
        self.assertIsNotNone(chat.json()["plan"])

        rows = self.client.get("/api/v1/admin/itineraries")
        self.assertEqual(rows.status_code, 200, rows.text)
        record = next((row for row in rows.json() if row["session_id"] == session_id), None)
        self.assertIsNotNone(record)
        detail = self.client.get(f"/api/v1/admin/itineraries/{record['id']}")
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertIsNotNone(detail.json()["plan"])
        self.assertEqual(self.client.delete(f"/api/v1/admin/itineraries/{record['id']}").status_code, 200)
        self.assertEqual(
            self.client.get(f"/api/v1/admin/itineraries/{record['id']}").status_code, 404
        )

    def test_unknown_resources_return_404(self) -> None:
        self.assertEqual(self.client.get("/api/v1/admin/guide/docs/999999").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/admin/guide/docs/999999/graph").status_code, 404)


if __name__ == "__main__":
    unittest.main()
