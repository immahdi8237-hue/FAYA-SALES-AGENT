# Troubleshooting Guide

Symptoms are grouped by area. Each entry lists the likely cause and the fix. For deeper context
see [DEPLOYMENT.md](DEPLOYMENT.md), [INTEGRATIONS.md](INTEGRATIONS.md), and
[BACKUP_RESTORE.md](BACKUP_RESTORE.md).

---

## Startup & database

**Backend exits immediately / "alembic upgrade failed".**
The entrypoint prints a warning and falls back to `create_all`, so the app may still boot. To fix
properly: confirm `FAYA_DATABASE_URL` is reachable, then run `alembic upgrade head` manually and
read the error. A stale DB from an older schema usually needs a fresh migration chain or a
restore.

**`connection refused` / `password authentication failed` (Postgres).**
Check the URL format `postgresql+psycopg2://user:pass@host:5432/db`, that the `postgres` service
is healthy (`docker compose ps`), and that credentials match the root `.env`. In Compose the host
is the service name `postgres`, not `localhost`.

**App works locally (SQLite) but not in Docker (Postgres).**
They are different databases. Local dev defaults to `sqlite:///./data/faya.db`; Compose sets
`FAYA_DATABASE_URL` to Postgres. Data does not carry over — re-seed/re-enter as needed.

---

## Scheduler & daily run

**Scheduled jobs run more than once.**
The scheduler is in-process. Ensure the backend runs with **one** worker
(`FAYA_UVICORN_WORKERS=1`) and that only **one** instance has `FAYA_SCHEDULER_ENABLED=true`. Do
not `docker compose up --scale backend=N`.

**`POST /api/operations/daily-run` returns 409.**
A daily run is already in progress (single-flight lock `daily_run_active`). Wait for it to finish;
check `GET /api/operations/status` and `GET /api/operations/jobs`. If a crashed run left a stuck
lock, inspect the `BackgroundJob` row and clear it once you are certain no run is active.

**Daily run collects 0 items on the second execution.**
Expected. Dedup/idempotency means already-seen records are skipped (`already_collected` /
`duplicate_of_*`). This is correct behavior, not a failure.

---

## Sources & connectors

**A source shows status `error`.**
Open the source and read `last_error`. Common causes: no verified account, network/robots
restriction, or the platform changed its markup. Run **Test** (`POST /sources/{id}/test`) to see
the real error, then **Acceptance** to re-verify gates.

**Account verify fails with `InvalidURL: Invalid port: ':1]'` (or similar).**
This is an environment issue, not a connector bug. httpx parses `NO_PROXY` into URL patterns when
`trust_env=True` (its default) and 0.29 chokes on a **bracketed IPv6** entry such as `[::1]`,
reading `:1]` as a port — this crashes every outbound client at construction time, before any
request. All app HTTP now goes through `app/services/http_client.py`, which pins `trust_env=False`
(connectors/AI/notifications connect directly and never need ambient proxies), so the malformed
variable is ignored. If you ever see this again from a third-party library, either drop the
brackets (`NO_PROXY=...,::1` instead of `[::1]`) or unset `NO_PROXY` for the backend process.

**Status stuck at `awaiting_credentials`.**
The connector needs an account (e.g. Telegram, or marketplace submission). Add and **verify** an
account from *اتصال حساب‌ها*. See [INTEGRATIONS.md](INTEGRATIONS.md).

**`AuthRequiredError` / source paused.**
The platform requested MFA/CAPTCHA/manual login. This is intentional — the system never bypasses
security. Complete the manual login through the account panel, then resume.

**Playwright errors: "browser not installed" / "Playwright نصب نیست" / missing libs.**
Browser connectors import Playwright lazily. In Docker the backend image already ran
`playwright install --with-deps chromium`. For manual installs run
`pip install playwright && playwright install chromium`, and keep `FAYA_PLAYWRIGHT_HEADLESS=true`
on servers. Note: `requirements.txt` once pinned `playwright … ; python_version < "3.14"`, which
silently skipped the install on Python 3.14+ and surfaced as "Playwright نصب نیست" at sync time —
that marker has been removed.

**Karlancer sync collects nothing / is very slow (multi-minute).**
Karlancer has no public JSON API, and its old `/projects?q=` search path returns **HTTP 404** — the
previous browser path loaded that 404 with `wait_until="networkidle"`, burning ~30–45s per query and
collecting zero leads. The connector now scrapes the server-rendered
`https://www.karlancer.com/search?query=…` page directly over HTTP (fast, a few seconds) and parses
slug-based project links (`/projects/<slug>-<uniqueId>`); the card text carries title, budget
(`بودجه … تومان`), duration and description, which normalization parses. Playwright is only a
last-resort fallback (now `domcontentloaded` + `wait_for_selector`). If it returns 0 leads, confirm
the search page still lists projects without a login wall and that `PROJECT_HREF_RE` matches the
current link pattern.

**Telegram: "کتابخانه telethon نصب نیست".**
MTProto support requires `pip install telethon` (intentionally not a base dependency). Then
provide `api_id`/`api_hash` and complete the first login manually.

