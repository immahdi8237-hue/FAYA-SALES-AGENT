# API Documentation

Base URL: `http://<host>:8000/api` · Interactive docs (Swagger UI): `/api/docs` ·
OpenAPI schema: `/api/openapi.json` · Health: `GET /health` (no auth).

The schema snapshot is regenerable:
`python -c "import json,app.main as m; open('openapi.json','w',encoding='utf-8').write(json.dumps(m.app.openapi(),ensure_ascii=False,indent=2))"`

---

## Authentication

All `/api/*` endpoints except `POST /api/auth/login` require a Bearer token.

Log in with the admin credentials from your own `.env` (`FAYA_BOOTSTRAP_ADMIN_*`). This repository ships no default password: if the value is left empty, the first seed generates a one-time password into `backend/data/bootstrap_admin_credentials.txt` (gitignored) and you rotate it after signing in.

```bash
# 1. Log in
curl -s -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d "{\"username\":\"$FAYA_ADMIN_USER\",\"password\":\"$FAYA_ADMIN_PASS\"}" 
# -> {"access_token":"<jwt>","token_type":"bearer","user":{...}}

# 2. Call the API
curl -s http://localhost:8000/api/opportunities \
  -H "Authorization: Bearer <jwt>"
```

Tokens are JWT (HS256) signed with `FAYA_SECRET_KEY`, expiring after
`FAYA_JWT_EXPIRE_MINUTES` (default 720 = 12h). Passwords are hashed with PBKDF2-HMAC-SHA256.

## Roles & permissions (RBAC)

| Role | Scope |
|---|---|
| `admin` | Everything (`*`). Only admins manage users, sources, AI providers, policies, and settings. |
| `sales_manager` | Opportunities, conversations, pipeline, campaigns, reports, assignments; approve proposals; trigger submissions and the daily run. |
| `employee` | Opportunities, conversations, pipeline, sources (read), reports; trigger daily run. |
| `technical_reviewer` | Read opportunities/conversations/reports; review proposals. |
| `readonly` | Read-only across opportunities, conversations, sources, reports. |

Endpoints enforce roles either via `require_admin` or an explicit role check; unauthorized calls
return `401` (no/invalid token) or `403` (insufficient role).

## Conventions

- **Errors** return a Persian `detail` message, e.g. `{"detail":"منبع یافت نشد"}`.
- **Timestamps** are ISO-8601 (UTC where tz-aware).
- **Credentials are never returned.** Account objects expose only masked hints and status; AI
  providers expose a boolean `has_key`, never the key or ciphertext.
- **List endpoints** support `limit`/`offset` where noted.

---

## Endpoints (192 operations, counted from the OpenAPI schema)

Counts per group: marketing 56, admin 37, agent-tasks 13, auth 10, opportunities 10, sources 10,
conversations 7, invoices 9, projects 8, pipeline 6, notifications 6, dashboard 5, campaigns 4,
operations 4, reports 2, escalations 2, branding 1, health 1, root 1. The tables below cover the groups
an operator drives day to day; for the full marketing surface, read `/api/openapi.json`.

