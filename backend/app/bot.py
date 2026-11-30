"""Telegram bot handlers and shared message reply helpers."""

import logging

from langchain_core.messages import HumanMessage
from telegram import Update
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)

START_MESSAGE = (
    "Hi! I'm your support assistant. Ask me anything about our product or services."
)
FALLBACK_REPLY = "I couldn't generate a response. Please try again."
TELEGRAM_MAX_LEN = 4000


def extract_reply(result: dict) -> str:
    """Extract the latest non-empty AI reply from a LangGraph result."""
    messages = result.get("messages", [])
    for msg in reversed(messages):
        content = getattr(msg, "content", None)
        if content and getattr(msg, "type", "") == "ai":
            return str(content)
    return FALLBACK_REPLY


def chunk_text(text: str, limit: int = TELEGRAM_MAX_LEN) -> list[str]:
    """Split text into chunks within Telegram's message length limit."""
    if not text:
        return [FALLBACK_REPLY]
    return [text[i : i + limit] for i in range(0, len(text), limit)]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(START_MESSAGE)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    graph = context.application.bot_data.get("graph")
    if graph is None:
        await update.message.reply_text("Bot is still starting up, please try again.")
        return

    chat_id = str(update.effective_chat.id)
    user_text = update.message.text

    try:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    except Exception:  # noqa: BLE001
        pass  # typing indicator is best-effort

    try:
        result = await graph.ainvoke(
            {"messages": [HumanMessage(content=user_text)]},
            config={"configurable": {"thread_id": chat_id}},
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Graph invocation failed")
        await update.message.reply_text(f"Sorry, something went wrong: {exc}")
        return

    reply = extract_reply(result)
    for chunk in chunk_text(reply):
        await update.message.reply_text(chunk)