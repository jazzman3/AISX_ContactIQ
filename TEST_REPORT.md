# ContactIQ v2.0.0 verification
- `python -m pytest -q`: 37 passed (26 original + 11 new).
- `node --check app/static/ui.js`: passed.
- Uvicorn HTTP readiness endpoint and seed script: passed, 3 knowledge articles, 4 interactions, 5 assessments and 1 pending action.
- Existing v1 SQLite database initialized under v2, two users preserved, new inbound table created: passed.
- SQLite online backup + integrity verification: passed.
- New tests: signed intake, replay idempotency, payload conflict, invalid/expired signature, provider mismatch, disabled connector, body size, readiness/request ID, login/API limits, optional copilot-only generation and invalid citation fallback (mock).
- Browser attempt using Chromium blocked by environment policy (`ERR_BLOCKED_BY_ADMINISTRATOR`). No dashboard screenshot claimed.
- Not tested: Docker build/Compose, public TLS, real vendors, real model provider, backup restoration, password rotation, load or independent security testing. Tests use synthetic data and temporary databases. See RELEASE_NOTES.md for remaining pilot and production gates.
