from __future__ import annotations

from langgraph.graph import END, StateGraph

from src.graph.edges import route_after_guard, route_after_retrieve, route_entry_intent
from src.graph.nodes.generate_node import fallback_answer_node, generate_answer_node
from src.graph.nodes.guard_node import evidence_guard_node
from src.graph.nodes.mcp_node import mcp_tool_node
from src.graph.nodes.parse_node import parse_query_node
from src.graph.nodes.price_node import price_lookup_node
from src.graph.nodes.retrieve_node import retrieve_docs_node
from src.graph.nodes.clarify_node import ask_clarify_node
from src.graph.state import AgentState


def build_workflow():
    workflow = StateGraph(AgentState)

    workflow.add_node("price_lookup", price_lookup_node)
    workflow.add_node("parse_query", parse_query_node)
    workflow.add_node("retrieve_docs", retrieve_docs_node)
    workflow.add_node("mcp_tools", mcp_tool_node)
    workflow.add_node("evidence_guard", evidence_guard_node)
    workflow.add_node("generate_answer", generate_answer_node)
    workflow.add_node("fallback_answer", fallback_answer_node)
    workflow.add_node("ask_clarify", ask_clarify_node)

    workflow.set_conditional_entry_point(
        route_entry_intent,
        {
            "price_lookup": "price_lookup",
            "ask_clarify": "ask_clarify",
            "parse_query": "parse_query",
        },
    )
    workflow.add_edge("price_lookup", END)
    workflow.add_edge("ask_clarify", END)

    workflow.add_conditional_edges(
        "retrieve_docs",
        route_after_retrieve,
        {
            "mcp_tools": "mcp_tools",
            "evidence_guard": "evidence_guard",
        },
    )
    workflow.add_edge("mcp_tools", "evidence_guard")

    workflow.add_conditional_edges(
        "evidence_guard",
        route_after_guard,
        {
            "generate": "generate_answer",
            "retry_retrieve": "retrieve_docs",
            "fallback": "fallback_answer",
        },
    )

    workflow.add_edge("generate_answer", END)
    workflow.add_edge("fallback_answer", END)
    workflow.add_edge("parse_query", "retrieve_docs")

    return workflow.compile()