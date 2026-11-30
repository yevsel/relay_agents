"""Build the LangGraph support agent."""

from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.graph.nodes import make_nodes
from app.graph.state import AgentState
from app.rag.retriever import make_retriever_tool


def build_graph(checkpointer, vector_store, llm):
    retriever_tool = make_retriever_tool(vector_store)
    tools = [retriever_tool]
    nodes = make_nodes(llm, tools)
    tool_node = ToolNode(tools)

    builder = StateGraph(AgentState)
    builder.add_node("cache_check", nodes["cache_check"])
    builder.add_node("classify", nodes["classify"])
    builder.add_node("agent", nodes["agent"])
    builder.add_node("tools", tool_node)
    builder.add_node("greet", nodes["greet"])
    builder.add_node("decline", nodes["decline"])
    builder.add_node("cache_store", nodes["cache_store"])

    builder.add_edge(START, "cache_check")

    def route_cache(state: AgentState) -> str:
        return "end" if state.get("cache_hit") else "classify"

    builder.add_conditional_edges(
        "cache_check",
        route_cache,
        {"end": END, "classify": "classify"},
    )

    def route_intent(state: AgentState) -> str:
        return state.get("intent", "out_of_scope")

    builder.add_conditional_edges(
        "classify",
        route_intent,
        {"faq": "agent", "greeting": "greet", "out_of_scope": "decline"},
    )

    builder.add_conditional_edges(
        "agent",
        tools_condition,
        {"tools": "tools", "__end__": "cache_store"},
    )
    builder.add_edge("tools", "agent")
    builder.add_edge("greet", END)
    builder.add_edge("decline", END)
    builder.add_edge("cache_store", END)

    return builder.compile(checkpointer=checkpointer)