# Project: Relay Agents

## What it is
A SaaS where business owners sign up on a website, connect their own Telegram bot,
upload FAQ/business docs, and get a RAG-powered support agent that answers their
customers on Telegram. One shared deployment serves many isolated tenants.

## How it works (end to end)
1. Owner signs up on the web dashboard.
2. Owner pastes a Telegram bot token (created via @BotFather).
3. Backend validates the token (`getMe`), stores it, and calls Telegram `setWebhook`
   pointing at `/webhook/{bot_id}`.
4. Owner uploads docs (txt/md/pdf).
5. Backend chunks, embeds, and stores them in that tenant's own pgvector collection.
6. A customer messages the bot on Telegram.
7. Telegram POSTs the update to `/webhook/{bot_id}`. FastAPI checks the per-bot secret, stores the update payload under a unique `(bot_id, update_id)`, and returns 200.
8. A Postgres-backed worker claims queued updates with row locks, retries failures, and reclaims expired processing leases.
9. The worker looks up the bot → tenant → tenant's compiled LangGraph.
10. Graph: intent classifier → (faq → ReAct agent ↔ `search_faq` retriever) / greeting / decline. FAQ retrieval blends cosine vector similarity with PostgreSQL full-text search at `HYBRID_ALPHA=0.5` by default.
11. Answer is sent back through the Telegram API.
12. Conversation memory is persisted per `(tenant_id, chat_id)` in a Postgres checkpointer.

## Isolation model
- Vector store: one pgvector collection per tenant, named `faq_<tenant_hex>`.
- Conversation state: Postgres checkpointer thread IDs prefixed `<tenant_id>:<chat_id>`.
- API auth: `POST /tenants` issues a per-tenant `api_key` (stored hashed as `api_key_hash`); `GET /tenants/{id}` and `POST /tenants/{id}/docs` require `Authorization: Bearer <api_key>` or `X-API-Key`.
- Bot tokens: stored per tenant (encrypt at rest in production).

## Backend (`/Users/yevsel/Desktop/projects/relay_agents/backend`)
- `app/main.py` — entrypoint. Polling mode when `WEBHOOK_URL` and `SAAS_MODE` are empty; FastAPI server mode when either is set.
- `app/api.py` — FastAPI routes and the Postgres-backed Telegram update worker: `/health`, `POST /tenants`, `GET /tenants/{id}`,
  `POST /tenants/{id}/docs`, `POST /tenants/{id}/docs/{doc_id}/reingest`,
  `DELETE /tenants/{id}/docs/{doc_id}`, `POST /tenants/{id}/webpages`,
  `POST /webhook/{bot_id}`, `POST /webhook`, plus static serving of the built React SPA (`frontend_dist` / `frontend/dist`) at `/`.
- `app/models.py` — SQLAlchemy models: `Tenant`, `Bot`, `Document`.
- `app/db/__init__.py` — async SQLAlchemy engine/session and schema initialization.
- `app/tenants.py` — tenant/bot/document helpers, API key hashing/verification, and collection-name helper.
- `app/llm.py` — provider factories. Chat: Groq or OpenAI. Embeddings: Ollama or OpenAI.
- `app/graph/` — LangGraph agent: classifier node → ReAct loop → retriever tool.
- `app/rag/` — tenant-aware pgvector store, 50/50 vector/full-text retrieval by default, and single-file/directory ingestion.
- `app/bot.py` — Telegram handlers and shared reply/chunking helpers.
- `docker-compose.yml` — pgvector Postgres + app.

## Frontend (`/Users/yevsel/Desktop/projects/relay_agents/frontend`)
React + Vite dashboard (`App.jsx`, `api.js`): connect a Telegram bot token, upload `.txt`/`.md`/`.pdf` docs, add public webpages for scraping and RAG ingestion, connect Gmail, view source statuses, and refresh tenant status.

## Key decisions
- Telegram bots cannot be auto-created; users must create them with @BotFather and paste the token.
- Groq has no embeddings API, so embeddings use Ollama (free, local) or OpenAI.
- Switching embedding providers requires re-ingestion (vector dimensions must match).

## Tests (`/Users/yevsel/Desktop/projects/relay_agents/tests`)
Unit and API tests covering LangGraph routing, RAG ingestion, entrypoint modes, and FastAPI tenant/webhook endpoints (run with `python -m unittest discover -s tests`).
