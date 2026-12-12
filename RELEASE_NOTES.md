# ContactIQ 2.0.0 — production-oriented hardened release

All 12 original modules and both original architecture diagrams retained. This release is intended for controlled evaluation and pilot deployment with synthetic data, not certified production processing of customer data.

## New controls
- Signed HTTPS-normalized relay ingestion for Amazon Connect, Genesys, Five9 and NICE; per-provider HMAC secrets, five-minute timestamp window, transactional duplicate protection and conflict detection. Native vendor payload translation, event authorization at the provider and vendor account configuration remain integrator responsibilities. Default relay tenant is `aisx`.
- Persistent fixed-window login and authenticated API limits; request body cap (64 KiB), request IDs, metadata-only application request logs, optional HSTS, production API docs disabled.
- Opt-in external HTTPS chat-completion adapter for agent copilot only; accepts only existing source IDs, falls back to extractive retrieval on error, never executes actions. Drafts require human verification; source IDs do not guarantee factual grounding. No external model request by default.
- Expanded credential redaction; heuristic PII detection is incomplete. Continue using synthetic data. Retain independent workflow review and simulated backend execution.
- Non-root application container, read-only filesystem in production Compose, private app network and Caddy HTTPS reverse proxy; persistent SQLite storage. Single-host/single application instance design, not HA.
- Database maintenance CLI: backup, integrity verification, restore with preservation of current DB, password rotation and session revocation. Existing v1 schema upgraded additively at startup. Do not run v1 and v2 against the same DB concurrently.

## Verified
37 pytest cases passed in the local Python 3.13 environment. JavaScript syntax passed. Started Uvicorn, checked readiness and loaded synthetic demo records using real HTTP. Tested v1-to-v2 database initialization and verified a backup with SQLite integrity check. Browser navigation to localhost was blocked by environment policy; end-to-end browser testing, Docker, TLS, actual vendor relay, live LLM, restore and password rotation require deployment validation. No load test or independent penetration test performed.

## Before processing real data
Migrate to managed PostgreSQL with tested schema migrations, SSO/MFA, tenant provisioning, granular permissions, retention/deletion and consent workflows, encrypted storage and backups, secrets manager, monitoring/alerts, load and concurrency testing, privacy review, real vendor/CRM integration and security review. This release is not a claim of SOC 2, HIPAA, PCI DSS or other compliance.
