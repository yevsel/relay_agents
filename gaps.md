# Remaining gaps

- Finish Telegram token encryption rollout. New writes are encrypted when `TELEGRAM_TOKEN_ENCRYPTION_KEY` is set; existing plaintext rows remain readable and still need re-encryption.
- Move document embedding and webpage scraping to background jobs. Report pending, ingested, and failed states in the dashboard.
- Webhook replies are at-least-once. A crash after Telegram accepts a reply but before the queue row is marked processed can send it again; consider whether the residual duplicate risk needs mitigation.
- Keep scraped and retrieved text isolated as untrusted input. The agent has read-only tools and explicit prompt guidance, but prompt instructions alone are not a security boundary.
- Add per-tenant request rate limits and token budgets to prevent one workspace from consuming shared model quota.
- Evaluate hybrid-search relevance with representative queries and tune the global `HYBRID_ALPHA` from its 0.5 starting point.
