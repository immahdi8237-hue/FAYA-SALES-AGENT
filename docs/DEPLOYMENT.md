# Deployment Guide

Two supported paths: **Docker Compose** (recommended) and **manual/bare-metal**. Both run the
same three components: PostgreSQL, the FastAPI backend (with APScheduler + Playwright), and the
Next.js frontend.

> **Single-worker rule.** The scheduler runs in-process. The backend must run with exactly
> **one** uvicorn worker (`FAYA_UVICORN_WORKERS=1`, the default). Do not horizontally scale the
> backend service, or scheduled jobs will run more than once. To scale the API separately from
> scheduling, run one scheduler-enabled instance and additional worker instances with
> `FAYA_SCHEDULER_ENABLED=false` behind the load balancer.

---

## A. Docker Compose (recommended)

### Prerequisites
- Docker Engine 24+ and Docker Compose v2.
- A host with 2 GB+ RAM (Playwright Chromium is bundled in the backend image).

### Steps
```bash
git clone <your-repo-url> faya-sales-agent
cd faya-sales-agent

# 1. Secrets
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # -> FAYA_SECRET_KEY
# optional but recommended:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # -> FAYA_FERNET_KEY
# edit .env: set FAYA_SECRET_KEY, FAYA_FERNET_KEY, POSTGRES_PASSWORD,
#            FAYA_BOOTSTRAP_ADMIN_PASSWORD, and public URLs/CORS for your domain.

# 2. Build + run
docker compose up -d --build

# 3. Verify
docker compose ps
curl -fsS http://localhost:8000/health
```
- Dashboard: `http://localhost:3000`
- API docs: `http://localhost:8000/api/docs`

The backend entrypoint runs `alembic upgrade head` automatically on start, then uvicorn. On the
very first boot the app also seeds defaults and the bootstrap admin.

### Production URLs & CORS
Set these in `.env` for a public domain, then rebuild the frontend (the API URL is inlined at
build time):
```
FAYA_CORS_ORIGINS=https://app.example.com
FAYA_PUBLIC_BASE_URL=https://app.example.com
NEXT_PUBLIC_API_BASE_URL=https://api.example.com/api
```
```bash
docker compose build frontend && docker compose up -d
```

---

## B. Manual / bare-metal

### 1. PostgreSQL
```sql
CREATE USER faya WITH PASSWORD 'strong-password';
CREATE DATABASE faya OWNER faya ENCODING 'UTF8';
```

### 2. Backend (Python 3.12)
```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install --with-deps chromium     # for authorized-browser connectors
cp .env.example .env                        # set FAYA_DATABASE_URL to the postgres URL, secrets, etc.
alembic upgrade head
# Run with ONE worker:
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```
For a service manager (systemd), wrap the uvicorn command; keep `--workers 1`.

`FAYA_DATABASE_URL` for Postgres:
`postgresql+psycopg2://faya:strong-password@127.0.0.1:5432/faya`

### 3. Frontend (Node 20)
```bash
cd frontend
npm ci
echo "NEXT_PUBLIC_API_BASE_URL=https://api.example.com/api" > .env.local
npm run build
npm start            # serves on :3000; or use `output: "standalone"` + a process manager
```

### 4. Reverse proxy + TLS (nginx + Let's Encrypt)
```nginx
# api.example.com -> backend
server {
    listen 443 ssl http2;
    server_name api.example.com;
    ssl_certificate     /etc/letsencrypt/live/api.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/api.example.com/privkey.pem;
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
# app.example.com -> frontend
server {
    listen 443 ssl http2;
    server_name app.example.com;
    ssl_certificate     /etc/letsencrypt/live/app.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/app.example.com/privkey.pem;
    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
Obtain certificates with `certbot --nginx -d api.example.com -d app.example.com`.

---

## Environment variable reference

All backend variables use the `FAYA_` prefix (see `backend/.env.example`). Compose-level
variables (Postgres credentials, published ports, `NEXT_PUBLIC_API_BASE_URL`) are in the root
`.env.example`.

| Variable | Default | Notes |
|---|---|---|
| `FAYA_SECRET_KEY` | *(change me)* | Signs JWTs; derives the encryption key if `FAYA_FERNET_KEY` is empty. |
| `FAYA_FERNET_KEY` | *(empty)* | Explicit credential-encryption key. **Changing it later makes stored credentials undecryptable.** |
| `FAYA_DATABASE_URL` | SQLite | Use `postgresql+psycopg2://...` in production. |
| `FAYA_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed origins. |
| `FAYA_PUBLIC_BASE_URL` | `http://localhost:3000` | Used in notification deep-links. |
| `FAYA_SCHEDULER_ENABLED` | `true` | Set `false` on API-only workers. |
| `FAYA_DAILY_RUN_HOUR/MINUTE` | `8:00` | Local daily-run time in `FAYA_TIMEZONE`. |
| `FAYA_TIMEZONE` | `Asia/Tehran` | Scheduler timezone. |
| `FAYA_UVICORN_WORKERS` | `1` | **Must be 1** while the scheduler is enabled. |
| `FAYA_PLAYWRIGHT_HEADLESS` | `true` | Keep `true` on servers. |
| `FAYA_DAILY_AI_COST_LIMIT` / `FAYA_MONTHLY_AI_COST_LIMIT` | `20` / `400` | USD spend guards. |
| `FAYA_SMTP_*` | *(empty)* | Optional email notifications. |
| `FAYA_BOOTSTRAP_ADMIN_*` | `admin` / *(no default)* | Used only on first seed. An empty password makes the seed generate a one-time password in `backend/data/bootstrap_admin_credentials.txt` (gitignored). Log in and rotate it immediately. |

Runtime integration credentials (marketplace accounts, Telegram, AI provider keys, bot token)
are entered through the **admin panel** and stored encrypted — see
[INTEGRATIONS.md](INTEGRATIONS.md). They are **not** environment variables.

---

## First-run checklist

1. Log in at the dashboard with the bootstrap admin.
2. **Change the admin password** (`/auth/users/{id}` or the UI).
3. Admin → AI Providers: add at least one API key and enable task models.
4. Admin → Settings: set scoring weights (defaults are fine), daily-run time, and optionally the
   Telegram bot.
5. Sources: connect/verify accounts for the marketplaces you use; run **Test** then
   **Acceptance**.
6. Review the default automation policy (Mode A). Only enable auto-submission after a manually
   approved live test.

## Upgrades

```bash
git pull
docker compose build            # or: pip install -r requirements.txt (manual)
docker compose up -d            # entrypoint re-runs `alembic upgrade head`
```
For manual deployments run `alembic upgrade head` after pulling, then restart the services.
Always back up first — see [BACKUP_RESTORE.md](BACKUP_RESTORE.md).

## Production hardening

- Use strong, unique `FAYA_SECRET_KEY` and `FAYA_FERNET_KEY`; store the Fernet key offline.
- Restrict the PostgreSQL port (not published by default in compose).
- Serve everything over TLS; set `FAYA_CORS_ORIGINS` to your exact domain(s).
- Keep `FAYA_PLAYWRIGHT_HEADLESS=true`; run containers as non-root (frontend already does).
- Rotate the bootstrap admin password and disable unused seeded accounts.
- Monitor `GET /health`, `GET /api/operations/status`, and `GET /api/admin/audit-logs`.