### auth (5)
| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/login` | Obtain a JWT. |
| GET | `/auth/me` | Current user. |
| GET | `/auth/users` | List users (admin, sales_manager). |
| POST | `/auth/users` | Create user (admin). |
| PATCH | `/auth/users/{user_id}` | Update user/role/password (admin). |

### dashboard & reports (7)
| Method | Path | Purpose |
|---|---|---|
| GET | `/dashboard/stats` | Headline KPIs. |
| GET | `/dashboard/funnel` | Pipeline funnel counts. |
| GET | `/dashboard/lost-reasons` | Lost-reason breakdown. |
| GET | `/dashboard/source-conversion` | Per-source conversion. |
| GET | `/dashboard/team-performance` | Per-owner performance. |
| GET | `/reports` | List execution reports (daily runs). |
| GET | `/reports/{report_id}` | Report detail. |

### opportunities (10)
| Method | Path | Purpose |
|---|---|---|
| GET | `/opportunities` | List/filter opportunities. |
| GET | `/opportunities/{opp_id}` | Detail (analysis, score, proposals, sources). |
| POST | `/opportunities/{opp_id}/analyze` | (Re)run AI/heuristic analysis. |
| POST | `/opportunities/{opp_id}/generate-proposal` | Draft a proposal (no fabrication offline). |
| POST | `/opportunities/{opp_id}/stage` | Move pipeline stage. |
| POST | `/opportunities/{opp_id}/notes` | Add a note. |
| POST | `/opportunities/{opp_id}/tasks` | Add a task. |
| POST | `/opportunities/merge` | Merge duplicates (keep one canonical). |
| POST | `/opportunities/proposals/{proposal_id}/decision` | Approve/reject a proposal. |
| POST | `/opportunities/proposals/{proposal_id}/submit` | Manual submit (guarded; see below). |

### sources (10)
| Method | Path | Purpose |
|---|---|---|
| GET | `/sources` | List sources + connected accounts (masked). |
| PATCH | `/sources/{source_id}` | Update config/schedule/capabilities (admin). |
| POST | `/sources/{source_id}/test` | **Real** connection test; status reflects the actual result. |
| POST | `/sources/{source_id}/sync` | Manual one-off sync. |
| POST | `/sources/{source_id}/acceptance` | Run staged acceptance (admin). |
| GET | `/sources/{source_id}/acceptance` | Acceptance records. |
| POST | `/sources/{source_id}/accounts` | Add an account (credentials encrypted; admin). |
| POST | `/sources/accounts/{account_id}/verify` | Verify stored credentials really work (admin). |
| POST | `/sources/accounts/{account_id}/revoke` | Revoke + wipe credentials (admin). |
| POST | `/sources/manual-lead` | Manual lead ingestion (e.g. LinkedIn). |

### conversations & escalations (9)
| Method | Path | Purpose |
|---|---|---|
| GET | `/conversations` | List conversations. |
| GET | `/conversations/{conv_id}` | Conversation detail + messages. |
| POST | `/conversations/{conv_id}/messages` | Compose/send a message. |
| POST | `/conversations/{conv_id}/messages/{message_id}/send-draft` | Send an AI-drafted reply (guarded). |
| POST | `/conversations/{conv_id}/assign` | Assign to a user. |
| POST | `/conversations/{conv_id}/takeover` | Human takeover (stops automation). |
| POST | `/conversations/{conv_id}/release` | Release takeover. |
| GET | `/escalations` | List escalations (human-required intents). |
| POST | `/escalations/{esc_id}` | Resolve an escalation. |

### pipeline (6)
| Method | Path | Purpose |
|---|---|---|
| GET | `/pipeline/board` | Kanban board by stage. |
| GET | `/pipeline/stages` | List stages. |
| POST | `/pipeline/stages` | Create stage (admin). |
| DELETE | `/pipeline/stages/{stage_id}` | Delete stage (admin). |
| GET | `/pipeline/assignments` | My assigned opportunities. |
| POST | `/pipeline/opportunities/{opp_id}/owner` | Set owner. |

### campaigns / search profiles (4)
| Method | Path | Purpose |
|---|---|---|
| GET | `/campaigns` | List search profiles (keyword groups). |
| POST | `/campaigns` | Create profile. |
| PUT | `/campaigns/{profile_id}` | Update profile. |
| DELETE | `/campaigns/{profile_id}` | Delete profile. |

### operations (4)
| Method | Path | Purpose |
|---|---|---|
| POST | `/operations/daily-run` | Trigger the 14-step daily run (single-flight; 409 if already running). |
| POST | `/operations/followup-scan` | Trigger the follow-up engine. |
| GET | `/operations/status` | Scheduler jobs + daily-run state. |
| GET | `/operations/jobs` | Background job history. |

### notifications (6)
| Method | Path | Purpose |
|---|---|---|
| GET | `/notifications` | My in-app notifications. |
| GET | `/notifications/unread-count` | Unread count. |
| POST | `/notifications/{notification_id}/read` | Mark one read. |
| POST | `/notifications/read-all` | Mark all read. |
| GET | `/notifications/preferences` | Get channel/urgency preferences. |
| PUT | `/notifications/preferences` | Set preferences. |

### projects & delivery (8)
| Method | Path | Purpose |
|---|---|---|
| GET / POST | `/projects` | List / create a project with agreed scope, deliverables and milestones. |
| POST | `/projects/from-opportunity` | Open a project from a won opportunity. |
| GET / PATCH / DELETE | `/projects/{project_id}` | Read (with tasks/invoices), update, delete. |
| POST | `/projects/{project_id}/advance` | Move to the next stage; requires a completed delivery task. |
| POST | `/projects/{project_id}/deliver` | Record the delivery (mode + note). Marked `verified` only when the client acknowledges; otherwise `operator_reported`. |

### agent tasks & the in-house builder (13)
A project's scope compiles into a build brief (`draft`) → human approval (`ready`) → dispatch → build →
`review` → human accept/rework. See `docs/FAYA_AGENT.md`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/agent-tasks` | List (`project_id`, `status` filters). |
| POST | `/agent-tasks/from-project/{project_id}` | Compile the brief; assigns `faya_local_agent` (default) or the external connector per `builder_engine`. |
| GET | `/agent-tasks/{task_id}` | Task with `adapter_available` and the `builder` block (branch label, pending parameters, artifact count, validation). |
| POST | `/agent-tasks/{task_id}/approve` | The human gate. Does not contact any agent. |
| POST | `/agent-tasks/{task_id}/dispatch` | Local: the builder accepts and writes the plan. External: requires a live adapter, otherwise **501** and the task stays `ready`. |
| POST | `/agent-tasks/{task_id}/build` | Run the in-house builder, validate every file, land the task in `review`. |
| GET | `/agent-tasks/{task_id}/artifacts` | Generated files plus the build manifest. |
| GET | `/agent-tasks/{task_id}/artifacts/download` | Fetch one file (`path` query); anything outside the task folder is **404**. |
| POST | `/agent-tasks/{task_id}/start` · `/submit` | Begin building / record outputs for review (manual delivery path). |
| POST | `/agent-tasks/{task_id}/accept` · `/rework` | Reviewer decisions — the only route to `completed`. |
| POST | `/agent-tasks/{task_id}/cancel` | Cancel a draft/ready task. |

