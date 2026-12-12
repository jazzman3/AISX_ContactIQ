# AISX ContactIQ
## Enterprise Agentic AI Contact Center Transformation Platform

A production-oriented reference implementation for AISX LLC and a GitHub portfolio. It combines contact-center assessment, retrieval-based service assistance, agent workflow approvals, conversation analytics, workforce enablement, business value modeling and executive transformation planning. **Synthetic data only.** No native vendor connections, live telephony, email delivery, or CRM connection are provided. Optional signed relay intake and external copilot generation are available in v2; both disabled by default.

## Architecture
Both original diagrams supplied in the specification are included in `docs/`. The first shows customer channels, human and AI agents, vendor-neutral integration, governance and feedback. The second explicitly includes retrieval, agentic automation, analytics, QA and workforce intelligence.

```mermaid
flowchart TD
  A[Voice transcript / Chat / Email transcript] --> B[Normalized event API: simulated CCaaS adapters]
  B --> C[Conversation analytics and QA]
  D[Knowledge library] --> E[Lexical retrieval and grounded response]
  E --> F[Virtual agent / Agent copilot]
  F --> G[Human escalation]
  F --> H[Editor submits allowlisted backend action]
  H --> I[Independent reviewer]
  I --> J[Editor executes approved action in local simulator]
  C --> K[Executive dashboard]
  J --> K
  L[Readiness / opportunities / workforce / governance / ROI] --> K
  L --> M[30/60/90/365 day roadmap]
  K --> L
```

## Module map
| Module | Implementation |
|---|---|
| Contact Center AI Readiness | Six dimensions (1–5), percentage, gaps |
| AI Opportunity Intelligence | Weighted value, feasibility, inverse risk and inverse effort |
| Virtual Customer Service Agent | Extractive retrieval, citations, fallback and escalation |
| Agent Copilot | Same grounded retrieval engine in human-assistance mode |
| Agentic Workflow Automation | Allowlisted support ticket / callback requests, independent review, transactional one-time execution |
| Conversation Intelligence | Normalized transcripts, heuristic sentiment and intent, aggregate distribution |
| Quality Assurance Intelligence | Four heuristic checks; human validation required |
| Workforce Intelligence | Five skills dimensions and learning recommendations |
| Contact Center ROI | Annual costs, modeled labor value, net value, ROI, payback |
| Executive Dashboard | Interaction counts, mean handle time, CSAT, resolution, automated resolution, QA, transformation KPIs |
| AI Governance Center | Risk matrix, control policy, submit / approve / reject, audit |
| Transformation Roadmap | Traceable actions grouped at 30, 60, 90 and 365 days |

Extra workspaces: knowledge library and audit trail. The application uses local SQLite with tenant-scoped queries, PBKDF2 password hashes, expiring bearer sessions, editor/reviewer roles, input validation and security headers. The browser keeps the token only in memory. The default workspace is AISX; additional tenants are not provisioned by a public endpoint.

## Run locally (Windows PowerShell)
1. Extract the release and open `aisx-contactiq` in VS Code. Install Python 3.12 and Git.
2. In the VS Code terminal:
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements-dev.txt
   $env:ADMIN_PASSWORD = 'replace-with-your-own-unique-password'
   $env:REVIEWER_PASSWORD = 'replace-with-a-different-unique-password'
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
   Use distinct passwords with 12+ characters; they are used only when initializing an empty database. Do not commit credentials. If activation is blocked, use `.\.venv\Scripts\python.exe` directly.
3. Open http://127.0.0.1:8000. Sign in as `admin` (editor) or `reviewer` using the corresponding configured password. API documentation: http://127.0.0.1:8000/docs; health: http://127.0.0.1:8000/health.
4. In a second terminal, activate the same environment and set the same `ADMIN_PASSWORD`, then run `python seed_demo.py` once against an empty workspace.
5. Run `python -m pytest -q` from the root. Tests use a temporary database.

Linux/macOS: `python3 -m venv .venv`, `source .venv/bin/activate`, `export ADMIN_PASSWORD=...` and `export REVIEWER_PASSWORD=...`; other commands are identical.

## Docker
Copy `.env.example` to `.env` and replace both passwords; then `docker compose up --build -d`. The compose file binds only to localhost and persists SQLite in a named volume. Seed from a host Python environment with the matching password. `docker compose down` stops the service; do not add `-v` unless you intend to erase stored data. Docker build not verified in this environment.

## Demo walkthrough
- Load synthetic records. Open Executive dashboard to inspect CSAT (1–5 mean), handle time, resolution, QA, and projected financial value.
- Open Knowledge library to inspect articles. In Virtual customer agent or Agent copilot ask `shipping tracking`; inspect the grounded response and source IDs. Ask `refund shipping` and observe escalation.
- Add a synthetic interaction under Conversation intelligence. Select any provider and channel. Voice means a supplied transcript, not actual audio. Open Quality assurance to inspect checks.
- Open Agentic automation and submit a `create_support_ticket` action. Sign out; sign in as reviewer; approve with rationale. Sign back in as admin and execute. The backend simulator creates a local ticket record, never calls an external service. Repeated execution is blocked.
- Open Readiness, Opportunities, Workforce and ROI to add assessments. Open Governance as reviewer to review a submitted risk/control. Open Roadmap to see recommendations and Audit to see logged events.

