# Relay Agents

Relay Agents is an early multi-tenant support assistant. A business owner connects a Telegram bot and gives it business information. The bot uses that workspace's knowledge base to answer customer questions in Telegram.

## What works today

- Sign in to the dashboard with Keycloak and create a workspace.
- Connect one Telegram bot to each workspace. Bot tokens are encrypted in the database.
- Add PDF, TXT, or Markdown files, or scrape a public webpage into the workspace knowledge base.
- Ask the bot questions in Telegram. Retrieval blends PostgreSQL full-text search and pgvector similarity; `HYBRID_ALPHA` defaults to 0.5.
- Receive Telegram webhook updates through a Postgres-backed queue with retries.

Each workspace has its own bot, API credentials, documents, vector collection, and conversation state. Webpage scraping is synchronous and limited to one submitted URL at a time. It does not crawl an entire site. Gmail inbox monitoring is not currently available in the backend.

## Run locally with Docker Compose

Requirements: Docker Desktop (or Docker Engine) with the Compose plugin, plus an API key for a supported chat and embedding provider. The example configuration uses Groq for chat and Ollama for embeddings; you can instead use OpenAI for both.

1. Create the backend environment file:

   ```bash
   cp backend/.env.example backend/.env
   ```

2. Edit `backend/.env`. Set `TELEGRAM_TOKEN_ENCRYPTION_KEY` to a Fernet key and configure providers:

   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Copy the generated key into `TELEGRAM_TOKEN_ENCRYPTION_KEY`. Keep it stable and backed up: losing it makes encrypted Telegram bot tokens unreadable.

   For Groq chat with local Ollama embeddings, set `GROQ_API_KEY` and make sure Ollama is running with the model in `OLLAMA_EMBED_MODEL` pulled. The example uses `nomic-embed-text`. For OpenAI chat and embeddings, set `LLM_PROVIDER=openai`, `EMBEDDING_PROVIDER=openai`, and `OPENAI_API_KEY`.

3. Start the stack:

   ```bash
   docker compose up -d --build
   ```

   Compose starts PostgreSQL with pgvector, the FastAPI backend, a Vite development frontend, Redis, and Keycloak. Redis is included in the stack but is not currently used for webhook jobs; those are stored in PostgreSQL.

4. Open the app:

   - Dashboard: <http://localhost:5173>
   - Backend health: <http://localhost:8080/health>
   - Keycloak admin console: <http://localhost:8081>

The imported `relay` realm does not include an application user. For local development, sign in to the Keycloak admin console with the development credentials `admin` / `admin`, select the `relay` realm, and create a user with a password. Then sign in to the dashboard with that user. These default admin credentials are for local development only; change them before exposing the service.

## Connect a Telegram bot

In the dashboard, create a workspace and follow the bot setup instructions. Create a bot with Telegram's [@BotFather](https://t.me/BotFather), then enter its token in the dashboard. The backend validates the token with Telegram and configures the bot webhook when a public `WEBHOOK_URL` is configured. For local development without a public HTTPS endpoint, Telegram cannot deliver live webhooks; use a deployed HTTPS endpoint to test customer messages end to end.

Add knowledge from the dashboard by uploading a PDF, TXT, or Markdown file, or by entering a public webpage URL. Failed sources can be retried with the dashboard's re-index or re-scrape action. Private network destinations are blocked for webpage fetching.

## Useful commands

```bash
docker compose logs -f backend   # backend logs
docker compose ps                # service status
docker compose down               # stop services; keeps the database volume
```

To also remove the local database volume and its contents, use `docker compose down -v`.

## Project layout

```text
backend/              FastAPI API, Telegram webhook worker, LangGraph agent, ingestion, and retrieval
frontend/             React + Vite dashboard and public landing page
keycloak/             Local Keycloak realm and database initialization
docker-compose.yml    Local development stack
CONTEXT.md            Architecture and implementation notes
gaps.md               Known remaining gaps
```

For the API routes and data model, see the FastAPI docs at <http://localhost:8080/docs> while the stack is running. See [CONTEXT.md](CONTEXT.md) for more architecture details and [gaps.md](gaps.md) for known limitations and follow-up work.
