"""Application entrypoint: polling (default) or FastAPI webhook mode."""

import asyncio
import logging
import os
import signal

from telegram.ext import Application, CommandHandler, MessageHandler, filters

from app.bot import handle_message, start
from app.config import TELEGRAM_BOT_TOKEN
from app.graph.builder import build_graph
from app.rag.vector_store import get_vector_store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def build_application(graph):
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    application.bot_data["graph"] = graph
    application.add_handler(CommandHandler("start", start))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )
    return application


async def run_polling(application) -> None:
    await application.initialize()
    await application.start()
    await application.updater.start_polling()
    logger.info("Bot is running in polling mode. Press Ctrl+C to stop.")

    stop_event = asyncio.Event()
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass
    await stop_event.wait()

    await application.updater.stop()
    await application.stop()
    await application.shutdown()


async def main() -> None:
    webhook_url = os.getenv("WEBHOOK_URL")
    saas_mode = os.getenv("SAAS_MODE", "").lower() in {"1", "true", "yes"}
    if webhook_url or saas_mode:
        import uvicorn

        from app.api import app as fastapi_app

        port = int(os.getenv("PORT", "8000"))
        logger.info("Starting webhook (SaaS) server on port %s", port)
        config = uvicorn.Config(fastapi_app, host="0.0.0.0", port=port, log_level="info")
        server = uvicorn.Server(config)
        await server.serve()
        return

    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")

    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    from app.config import DATABASE_URL
    from app.llm import get_chat_llm

    llm = get_chat_llm()

    async with AsyncPostgresSaver.from_conn_string(DATABASE_URL) as checkpointer:
        await checkpointer.setup()
        vector_store = await get_vector_store()
        graph = build_graph(checkpointer, vector_store, llm)
        application = build_application(graph)
        await run_polling(application)


if __name__ == "__main__":
    asyncio.run(main())