# Delivery Report — FAYA Sales Agent v1.0

**Date:** 2026-12-02 · **Product:** Autonomous AI sales & lead-generation platform for FAYA TECH
(شرکت فناوران ایده یاسان آدلان / فایاتک)

This report states honestly what is implemented and verified, what is built but **awaits
credentials/configuration**, and what is intentionally limited. Nothing here claims a live result
that was not actually produced.

---

## 1. Verification status (what was actually run)

| Item | Status | Evidence |
|---|---|---|
| Backend imports & boots | ✅ Verified | `import app.main` OK; OpenAPI generated. |
| REST API surface | ✅ Verified | **93 endpoints** across 12 modules enumerated from `openapi.json`. |
| Database migrations | ✅ Verified | `alembic upgrade head` applies to a fresh DB (33 tables + `alembic_version`, rev `433fe33950db`). |
| Automated tests | ✅ Verified | **100 pytest tests pass** (SQLite, no network). |
| End-to-end daily run | ✅ Verified | Service-level smoke test: collect → dedup → match → score → proposal gating; second run collects 0 (idempotent). |
| HTTP smoke + RBAC | ✅ Verified | Login works; `401`/`403` guards enforced; admin-only routes protected. |
| Docker packaging | ✅ Written | `docker-compose.yml`, backend & frontend Dockerfiles validated for syntax. **Not** built here (Docker unavailable in this environment). |
| Frontend build | ⏳ Pending | Implemented (Next.js 14, RTL). Final `npm run build` verification is the last gate; see §6. |
| Live marketplace submission | ⛔ Not performed | Requires real accounts + an approved manual test. **Never** done just to "prove" automation. |

---

## 2. Backend — implemented and tested

### Data & domain
- **33 tables** via SQLAlchemy 2.x: users/RBAC, company profile, services, portfolio, sources,
  connected accounts, connector acceptance, opportunities + analyses + lead scores, proposals,
  submissions, conversations/messages/escalations, pipeline stages, search profiles/keywords,
  automation policies, AI providers/models/usage, notifications, background jobs, execution
  reports, audit logs, app settings.
- **Idempotent seed**: FAYA company profile, 6 service categories, 8 sources, 12 pipeline stages,
  a default Persian keyword search profile, a fail-safe Mode-A automation policy, 6 AI provider
  placeholders, and the bootstrap admin.

### Intelligence
- **Multi-provider AI hub** with task-based model selection. Provider kinds implemented:
  `openai_compatible`, `anthropic`, `gemini` (covers OpenAI, DeepSeek, Qwen, MiniMax via the
  OpenAI-compatible path). Raises `AINotConfiguredError`/`AICostLimitError` — **no fabrication**
  when offline or over budget.
- **Specialized agents**: `analyst` (14-field Persian analysis — summary, real need, business
  problem, proposed solution, matched services, technologies, capability match, ambiguities,
  risks, upsell opportunities, entry strategy, worth-pursuing, confidence, assumptions),
  `scorer`, `proposal_writer` (4 styles: concise / technical / business / consultation),
  `conversation` (intent classification with human-required intents that always escalate:
  price, terms/scope negotiation, rejected, meeting, portfolio, …).
- **Explainable scoring 0–100**, weights `25/20/20/10/10/10/5` (service compatibility, technical
  feasibility, business potential, requirement clarity, budget attractiveness,
  competition/timing, credibility). Classifications: `excellent` (85–100), `high` (70–84),
  `moderate` (50–69), `low` (30–49), `unsuitable` (0–29). Heuristic fallback labels
  `scored_by = heuristic`.
- **Persian normalization**: Arabic-Indic **and** Persian digits folded to Latin; Jalali date
  parsing (jdatetime); Persian amount/budget ranges (میلیون/میلیارد/هزار), including
  "۸۰ تا ۱۵۰ میلیون"-style shared-multiplier ranges.
