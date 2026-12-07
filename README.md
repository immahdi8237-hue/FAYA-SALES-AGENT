# FAYA Sales Agent — عامل فروش و سرنخ‌یابی هوشمند فایاتک

An autonomous, production-oriented **AI sales & lead-generation platform** for FAYA TECH
(شرکت فناوران ایده یاسان آدلان / فایاتک). It discovers opportunities from Iranian freelance
marketplaces and other sources, analyzes and scores them in Persian, drafts proposals, manages
conversations, and tracks a full CRM pipeline — behind a single Persian RTL dashboard.

> **Honesty & safety by design.** The system never fabricates data, never reports a submission as
> successful unless the platform confirmed it, never shows a "connected" status without a real
> test, and never bypasses CAPTCHA/MFA/access controls. Where credentials or permissions are
> missing, the integration is fully built and clearly marked as *awaiting configuration*.

---

## Stack

| Layer      | Technology |
|------------|------------|
| Backend    | FastAPI, SQLAlchemy 2.x, Pydantic 2, APScheduler (DB-backed job store) |
| Frontend   | Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS — full RTL Persian, light/dark |
| Database   | PostgreSQL 16 (production) · SQLite (local dev/tests) |
| Migrations | Alembic |
| Automation | Playwright (Chromium) for authorized-browser connectors |
| Packaging  | Docker & Docker Compose |
| Security   | Fernet encryption at rest for all credentials, PBKDF2 password hashing, JWT (HS256), RBAC |

Redis/Celery are **not** required: scheduling uses APScheduler with a database-backed job store.
Because the scheduler is in-process, the backend must run with a **single** uvicorn worker.

---

## Quick start (Docker)

```bash
# 1. Configure secrets
cp .env.example .env
#    -> edit .env and set FAYA_SECRET_KEY (and optionally FAYA_FERNET_KEY) to strong random values
#       python -c "import secrets; print(secrets.token_urlsafe(48))"

# 2. Build and run the full stack (postgres + backend + frontend)
docker compose up -d --build

# 3. Open the dashboard
#    http://localhost:3000   -> log in with the bootstrap admin (see .env)
#    http://localhost:8000/api/docs  -> interactive API docs
```

On first boot the backend applies migrations, seeds the company profile, services, sources,
pipeline stages, a default search profile, a fail-safe automation policy (Mode A — manual
approval), and the bootstrap admin user. **Change the bootstrap admin password immediately**
after first login.

---

## Local development (without Docker)

Backend (Python 3.12 recommended):

```bash
cd backend
python -m venv .venv && source .venv/Scripts/activate   # Windows Git Bash
pip install -r requirements-dev.txt
cp .env.example .env                                     # defaults to local SQLite
alembic upgrade head
uvicorn app.main:app --reload --port 8000                # keep 1 worker (scheduler)
```

Frontend (Node 20):

```bash
cd frontend
npm ci
cp .env.local.example .env.local                          # NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
npm run dev                                               # http://localhost:3000
```

Run the test suite:

```bash
cd backend && pytest -q          # 372 tests
```

---

## Documentation

| Document | Purpose |
|----------|---------|
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Production deployment (Docker + manual), reverse proxy, TLS, env reference |
| [docs/API.md](docs/API.md) | REST API reference — 192 operations grouped by module, auth, examples |
| [docs/FAYA_AGENT.md](docs/FAYA_AGENT.md) | The in-house builder agent: branch catalog, brief extraction, honesty rules, per-file validation, admin engine switch |
| [docs/CONNECTORS.md](docs/CONNECTORS.md) | Connector implementation matrix, capabilities, and how to add a source |
| [docs/OPERATOR_LOOP.md](docs/OPERATOR_LOOP.md) | The standing operator loop: simulate the founder, verify against real data, fix, and record |
| [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md) | Every integration that needs credentials and exactly what to provide |
| [docs/BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md) | Backup & restore for PostgreSQL, secrets, and browser profiles |
| [docs/TESTING.md](docs/TESTING.md) | Test architecture, how to run, and what is covered |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Common problems and fixes |
| [docs/DELIVERY_REPORT.md](docs/DELIVERY_REPORT.md) | What is implemented, what awaits configuration, and known limits |

---

## Repository layout

```
faya-sales-agent/
├── docker-compose.yml        # postgres + backend + frontend
├── .env.example              # compose-level variables (copy to .env)
├── backend/
│   ├── app/
│   │   ├── api/              # route modules (auth, opportunities, sources, admin, ...)
│   │   ├── connectors/       # BaseConnector + one module per source
│   │   ├── core/             # config, security (crypto/auth), deps, RBAC
│   │   ├── db/               # SQLAlchemy models + idempotent seed
│   │   ├── scheduler/        # APScheduler wiring (daily run + per-source sync)
│   │   └── services/         # discovery, scoring, proposals, dedup, pipeline, ...
│   ├── alembic/              # migrations
│   ├── tests/                # pytest suite
│   ├── Dockerfile            # backend image (Playwright Chromium included)
│   └── requirements*.txt
├── frontend/                 # Next.js 14 Persian RTL dashboard
│   ├── app/  components/  lib/
│   └── Dockerfile
└── docs/                     # this documentation set
```

---

## Operating principles (from the specification)

- **No simulation, no mock data.** Every number in the UI comes from the database, produced by
  real code paths. With no AI provider configured, scoring falls back to a transparent heuristic
  (labelled `heuristic`) and proposals are **not** fabricated.
- **Credentials are sealed.** Encrypted at rest with Fernet, decrypted only inside a connector
  call, never returned to the frontend, never logged, never sent to an AI model, never committed.
- **Verified, not assumed.** A source shows a passing status only after a real acceptance test.
  Capabilities are *declared* in seed data but only become *verified* after acceptance gates pass.
- **Human-in-the-loop by default.** Automation policy defaults to Mode A (manual approval). Live
  external submission requires explicit admin enablement plus a manually approved test first.