**Generic website watcher returns nothing.**
It respects **robots.txt** and rate limits. Confirm the target allows crawling, the URL/selectors
in the source `config` are correct, and the page is public.

---

## AI, scoring & proposals

**No proposals are generated.**
If no AI provider is configured, the system will **not fabricate** proposals for real sources —
`POST /opportunities/{id}/generate-proposal` returns an honest `503`. Add a provider key and enable
task models in the admin panel for real AI proposals. Until then, scoring uses the transparent
heuristic (`scored_by = heuristic`) and acceptance analysis/proposal gates are `skipped`.
The single exception is the **test_adapter** source (TEST-ONLY): it may emit a clearly-labelled
`model = test-template` artifact (content headed «سند آزمایشی — TEST ARTIFACT») so the mechanical
cycle lead → proposal → approve → submit can be exercised end-to-end without an AI key and without
touching a real platform. This path is hard-guarded to `test_adapter` and can never run for a real
source.

**Scores look "flat" / labelled heuristic.**
That is the offline fallback. Configure an AI provider for full 11-field Persian analysis and
AI-assisted scoring rationale.

**AI calls fail with a cost-limit error.**
You hit `FAYA_DAILY_AI_COST_LIMIT` / `FAYA_MONTHLY_AI_COST_LIMIT`. Raise them deliberately or wait
for the window to reset. This guard prevents runaway spend.

**Submission is blocked even though a proposal is approved.**
Auto/manual submission also requires the source's `submit_proposal` capability to be **verified**
(a passing acceptance test with real credentials) and the idempotency key to be new. This prevents
unconfirmed or duplicate submissions.

---

## Credentials & encryption

**Stored credentials suddenly fail to decrypt.**
`FAYA_FERNET_KEY` (or `FAYA_SECRET_KEY`, when Fernet is derived from it) changed. Restore the
original key. If it is truly lost, re-enter and re-verify the affected accounts. **Never** rotate
the Fernet key on a live database without a plan.

**I can see `has_key: true` but not the key.**
Correct and by design. Keys/ciphertext are never returned to the client or logged.

---

## Frontend

**Dashboard loads but all data calls fail (CORS / network).**
- Verify `NEXT_PUBLIC_API_BASE_URL` points at the API **from the browser's perspective**
  (`http://localhost:8000/api` locally). It is inlined at build time — rebuild the frontend after
  changing it.
- Ensure the backend's `FAYA_CORS_ORIGINS` includes the frontend origin (e.g.
  `http://localhost:3000`).
- Origin spelling matters: a page opened as `http://127.0.0.1:3000` is a **different** origin from
  `http://localhost:3000`, and a preflight that is not allowed answers `400`. The login form then shows
  «اتصال به سرور برقرار نشد» even though the backend is healthy — check the browser console for a CORS
  line before suspecting the API. List both spellings (the default does).
- Confirm the port is actually served by the build you are testing. Next dev and uvicorn survive a closed
  chat session, so an older backend on `:8000` can answer while missing every route the UI calls.
  `GET /openapi.json` (or `/health`) against the port settles it.

**Login succeeds but requests still 401.**
The token may have expired (`FAYA_JWT_EXPIRE_MINUTES`, default 720). Log in again. Confirm the
frontend sends `Authorization: Bearer <token>`.

**`npm run build` fails with TypeScript errors.**
Read the first error; the build is strict. Ensure Node 20 and a clean install (`rm -rf node_modules
package-lock.json && npm ci`). Missing pages referenced by the sidebar must exist under `app/`.

**RTL/layout looks broken.**
The app is RTL Persian (`dir="rtl"`, Vazirmatn). Confirm `app/layout.tsx` sets `dir="rtl"` and
`lang="fa"`, and that Tailwind's RTL-aware classes are intact.

---

## Docker

**`docker compose up` builds very slowly the first time.**
The backend image installs Playwright Chromium (~hundreds of MB). Subsequent builds use cache.

**Port already in use (8000/3000).**
Change `BACKEND_PORT` / `FRONTEND_PORT` in the root `.env`, then `docker compose up -d`.

**Containers restart in a loop.**
`docker compose logs backend` (or `postgres`). Usually a bad `FAYA_DATABASE_URL`, a missing
secret, or Postgres not yet healthy. Postgres has a healthcheck; backend waits for it via
`depends_on: condition: service_healthy`.

**Healthcheck failing.**
`curl -fsS http://localhost:8000/health` from the host. If it fails inside the container, check
that uvicorn is running with `--workers 1` and no import error occurred at startup.

---

## Getting help / diagnostics to collect

- `docker compose ps` and `docker compose logs --tail=200 backend`
- `GET /health`, `GET /api/operations/status`
- The source's `last_error` and its acceptance records (`GET /api/sources/{id}/acceptance`)
- `GET /api/admin/audit-logs` (admin) for a trail of actions
- The exact `FAYA_*` env in use (**redact secrets**)