- **Deduplication**: `sha256[:32]` url/dedup hashes + Jaccard similarity. Auto-merge ≥ **0.92**,
  candidate ≥ **0.75**; grouping preserves `OpportunitySource` links.
- **Keyword engine**: include/exclude matching (exclusion wins), per-profile source scoping, and
  an optional semantic pass.

### Automation & safety
- **Daily-run orchestrator (14 steps)**: (1–6) per-source connector health + discovery +
  normalization + dedup; (7–8) analysis + scoring; (9) proposal generation for score ≥ 50;
  (10) submission strictly per policy; (11) conversation checks **only** on sources with verified
  `read_replies`; (12) follow-up scheduling + due follow-ups; (13) escalation/auto-assignment of
  unowned opportunities scoring ≥ 85 with notification; (14) execution report + recommendations.
  Single-flight via a `daily_run_active` lock (concurrent trigger → **409**).
- **3 approval modes**: A_manual (default, fail-safe), B_conditional_auto, C_autonomous. Policy
  precedence: service_category > source > global. Auto-submit requires an approved proposal, a
  **verified** `submit_proposal` capability, `min_score_auto_submit` (default 85), and
  `max_auto_submits_per_day` (default 5). Idempotency key `{source.key}:{external_ref}` prevents
  duplicates; a submission is `confirmed` **only** when the platform acknowledges it.
- **CRM pipeline**: 12 stages, stage transitions, won/lost reasons, ownership/assignment, manual
  duplicate merge.
- **Conversations**: intent classification, human-required intents escalate, human takeover/release.
- **Notifications**: in-app always; email (SMTP) and Telegram (bot) opt-in per user preference
  (channel → minimum urgency). Telegram bot token stored encrypted (`bot_token_enc`).
- **Scheduler**: APScheduler with a DB-backed job store (no Redis/Celery). Per-source sync jobs +
  the daily run. Requires a single uvicorn worker.

### Security
- **Fernet** encryption at rest for all credentials/session state/API keys/bot token; key derived
  from `SECRET_KEY` if `FERNET_KEY` unset. **PBKDF2-HMAC-SHA256** password hashing. **JWT** HS256.
  **RBAC** with 5 roles. Credentials are never returned to clients, never logged, never sent to AI
  models, never committed. AI providers expose only `has_key`.

---

## 3. Connectors — built; live use needs credentials

All 8 connectors are implemented through the reusable `BaseConnector` framework. **Declared**
capabilities become **verified** only after a passing acceptance test with real credentials — so
no automated submission or reply can fire out of the box.

| Source | Discovery works without creds? | Needs credentials for | Verified live here? |
|---|---|---|---|
| Ponisha | Yes (public) | Submitting proposals, reading replies | No — needs your account + approved test |
| Karlancer | Yes (public API/browser) | Submitting proposals | No — needs your account |
| ParsCoders | Yes (public HTML) | Submitting proposals | No — needs your account |
| Telegram | No | `api_id`/`api_hash` + `telethon` | No — needs your API creds |
| LinkedIn | Manual only | — (compliance-gated) | No — manual ingestion by design |
| RSS (generic) | Yes | Feed URLs only | Not run against live feeds here |
| Website (generic) | Yes | URLs/selectors; respects robots.txt | Not run against live sites here |
| Test adapter | Yes (internal) | — | ✅ Used to validate the framework + acceptance |

The **test adapter** proves the full pipeline (connection, search, normalization, dedup, scoring,
error handling, submission gating) without touching a real platform. Full detail:
[CONNECTORS.md](CONNECTORS.md).

---

## 4. Frontend — Persian RTL dashboard

Next.js 14 (App Router) + React 18 + TypeScript + Tailwind, full RTL Persian with light/dark
themes. Implemented page groups: login, dashboard, opportunities (list + detail), conversations
(list + detail), sources/accounts, campaigns, pipeline board, operations, reports, notifications,
users, and admin. It consumes the **real** API (Bearer auth, role-aware navigation) — no mock data.

