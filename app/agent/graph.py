"""LangGraph 图组装、编译与运行入口。"""
from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent.nodes import (
    collect_info,
    format_output,
    generate_itinerary,
    validate_and_complete,
)
from app.agent.state import NullEmitter, StreamEmitter, TravelAgentState
from app.services.amap_service import AmapService, amap_service
from app.services.llm_service import LLMService, llm_service


def _route_after_validation(state: TravelAgentState) -> str:
    """信息不全时直接结束本轮（等待用户下一轮补充），否则继续生成。"""
    return "generate_itinerary" if state.get("status") == "validated" else END


def build_travel_graph():
    """组装 4 节点图：收集 → 校验补全 → 行程生成 → 方案整理。"""
    builder = StateGraph(TravelAgentState)
    builder.add_node("collect_info", collect_info)
    builder.add_node("validate_and_complete", validate_and_complete)
    builder.add_node("generate_itinerary", generate_itinerary)
    builder.add_node("format_output", format_output)

    builder.add_edge(START, "collect_info")
    builder.add_edge("collect_info", "validate_and_complete")
    builder.add_conditional_edges(
        "validate_and_complete",
        _route_after_validation,
        {"generate_itinerary": "generate_itinerary", END: END},
    )
    builder.add_edge("generate_itinerary", "format_output")
    builder.add_edge("format_output", END)
    return builder.compile()


# 进程内只编译一次，避免每次请求重复构建图
travel_graph = build_travel_graph()


async def run_travel_agent(
    initial_state: TravelAgentState,
    emitter: StreamEmitter | NullEmitter | None = None,
    *,
    llm: LLMService | None = None,
    amap: AmapService | None = None,
) -> TravelAgentState:
    """运行 Agent：节点级进度 + 节点内 token 增量都通过 emitter 输出。

    服务实例通过 RunnableConfig 注入，便于单测替换为 fake，也便于后续切换模型/存储。
    """
    event_emitter = emitter or NullEmitter()
    config: dict[str, Any] = {
        "configurable": {
            "emitter": event_emitter,
            "llm": llm or llm_service,
            "amap": amap or amap_service,
        }
    }

    final_state: dict[str, Any] = dict(initial_state)
    async for update in travel_graph.astream(
        initial_state, config=config, stream_mode="updates"
    ):
        for node_name, node_output in update.items():
            if emitter is not None:
                await emitter.emit(
                    "status",
                    {
                        "node": node_name,
                        "status": (
                            node_output.get("status")
                            if isinstance(node_output, dict)
                            else None
                        ),
                    },
                )
            if isinstance(node_output, dict):
                final_state.update(node_output)
    return final_state  # type: ignore[return-value]
