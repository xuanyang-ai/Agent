"""Demo 2（真实 DeepSeek，无 mock）：第二轮修改信息 —— 全量重生成 vs 只针对修改信息生成。

场景：首轮给出完整旅行信息，第二轮通过信息卡（`profile` + `mode=refine`，即
「更新信息并优化方案」按钮）分别 A 只改预算、B 换目的地。
对照 `AGENT_CACHE_MODE=full`（重新调用所有工具、重新生成）与
`AGENT_CACHE_MODE=incremental`（未修改的信息从缓存获取，只针对修改信息生成）。

看什么：第二轮每个工具的调用次数、缓存命中、耗时、决策模式与模型回复结果。
运行：python tests/test_demo_2_incremental.py（或在 IDE 里直接运行本文件）
前提：系统环境变量 `deepseek` 里有真实密钥；真实模型较慢，约 6–9 分钟。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from demo_common import (  # noqa: E402
    REAL_MODEL, SAME, TOOLS, ask, budget, demo_env, first_poi, new_session, table,
)


def profile(**changes) -> dict:
    base = {
        "destination": "成都", "start_date": "2026-12-20", "days": 3,
        "travelers": 2, "budget": "3000 元", "preferences": ["美食", "人文"],
        "special_requirements": "", "extra_notes": "", "extra_info": {},
    }
    return {**base, **changes}


CASES = (
    ("A 城市不变，预算变", "我更新了行程信息，预算改成 6000 元，请重新优化方案", profile(budget="6000 元")),
    ("B 换旅游目的地", "我更新了行程信息，改成去上海，请重新优化方案", profile(destination="上海")),
)
MODES = ("full", "incremental")
_REPORT: dict[str, dict[str, dict]] = {}


def report() -> dict[str, dict[str, dict]]:
    """只跑一次；每个 case / mode 用独立会话与隔离的缓存。"""
    if _REPORT:
        return _REPORT
    for label, changed, form in CASES:
        _REPORT[label] = {}
        for mode in MODES:
            with demo_env(mode) as client:
                session_id = new_session(client)
                first = ask(client, session_id, SAME)
                second = ask(client, session_id, changed, profile=form, mode="refine")
                _REPORT[label][mode] = {"first": first, "second": second}
    return _REPORT


def calls(round_result: dict, tool: str) -> int:
    return round_result["per_tool"][tool]["calls"] + round_result["per_tool"][tool]["stale"]


def second(label: str, mode: str) -> dict:
    return report()[label][mode]["second"]


@unittest.skipUnless(REAL_MODEL, "需要真实 DeepSeek 密钥（系统环境变量 deepseek）")
class DemoIncrementalTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        # PyCharm / `python -m unittest` 不会执行 __main__，在测试收尾时打印对比表
        print_report()

    def test_full_mode_rebuilds_every_round(self) -> None:
        for label, _, _ in CASES:
            item = second(label, "full")
            self.assertEqual(item["metrics"].get("mode"), "full", label)
            self.assertEqual(item["metrics"].get("cache_hits", 0), 0, label)
            self.assertIsNone(item["error"], f"{label} 后端报错：{item['error']}")

    def test_unchanged_information_comes_from_cache(self) -> None:
        """只改预算：工具依赖字段未变，未修改的信息全部从缓存获取。"""
        item = second("A 城市不变，预算变", "incremental")
        self.assertEqual(item["metrics"].get("tool_calls"), 0)
        self.assertTrue(
            item["metrics"].get("mode") in ("incremental", "conversation_hit")
            or item["metrics"].get("cache_hits", 0) > 0,
            "未修改的工具结果应命中缓存",
        )
        self.assertEqual(budget(item["plan"]), "6000 元")

    def test_destination_change_refreshes_city_dependent_tools(self) -> None:
        item = second("B 换旅游目的地", "incremental")
        self.assertGreater(item["metrics"].get("tool_calls", 0), 0)
        self.assertEqual((item["plan"] or {}).get("destination"), "上海")

    def test_incremental_calls_no_more_tools_than_full(self) -> None:
        old = sum(second(label, "full")["metrics"].get("tool_calls", 0) for label, _, _ in CASES)
        new = sum(second(label, "incremental")["metrics"].get("tool_calls", 0) for label, _, _ in CASES)
        self.assertGreater(old, 0, "真实模型本轮未调用任何工具，请检查 REACT_SYSTEM_PROMPT")
        self.assertLessEqual(new, old)

    def test_every_round_returns_a_reply(self) -> None:
        for label, _, _ in CASES:
            for mode in MODES:
                item = second(label, mode)
                self.assertIsNotNone(item["plan"], f"{label}/{mode} 缺少结构化方案")
                for event in ("agent_metrics", "plan", "done"):
                    self.assertIn(event, item["events"], f"{label}/{mode}")


def print_report() -> None:
    print("\n# Demo 2：第二轮修改信息 —— 全量重生成 vs 只针对修改信息生成（真实 DeepSeek）\n")
    print("首轮均为「从上海出发去成都…预算 3000 元」；第二轮通过信息卡提交 A 改预算 / B 换城市。\n")

    print("## 表 2-1：第二轮每个工具的真实调用次数\n")
    rows = []
    for label, _, _ in CASES:
        for mode in MODES:
            item = second(label, mode)
            rows.append([label, mode] + [calls(item, tool) for tool in TOOLS]
                        + [item["metrics"].get("tool_calls", 0)])
    print(table(["场景", "模式"] + list(TOOLS) + ["合计"], rows))

    print("\n## 表 2-2：第二轮的复用情况、耗时与结果\n")
    rows = []
    for label, _, _ in CASES:
        for mode in MODES:
            item = second(label, mode)
            metrics = item["metrics"]
            rows.append([
                label, mode, metrics.get("tool_calls", 0),
                sum(item["per_tool"][tool]["hits"] for tool in TOOLS),
                metrics.get("mode", "-"), metrics.get("llm_rounds", 0),
                item["elapsed"], budget(item["plan"]), first_poi(item["plan"]),
            ])
    print(table(["场景", "模式", "真实调用", "命中复用", "决策", "模型轮次", "本轮耗时(s)", "预算", "首日景点"], rows))

    print("\n## 表 2-3：改动前后汇总（第二轮合计）\n")
    rows = []
    for mode in MODES:
        items = [second(label, mode) for label, _, _ in CASES]
        rows.append([
            mode,
            sum(item["metrics"].get("tool_calls", 0) for item in items),
            sum(item["metrics"].get("llm_rounds", 0) for item in items),
            sum(sum(item["per_tool"][t]["hits"] for t in TOOLS) for item in items),
            round(sum(item["elapsed"] for item in items), 2),
        ])
    print(table(["模式", "工具真实调用", "模型轮次", "缓存命中", "累计耗时(s)"], rows))

    old = sum(second(label, "full")["metrics"].get("tool_calls", 0) for label, _, _ in CASES)
    new = sum(second(label, "incremental")["metrics"].get("tool_calls", 0) for label, _, _ in CASES)
    print(f"\n两个场景合计：第二轮工具真实调用 {old} -> {new}"
          + (f"（减少 {old - new} 次，{(old - new) / old:.0%}）" if old else "")
          + "。只改预算时未修改的信息全部走缓存；换城市时依赖 destination 的工具必须重查。")
    print("耗时为真实模型的端到端墙钟时间（含推理、SSE 流式与反思），每次运行略有波动。")


if __name__ == "__main__":
    # tearDownClass 会打印对比表，这里不再重复打印
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.TestLoader().loadTestsFromTestCase(DemoIncrementalTests)
    )
    sys.exit(0 if result.wasSuccessful() else 1)
