"""Demo 1（真实 DeepSeek，无 mock）：连续多次相同提问 —— 工具缓存改动前后对比。

场景：同一会话连续提问「首次 → 相同 → 强制重新查询」。
对照 `AGENT_CACHE_MODE=full`（无缓存，每轮重新调用工具并完整生成）与
`AGENT_CACHE_MODE=incremental`（工具缓存 + 对话缓存，未修改的信息直接复用）。

看什么：每个工具的真实调用次数、每次请求的缓存命中/决策模式/耗时、模型回复结果。
运行：python tests/test_demo_1_tool_cache.py（或在 IDE 里直接运行本文件）
前提：系统环境变量 `deepseek` 里有真实密钥；真实模型较慢，约 4–6 分钟。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from demo_common import (  # noqa: E402
    REAL_MODEL, SAME, TOOLS, ask, budget, demo_env, first_poi, new_session, table,
)

QUESTIONS = (
    ("第 1 次：首次提问", SAME),
    ("第 2 次：相同提问", SAME),
    ("第 3 次：强制重新查询", "请重新查询并重新生成一份行程"),
)
MODES = ("full", "incremental")
_REPORT: dict[str, list[dict]] = {}


def report() -> dict[str, list[dict]]:
    """只跑一次，测试用例与表格共用同一份数据。"""
    if _REPORT:
        return _REPORT
    for mode in MODES:
        with demo_env(mode) as client:
            session_id = new_session(client)
            _REPORT[mode] = [ask(client, session_id, message) for _, message in QUESTIONS]
    return _REPORT


def calls(round_result: dict, tool: str) -> int:
    return round_result["per_tool"][tool]["calls"] + round_result["per_tool"][tool]["stale"]


@unittest.skipUnless(REAL_MODEL, "需要真实 DeepSeek 密钥（系统环境变量 deepseek）")
class DemoToolCacheTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        # PyCharm / `python -m unittest` 不会执行 __main__，在测试收尾时打印对比表
        print_report()

    def test_full_mode_never_reuses_cache(self) -> None:
        for index, item in enumerate(report()["full"], 1):
            self.assertEqual(item["metrics"].get("mode"), "full", f"第 {index} 轮")
            self.assertEqual(item["metrics"].get("cache_hits", 0), 0, f"第 {index} 轮")
            self.assertIsNone(item["error"], f"第 {index} 轮后端报错：{item['error']}")

    def test_incremental_reuses_unchanged_information(self) -> None:
        rows = report()["incremental"]
        second = rows[1]
        # 关键信息未变：直接命中对话缓存，0 次工具调用、0 次模型调用
        self.assertEqual(second["metrics"].get("tool_calls"), 0)
        self.assertEqual(second["metrics"].get("llm_rounds"), 0)
        self.assertTrue(
            second["metrics"].get("mode") == "conversation_hit"
            or second["metrics"].get("cache_hits", 0) > 0,
            "相同提问应命中对话/工具缓存",
        )
        # 用户强制重新查询时重新走完整流程，不会被缓存挡住
        self.assertIn(rows[2]["metrics"].get("mode"), ("cache", "full"))
        self.assertGreater(rows[2]["metrics"].get("tool_calls", 0), 0)

    def test_cached_mode_calls_fewer_tools(self) -> None:
        full = sum(item["metrics"].get("tool_calls", 0) for item in report()["full"])
        cached = sum(item["metrics"].get("tool_calls", 0) for item in report()["incremental"])
        self.assertGreater(full, 0, "真实模型本轮未调用任何工具，请检查 REACT_SYSTEM_PROMPT")
        self.assertLess(cached, full)

    def test_every_round_returns_a_reply(self) -> None:
        for mode in MODES:
            for item in report()[mode]:
                self.assertIsNotNone(item["plan"], f"{mode} 缺少结构化方案")
                for event in ("agent_metrics", "plan", "done"):
                    self.assertIn(event, item["events"], mode)


def print_report() -> None:
    data = report()
    print("\n# Demo 1：连续相同提问 —— 工具缓存改动前后对比（真实 DeepSeek）\n")
    print("场景：首次提问 → 相同提问 → 强制重新查询；`full` 为改前，`incremental` 为改后。\n")

    print("## 表 1-1：每个工具的真实调用次数（3 轮累计）\n")
    rows = []
    for tool in TOOLS:
        row = [tool]
        for mode in MODES:
            row.append(sum(calls(item, tool) for item in data[mode]))
        row.append(data["full"][0]["per_tool"][tool]["result"])
        rows.append(row)
    print(table(["工具", "改前 full", "改后 incremental", "工具结果示例"], rows))

    print("\n## 表 1-2：逐轮调用次数、命中、耗时与结果\n")
    rows = []
    for mode in MODES:
        for index, (label, _) in enumerate(QUESTIONS):
            item = data[mode][index]
            metrics = item["metrics"]
            rows.append([
                mode, label, metrics.get("tool_calls", 0),
                sum(item["per_tool"][t]["hits"] for t in TOOLS),
                metrics.get("mode", "-"), metrics.get("llm_rounds", 0),
                item["elapsed"], first_poi(item["plan"]), budget(item["plan"]),
            ])
    print(table(["模式", "请求", "工具真实调用", "缓存命中", "决策", "模型轮次", "本轮耗时(s)", "首日景点", "预算"], rows))

    print("\n## 表 1-3：改动前后汇总\n")
    rows = []
    for mode in MODES:
        items = data[mode]
        rows.append([
            mode,
            sum(item["metrics"].get("tool_calls", 0) for item in items),
            sum(item["metrics"].get("llm_rounds", 0) for item in items),
            sum(sum(item["per_tool"][t]["hits"] for t in TOOLS) for item in items),
            round(sum(item["elapsed"] for item in items), 2),
        ])
    print(table(["模式", "工具真实调用", "模型轮次", "缓存命中", "累计耗时(s)"], rows))
    full = sum(item["metrics"].get("tool_calls", 0) for item in data["full"])
    cached = sum(item["metrics"].get("tool_calls", 0) for item in data["incremental"])
    print(f"\n合计：工具真实调用 {full} -> {cached}"
          + (f"（减少 {full - cached} 次，{(full - cached) / full:.0%}）" if full else "")
          + "；相同提问命中缓存、强制重新查询时重新走完整流程。")
    print("耗时为真实模型的端到端墙钟时间（含推理、SSE 流式与反思），每次运行略有波动。")


if __name__ == "__main__":
    # tearDownClass 会打印对比表，这里不再重复打印
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.TestLoader().loadTestsFromTestCase(DemoToolCacheTests)
    )
    sys.exit(0 if result.wasSuccessful() else 1)
