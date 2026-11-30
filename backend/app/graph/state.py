"""LangGraph state definition for the support agent."""

from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    # Conversation history (append-only via add_messages reducer).
    messages: Annotated[list[BaseMessage], add_messages]
    # Classified intent of the latest user message.
    intent: str
    # Whether a semantic cache hit occurred.
    cache_hit: bool