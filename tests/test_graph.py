"""Tests for the LangGraph support agent flow."""

import unittest
from unittest.mock import AsyncMock, MagicMock

from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver

import tests  # noqa: F401
from app.graph.builder import build_graph
from app.graph.nodes import IntentClassification


class _FakeLLM:
    def __init__(self, intent: str, agent_replies: list[AIMessage], greet_reply: str = "Hello! How can I help?"):
        self._intent = intent
        self._agent_replies = list(agent_replies)
        self._greet_reply = greet_reply

    def with_structured_output(self, schema):
        intent = self._intent

        class _Classifier:
            async def ainvoke(self, messages):
                return IntentClassification(intent=intent)

        return _Classifier()

    def bind_tools(self, tools):
        replies = self._agent_replies

        class _AgentLLM:
            async def ainvoke(self, messages):
                return replies.pop(0)

        return _AgentLLM()

    async def ainvoke(self, messages):
        return AIMessage(content=self._greet_reply)


class GraphFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_greeting_routes_to_greet(self):
        store = MagicMock()
        llm = _FakeLLM("greeting", agent_replies=[], greet_reply="Hi there!")
        graph = build_graph(MemorySaver(), store, llm)

        result = await graph.ainvoke(
            {"messages": [HumanMessage(content="hi")]},
            config={"configurable": {"thread_id": "t1"}},
        )
        self.assertEqual(result["intent"], "greeting")
        self.assertEqual(result["messages"][-1].content, "Hi there!")

    async def test_unknown_intent_falls_back_to_decline(self):
        store = MagicMock()
        llm = _FakeLLM("unexpected_label", agent_replies=[])
        graph = build_graph(MemorySaver(), store, llm)

        result = await graph.ainvoke(
            {"messages": [HumanMessage(content="write a poem")]},
            config={"configurable": {"thread_id": "t2"}},
        )
        self.assertEqual(result["intent"], "out_of_scope")
        self.assertIn("customer-support assistant", result["messages"][-1].content)

    async def test_faq_runs_retriever_tool_and_answers(self):
        store = MagicMock()
        store.asimilarity_search = AsyncMock(
            return_value=[Document(page_content="Refunds take 48 hours.")]
        )
        tool_call_msg = AIMessage(
            content="",
            tool_calls=[{"name": "search_faq", "args": {"query": "refund"}, "id": "call_1"}],
        )
        final_msg = AIMessage(content="Refunds are processed within 48 hours.")
        llm = _FakeLLM("faq", agent_replies=[tool_call_msg, final_msg])
        graph = build_graph(MemorySaver(), store, llm)

        result = await graph.ainvoke(
            {"messages": [HumanMessage(content="How do refunds work?")]},
            config={"configurable": {"thread_id": "t3"}},
        )
        self.assertEqual(result["intent"], "faq")
        store.asimilarity_search.assert_awaited_once_with("refund", k=4)
        self.assertEqual(result["messages"][-1].content, "Refunds are processed within 48 hours.")
