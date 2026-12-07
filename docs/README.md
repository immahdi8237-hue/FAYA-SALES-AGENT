# FAYA Sales Agent — Documentation

Welcome. This set explains how to deploy, operate, extend, and troubleshoot the platform. Start
with the [project README](../README.md) for a quick start, then use the guides below.

| Document | Read it when you want to… |
|---|---|
| [DEPLOYMENT.md](DEPLOYMENT.md) | Deploy with Docker Compose or bare-metal, set up TLS/reverse proxy, review every environment variable, and run the first-run checklist. |
| [API.md](API.md) | Understand the REST API — **192 operations** by module, authentication, RBAC roles, conventions, and guarded (safety-critical) actions. |
| [FAYA_AGENT.md](FAYA_AGENT.md) | See how the in-house builder agent works without any paid model: service-branch catalog, brief extraction, honesty rules for unknown client facts, per-file validation, and the admin engine switch. |
| [CONNECTORS.md](CONNECTORS.md) | See the connector implementation matrix, capability model, acceptance gates, and how to add a new source. |
| [OPERATOR_LOOP.md](OPERATOR_LOOP.md) | The standing operator-simulation cycle: run the feature as the founder, fix what fails, and the current audit ledger. |
| [INTEGRATIONS.md](INTEGRATIONS.md) | Know exactly which integrations need credentials (AI providers, marketplaces, Telegram, SMTP), where to enter them, and what happens until you do. |
| [BACKUP_RESTORE.md](BACKUP_RESTORE.md) | Back up and restore PostgreSQL, the encryption keys, browser profiles, and config; verify a backup; plan disaster recovery. |
| [TESTING.md](TESTING.md) | Run the **372-test** suite, understand the test architecture and fixtures, and see what safety properties are asserted. |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | Fix common startup, scheduler, connector, AI, credential, frontend, and Docker problems. |
| [DELIVERY_REPORT.md](DELIVERY_REPORT.md) | Read an honest status: what is implemented and verified, what awaits credentials, and what is intentionally not done. |

## Key facts at a glance

- **Stack:** FastAPI · SQLAlchemy 2 · APScheduler (DB-backed) · PostgreSQL 16 (SQLite for dev) ·
  Next.js 14 (RTL Persian) · Playwright · Docker.
- **Single-worker rule:** the scheduler is in-process, so the backend runs with **one** uvicorn
  worker. Do not scale it horizontally while scheduling is enabled.
- **Safety defaults:** automation policy starts at **Mode A (manual approval)**; auto-submission
  needs an approved proposal, a **verified** capability, and an idempotency key; nothing is
  fabricated and no live submission happens without real credentials and an approved test.
- **Credentials:** encrypted at rest (Fernet), entered via the **admin panel**, never exposed to
  the frontend, logs, AI prompts, or Git.

## Operator quick tour (Persian UI)

1. **ورود** — log in with the bootstrap admin, then change the password.
2. **مدیریت سیستم** — add an AI provider key, review scoring weights and the daily-run schedule.
3. **منابع** — connect/verify accounts, run **Test** then **Acceptance** per source.
4. **عملیات روزانه** — trigger or inspect the daily run; review the execution report.
5. **فرصت‌ها** — inspect scored opportunities, analyses, and proposals.
6. **پایپلاین فروش** — move deals through the 12 stages.
7. **مکالمات** — handle customer replies; take over when human input is required.
8. **اعلان‌ها / گزارش‌ها** — monitor alerts and trustworthy, real-data reports.
