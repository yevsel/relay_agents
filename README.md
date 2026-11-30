# Relay Agents

Multi-tenant SaaS: business owners connect their Telegram bot, upload docs, and get a
RAG-powered support agent serving their customers.

## Layout
```
backend/    FastAPI + LangGraph + pgvector + Postgres (serves API, webhooks, and built frontend)
frontend/   React (Vite) dashboard
docker-compose.yml  shared Postgres + backend (with bundled frontend)
```

## Run everything (Docker)
```bash
# edit backend/.env
POSTGRES_PORT=5433 HOST_PORT=8080 FRONTEND_PORT=5173 docker compose up -d --build
```
This starts Postgres/pgvector, Redis, Keycloak, the backend, and the frontend.

- Public homepage with hot reload: `http://localhost:5173/`
- Dashboard with hot reload: `http://localhost:5173/app`
- Production homepage: `http://localhost:8080/`
- Production dashboard: `http://localhost:8080/app`
- API: `http://localhost:8080`
- Keycloak: `http://localhost:8081`

The homepage is public. Keycloak uses `check-sso`, so signed-in visitors see an
**Open dashboard** action and everyone else gets **Sign in** / **Get started**. `/app`
requires authentication. The frontend container runs Vite and proxies `/api` to the
backend over the Compose network. `frontend/dist` is still built into the backend
image, so `8080` works as a single-service production endpoint.

## Gmail inbox monitoring

To enable Gmail connections, configure a Google OAuth web client and Gmail API, then set the `GOOGLE_*` and `GMAIL_*` values in `backend/.env` (see `.env.example`). The OAuth callback must exactly match `GOOGLE_REDIRECT_URI`; with Vite locally, use `http://localhost:5173/api/gmail/callback` and set `FRONTEND_ORIGIN=http://localhost:5173`. Create a Cloud Pub/Sub topic and grant `gmail-api-push@system.gserviceaccount.com` publish access. Configure an authenticated Pub/Sub push subscription to `POST {public-app-url}/gmail/push`, and set its audience and service account email in `.env`. Gmail needs a publicly reachable HTTPS push URL for live inbox notifications.

The dashboard asks each owner to connect Google and choose monitor, draft, or automatic reply mode. Google restricts Gmail message access; public deployments must complete the required OAuth verification and security review. Gmail watches are renewed by the backend once per day.

Owners can also add public webpage URLs from the knowledge base panel. Each page is scraped with LangChain `WebBaseLoader`, then chunked and embedded into that tenant's existing RAG collection. Private network targets and redirects are blocked; enter the final public URL directly.

## Run frontend in dev mode (optional, hot reload)
```bash
cd frontend && npm install && npm run dev
```
Proxy to backend is configured in `frontend/vite.config.js` (`/api` → `localhost:8080`).

See `CONTEXT.md` for the full architecture.