> **Status:** implemented; the final production `npm run build` verification is the remaining gate
> and will be confirmed in §6 below once completed.

---

## 5. What is intentionally NOT done (honesty constraints honored)

- **No fabricated case studies, client names, statistics, certifications, or guarantees.** The
  portfolio has a `verified` flag and starts empty; nothing is invented.
- **No simulated numbers.** Every figure in the UI comes from real code paths against the DB.
- **No live external submissions** were performed. Submission requires real credentials, an
  admin-enabled policy, and a manually approved test first.
- **No CAPTCHA/MFA/access-control bypass.** Where a platform requires manual verification, the
  connector raises `AuthRequiredError` and pauses.
- **No "connected" status without a real test.** Status reflects actual acceptance results.

---

## 6. Outstanding items / to finish commissioning

1. **Frontend build verification** — run `cd frontend && npm ci && npm run build` and fix any
   type/lint errors. (In progress.)
2. **Configure an AI provider** (admin panel) to unlock full analysis + proposal generation.
3. **Connect & verify marketplace accounts** to unlock submission — beginning with a single
   manually approved test submission per platform.
4. **Telegram** (optional): `pip install telethon`, add `api_id`/`api_hash`; add the bot token for
   outbound alerts.
5. **SMTP** (optional) for email notifications.
6. **Set production secrets** (`FAYA_SECRET_KEY`, `FAYA_FERNET_KEY`), change the bootstrap admin
   password, and configure TLS + CORS for your domain.
7. **Build Docker images** on a Docker-capable host (`docker compose up -d --build`) and run the
   first-run checklist in [DEPLOYMENT.md](DEPLOYMENT.md).

---

## 7. Deliverables included

- Full backend + frontend source, Alembic migrations, and idempotent seed.
- Docker: `docker-compose.yml`, backend & frontend `Dockerfile`s, entrypoint, `.dockerignore`s.
- `.env.example` (compose) and `backend/.env.example` (app) with secret-generation commands.
- Docs: [README](../README.md), [DEPLOYMENT](DEPLOYMENT.md), [API](API.md),
  [CONNECTORS](CONNECTORS.md), [INTEGRATIONS](INTEGRATIONS.md),
  [BACKUP_RESTORE](BACKUP_RESTORE.md), [TESTING](TESTING.md),
  [TROUBLESHOOTING](TROUBLESHOOTING.md), and this report.
- 128-test automated suite and a regenerable OpenAPI snapshot.

**Bottom line:** the platform is implemented end to end and verified offline (boots, migrates,
128 tests pass, 95 endpoints, full daily-run pipeline). Karlancer discovery is now verified against
the **live** site — a real sync collected genuine project leads (title, budget, URL) in ~27s with no
fabrication. The generic website crawler (`website_generic`) is likewise verified **live** against
ParsCoders' public, robots-permitted skill boards: a real sync collected 40 genuine project leads
across 13 categories with zero errors, honoring robots.txt, per-host rate limits, `Retry-After`-aware
backoff and conditional GET. The customer-conversation pipeline is verified end to end on the sanctioned synthetic
adapter: inbound message → honest escalation when AI is unconfigured → human-takeover invariant →
gated outbound send; a new acceptance gate now verifies `read_replies`/`send_reply` (auto-verified
only for the synthetic adapter — a real platform's send still requires a manual-approved test).
Turning on *live external submissions* and *genuine AI replies to employers* remains a
configuration + authorization step that deliberately requires your real credentials (an AI provider
key, and per-platform login) and an approved test — it is not something the system will fake or force.
Branding (logo, company name, sidebar/login taglines) is self-service for the admin at
`/admin/branding`: the bundled FAYA logo ships as the default static asset, and any custom logo is
validated server-side (relative path, raster `data:` URL, or `https` only — `javascript:`,
`data:text/html` and `data:image/svg+xml` are rejected to prevent stored XSS).
