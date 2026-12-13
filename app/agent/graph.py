"""LangGraph 图组装、编译与运行入口（固定四节点 + ReAct 生成循环）。"""
from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent.nodes import collect_info, format_output, validate_and_complete
from app.agent.react_node import react_generate_itinerary
from app.agent.state import NullEmitter, StreamEmitter, TravelAgentState
from app.agent.tools import ToolExecutor
from app.services.llm_service import LLMService, llm_service


def _route_after_validation(state: TravelAgentState) -> str:
    """信息不全时结束本轮等待用户补充，否则进入生成节点。"""
    return "react_generate_itinerary" if state.get("status") == "validated" else END


def build_travel_graph():
    builder = StateGraph(TravelAgentState)
    builder.add_node("collect_info", collect_info)
    builder.add_node("validate_and_complete", validate_and_complete)
    builder.add_node("react_generate_itinerary", react_generate_itinerary)
    builder.add_node("format_output", format_output)
    builder.add_edge(START, "collect_info")
    builder.add_edge("collect_info", "validate_and_complete")
    builder.add_conditional_edges(
        "validate_and_complete", _route_after_validation,
        {"react_generate_itinerary": "react_generate_itinerary", END: END},
    )
    builder.add_edge("react_generate_itinerary", "format_output")
    builder.add_edge("format_output", END)
    return builder.compile()


travel_graph = build_travel_graph()


async def run_travel_agent(
    initial_state: TravelAgentState,
    emitter: StreamEmitter | NullEmitter | None = None,
    *,
    llm: LLMService | None = None,
    tool_executor: ToolExecutor | None = None,
) -> TravelAgentState:
    """运行 Agent；服务实例与事件发射器经 RunnableConfig 注入，便于测试替换。"""
    event_emitter = emitter or NullEmitter()
    config: dict[str, Any] = {
        "configurable": {
            "emitter": event_emitter,
            "llm": llm or llm_service,
            "tool_executor": tool_executor,
        }
    }
    final_state: dict[str, Any] = dict(initial_state)
    async for update in travel_graph.astream(initial_state, config=config, stream_mode="updates"):
        for node_name, node_output in update.items():
            if emitter is not None:
                await emitter.emit("status", {
                    "node": node_name,
                    "status": node_output.get("status") if isinstance(node_output, dict) else None,
                })
            if isinstance(node_output, dict):
                final_state.update(node_output)
    return final_state  # type: ignore[return-value]
