"""交通管理接口回归测试：内存存储 + mock 模型，不联网、不落盘。

运行：
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import unittest

# 必须在导入 app 之前固定环境，避免读取本机 .env 的真实配置 / 写 SQLite
os.environ["LLM_PROVIDER"] = "mock"
os.environ["LLM_MODEL"] = ""
os.environ["LLM_API_KEY"] = ""
os.environ["SESSION_BACKEND"] = "memory"
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["API_AUTH_TOKEN"] = ""
os.environ["APP_ENV"] = "development"
os.environ["DEBUG"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

BASE = "/api/v1/transport"


def sample_payload(**overrides):
    payload = {
        "schedule_no": "TEST001",
        "mode": "大巴",
        "departure_city": "测试市",
        "arrival_city": "示例市",
        "departure_station": "测试客运站",
        "arrival_station": "示例客运站",
        "departure_time": "22:30",
        "arrival_time": "06:15",
        "price": 123.5,
        "weekdays": [1, 3, 5],
    }
    payload.update(overrides)
    return payload


class TransportApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_options_exposes_cities_modes_and_week(self) -> None:
        response = self.client.get(f"{BASE}/options")
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["modes"], ["飞机", "高铁", "动车", "大巴", "地铁"])
        self.assertIn("地铁", data["modes"])
        self.assertIn("北京", data["departure_cities"])
        self.assertIn("上海", data["arrival_cities"])
        self.assertEqual(len(data["dates"]), 7)
        self.assertEqual(data["dates"][0]["weekday"], data["dates"][0]["weekday"])
        self.assertTrue(data["dates"][0]["value"])

    def test_list_uses_ten_rows_per_page(self) -> None:
        response = self.client.get(f"{BASE}/schedules")
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["page"], 1)
        self.assertEqual(data["page_size"], 10)
        self.assertEqual(len(data["items"]), 10)
        self.assertGreaterEqual(data["total"], 60)
        self.assertGreaterEqual(data["total_pages"], 6)
        self.assertEqual(data["items"][0]["schedule_no"], "D5124")

        second = self.client.get(f"{BASE}/schedules", params={"page": 2}).json()
        self.assertEqual(second["page"], 2)
        self.assertEqual(len(second["items"]), 10)
        first_ids = {row["id"] for row in data["items"]}
        self.assertFalse(first_ids & {row["id"] for row in second["items"]})

    def test_filters_by_city_mode_and_schedule_no(self) -> None:
        data = self.client.get(
            f"{BASE}/schedules",
            params={
                "departure_city": "北京",
                "arrival_city": "上海",
                "mode": "高铁",
            },
        ).json()
        self.assertGreater(data["total"], 0)
        for row in data["items"]:
            self.assertEqual(row["departure_city"], "北京")
            self.assertEqual(row["arrival_city"], "上海")
            self.assertEqual(row["mode"], "高铁")

        exact = self.client.get(
            f"{BASE}/schedules", params={"schedule_no": "G8243"}
        ).json()
        self.assertEqual(exact["total"], 1)
        self.assertEqual(exact["items"][0]["schedule_no"], "G8243")

        bad_mode = self.client.get(f"{BASE}/schedules", params={"mode": "火箭"})
        self.assertEqual(bad_mode.status_code, 400)
        self.assertEqual(bad_mode.json()["code"], "bad_request")

        bad_date = self.client.get(f"{BASE}/schedules", params={"date": "2099-01-01"})
        self.assertEqual(bad_date.status_code, 400)

    def test_date_filter_matches_weekdays(self) -> None:
        dates = self.client.get(f"{BASE}/options").json()["dates"]
        target = dates[0]
        data = self.client.get(
            f"{BASE}/schedules", params={"date": target["value"], "page_size": 50}
        ).json()
        self.assertGreater(data["total"], 0)
        for row in data["items"]:
            self.assertIn(target["weekday"], row["weekdays"])

    def test_create_update_delete(self) -> None:
        created = self.client.post(f"{BASE}/schedules", json=sample_payload())
        self.assertEqual(created.status_code, 201, created.text)
        row = created.json()
        schedule_id = row["id"]
        self.assertTrue(row["cross_day"])
        self.assertEqual(row["duration_minutes"], 465)
        self.assertEqual(row["weekdays"], [1, 3, 5])

        found = self.client.get(
            f"{BASE}/schedules", params={"schedule_no": "TEST001"}
        ).json()
        self.assertEqual(found["total"], 1)
        self.assertEqual(found["items"][0]["id"], schedule_id)

        updated = self.client.put(
            f"{BASE}/schedules/{schedule_id}",
            json=sample_payload(price=199.0, mode="飞机"),
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["price"], 199.0)
        self.assertEqual(updated.json()["mode"], "飞机")

        deleted = self.client.delete(f"{BASE}/schedules/{schedule_id}")
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertTrue(deleted.json()["deleted"])
        self.assertEqual(
            self.client.delete(f"{BASE}/schedules/{schedule_id}").status_code, 404
        )
        self.assertEqual(
            self.client.get(
                f"{BASE}/schedules", params={"schedule_no": "TEST001"}
            ).json()["total"],
            0,
        )

    def test_invalid_payload_returns_unified_error(self) -> None:
        response = self.client.post(
            f"{BASE}/schedules", json=sample_payload(departure_time="25:99")
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["code"], "validation_error")


if __name__ == "__main__":
    unittest.main()