## Scoring and interpretation
Readiness = mean of six 1–5 scores × 20. Opportunity priority = 20 × (0.4 value + 0.3 feasibility + 0.2 (6−risk) + 0.1 (6−effort)). Risk = likelihood × impact. Workforce gaps are scores below 4. Annual modeled productivity benefit = 12 × monthly hours saved × labor rate × adoption fraction. First-year cost = setup + 12 × monthly operating cost. ROI = (benefit−cost)/cost if cost > 0. Payback is setup divided by positive monthly net benefit. Labor value is not guaranteed cash savings. Dashboard uses reported resolution flags; it does not claim first-contact resolution. Heuristic QA checks greeting, empathy, next-step language and simple credential disclosure patterns, not legal compliance. No employee-level hiring, firing, or promotion decisions.

## GitHub and cloud demonstration
Create a new repository called `aisx-contactiq`. From the extracted directory:
```bash
git init -b main
git add .
git commit -m "Initial AISX ContactIQ reference implementation"
git remote add origin https://github.com/YOUR-USERNAME/aisx-contactiq.git
git push -u origin main
```
GitHub Actions configuration runs tests and builds the container. For a cloud demo use a container host with persistent disk, set `DATABASE_PATH` to that disk, inject the two passwords via secret manager, terminate TLS at the hosting platform and restrict access to invited demo users. Do not expose shared administrator credentials or real client information. Use separate demo databases and reset them regularly. No live cloud deployment was performed.

## Limits and release gates
The named CCaaS options are normalized event labels and simulator adapters; no vendor SDK/API, webhook authentication, audio streaming, call routing or actual voice/email connections are implemented. The retrieval engine is lexical and extractive rather than LLM-generated RAG; no embeddings or model inference are claimed. Keyword sentiment/QA and limited regex redaction are not validated production AI or comprehensive PII detection. The human copilot provides source-grounded suggestions, not live conversation streaming. Workflow requests are manually submitted; execution is deterministic, approval-gated and simulated. No autonomous model tool selection. No production compliance claim. Before real customer deployments: implement signed provider webhooks, provider-specific API adapters, SSO/MFA, rate limiting, managed PostgreSQL, backup/restore, retention/deletion controls, robust PII detection, secret rotation, observability, model evaluation, QA calibration, human escalation routing, security review, browser E2E and load tests. SQLite audit records are not tamper-evident. No software license granted by default; owner should select a license before public distribution.

## v2.0.0 hardened release
See `RELEASE_NOTES.md` and `TEST_REPORT.md`. The original local instructions still apply. The API now also offers `/ready`. Expected test result: 37 passed. Production Compose is a single-host HTTPS pilot deployment. It keeps the application port private and disables API documentation. Configure DNS, ports 80/443 and unique secrets, then run `docker compose -f compose.production.yaml up --build -d`. Check `https://YOUR-DOMAIN/ready`. Do not run local and production Compose simultaneously on the same database.

Optional signed event relay: set the respective `CONTACTIQ_WEBHOOK_AMAZON_CONNECT`, `CONTACTIQ_WEBHOOK_GENESYS`, `CONTACTIQ_WEBHOOK_FIVE9` or `CONTACTIQ_WEBHOOK_NICE` environment variable (32+ random characters) on the server and authorized sender. The relay translates actual vendor payloads into the normalized schema illustrated in `scripts/sample_event.json`. `python scripts/send_event.py amazon-connect scripts/sample_event.json` sends a signed test event to `CONTACTIQ_URL` (defaults to localhost:8000). No direct vendor connector is installed. Repeated identical payloads with the same event ID are deduplicated; conflicting payloads are rejected.

Optional generative copilot: set `CONTACTIQ_GENERATION_ENABLED=1`, `CONTACTIQ_LLM_URL` (HTTPS full chat completions endpoint), `CONTACTIQ_LLM_KEY`, `CONTACTIQ_LLM_MODEL`. Only enable after reviewing data egress and provider terms. The copilot sends redacted question and matching snippets, not full transcript; generation may hallucinate and requires human verification. Virtual agent remains extractive. Leave disabled for public portfolio demos.

Maintenance: `python scripts/db_admin.py backup backups/contactiq.db` (new path only); `python scripts/db_admin.py verify backups/contactiq.db`; stop all app processes before `python scripts/db_admin.py restore backups/contactiq.db` or `python scripts/db_admin.py rotate admin`. Restore and rotation are implemented but not exercised in verification. For production containers, use the same Compose file with `exec app python scripts/db_admin.py backup /app/data/backup.db` and copy the file off-host securely. Do not commit databases, backups, secrets or real customer information.
