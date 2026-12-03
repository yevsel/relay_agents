# Remaining gaps

- Finish Telegram token encryption rollout. New writes are encrypted when `TELEGRAM_TOKEN_ENCRYPTION_KEY` is set; existing plaintext rows remain readable and still need re-encryption.
- Make webhook processing durable. Updates are deduplicated and scheduled after the 200 response, but FastAPI in-process background tasks can be lost on restart; use a queue and worker.
- Move document embedding and webpage scraping to background jobs. Report pending, ingested, and failed states in the dashboard.
- Keep scraped and retrieved text isolated as untrusted input. The agent has read-only tools and explicit prompt guidance, but prompt instructions alone are not a security boundary.
- Add per-tenant request rate limits and token budgets to prevent one workspace from consuming shared model quota.