### invoices (9)
| Method | Path | Purpose |
|---|---|---|
| GET / POST | `/invoices` | List / create an invoice for a project (items, tax, discount). |
| GET | `/invoices/summary` | Revenue roll-up: billed, collected, outstanding, overdue. |
| GET / PATCH | `/invoices/{invoice_id}` | Read / edit while unpaid. |
| POST | `/invoices/{invoice_id}/send` | Mark issued and notify the owner. |
| POST | `/invoices/{invoice_id}/payments` | Record a payment (amount, method, reference, date). |
| DELETE | `/invoices/{invoice_id}/payments/{payment_id}` | Remove a payment entry. |
| POST | `/invoices/{invoice_id}/cancel` | Cancel an unpaid invoice. |

### admin (35)
Company profile, services, portfolio, AI providers/models/usage, coding-agent connectors, automation policies, settings
(daily-run, scoring-weights, telegram-bot), audit logs, and acceptance overview. All admin-only.

| Group | Endpoints |
|---|---|
| Company profile | `GET`/`PATCH /admin/company-profile` |
| Services | `GET`/`POST /admin/services`, `PATCH`/`DELETE /admin/services/{service_id}` |
| Portfolio | `GET`/`POST /admin/portfolio`, `PATCH`/`DELETE /admin/portfolio/{item_id}` |
| AI providers | `GET`/`POST /admin/ai/providers`, `PATCH`/`DELETE /admin/ai/providers/{provider_id}`, `POST /admin/ai/providers/health-check` |
| AI models | `GET`/`POST /admin/ai/models`, `PATCH`/`DELETE /admin/ai/models/{model_id}` |
| AI usage | `GET /admin/ai/usage` |
| Coding-agent connectors | `GET /admin/coding-agents`, `POST /admin/coding-agents`, `PATCH`/`DELETE /admin/coding-agents/{connector_id}`, `POST /admin/coding-agents/{connector_id}/check` |
| Automation policies | `GET`/`POST /admin/automation-policies`, `PATCH`/`DELETE /admin/automation-policies/{policy_id}` |
| Settings | `GET /admin/settings`, `PUT /admin/settings/daily-run`, `PUT /admin/settings/scoring-weights`, `PUT /admin/settings/telegram-bot`, `PUT /admin/settings/branding` |
| Engine selection | `PUT /admin/settings/engine` — which engine analyses/proposes/markets (`ai_engine`) and which builder new tasks are assigned to (`builder_engine`: `local` default, `external`, `auto`). External models stay opt-in. |
| Audit logs | `GET /admin/audit-logs` |
| Acceptance | `GET /admin/acceptance` |

### system (2)
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness/readiness (used by Docker HEALTHCHECK). |
| GET | `/` | Service banner. |

---

## Guarded actions (safety-critical)

- **`POST /operations/daily-run`** uses a database lock (`BackgroundJob.lock_key =
  "daily_run_active"`). A second concurrent trigger returns **409** — the run is single-flight.
- **`POST /opportunities/proposals/{id}/submit`** is gated by `can_auto_submit`/approval policy.
  It requires an approved proposal, a source whose `submit_proposal` capability is **verified**,
  and an idempotency key (`{source.key}:{external_ref}`) so a submission is never duplicated. A
  submission is recorded as `confirmed` **only** when the platform acknowledges it.
- **Automation policy defaults to Mode A** (manual approval). Modes B (conditional auto) and C
  (autonomous) must be explicitly enabled by an admin, with `min_score_auto_submit` (default 85)
  and `max_auto_submits_per_day` (default 5) enforced.

- **`POST /agent-tasks/{task_id}/build`** is honest by construction: a task may only be built while it is
  `ready`/`dispatched`/`in_progress`/`review`, the result always lands in **`review`** (never `completed`),
  unresolved client facts stay as `⟪مقدار لازم: …⟫` markers reported through `builder.pending_parameters`,
  and a builder crash sets `failed` with the real error. Delivery to the client is a separate, human
  decision (`/projects/{id}/deliver`).

## Example: end-to-end smoke

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d "{\"username\":\"$FAYA_ADMIN_USER\",\"password\":\"$FAYA_ADMIN_PASS\"}"  | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -s -X POST localhost:8000/api/operations/daily-run -H "Authorization: Bearer $TOKEN"
curl -s "localhost:8000/api/opportunities?limit=5" -H "Authorization: Bearer $TOKEN"
curl -s localhost:8000/api/dashboard/stats -H "Authorization: Bearer $TOKEN"
```
