# Connector Implementation Matrix

Every external source is integrated through the reusable **`BaseConnector`** framework
(`backend/app/connectors/base.py`). A new source is added by writing one connector module and
registering it in `backend/app/connectors/registry.py` — the AI engine, scoring, dedup, and
pipeline never change (spec §5).

## Framework guarantees

- **Capability flags are declared, not assumed.** Each `Source` row carries a `capabilities`
  dict (what the platform *can* do) and a separate `verified_capabilities` dict (what has
  *actually passed* an acceptance gate). Auto-submission checks `verified_capabilities`, so an
  unverified capability can never trigger a live action.
- **Rate limiting is enforced by the framework** (`RateLimiter`, per-source
  `rate_limit_per_minute`), not left to each connector.
- **No security bypass.** When a platform needs MFA/CAPTCHA/manual verification, the connector
  raises `AuthRequiredError`; the orchestrator pauses the source and notifies admins. Nothing
  attempts to defeat access controls.
- **Credentials are decrypted only inside a connector call**, never logged, never sent to an AI
  model, never returned to the frontend.

## Capability keys

`search_opportunities · read_details · read_public_customer · authenticate_account ·
submit_proposal · read_proposal_status · read_replies · send_reply · monitor_updates ·
scheduled_execution`

## Matrix

Legend — **D** = declared in seed data · **I** = connector method implemented ·
**V** = becomes verified only after a passing acceptance test with real credentials.

| Source (key) | نام فارسی | Integration kind | Account needed | search | read_details | submit_proposal | read_replies / send_reply | Notes |
|---|---|---|---|---|---|---|---|---|
| `ponisha` | پونیشا | authorized_browser | For submission | D·I | D·I | D·I | read: D·I / send: D | Public discovery; Playwright session for authenticated actions. |
| `karlancer` | کارلنسر | authorized_browser | For submission | D·I (API + browser fallback) | D | D·I | D | Tries a JSON search API first, falls back to authorized browser. |
| `parscoders` | پارس‌کدرز | authorized_browser | For submission | D·I | D·I | D·I | send: **off** in seed | Messaging intentionally limited; auto-reply stays disabled until a test is approved. |
| `linkedin` | لینکدین | partial (manual/semi-manual) | No automation | D (returns none) | — | — | — | LinkedIn restricts automation. Ingest leads manually via `POST /api/sources/manual-lead`. |
| `telegram` | تلگرام | official_api | **Yes** (api_id/api_hash) | D·I | D | — | — | Public channels/groups only, via MTProto. No unsolicited mass messaging. |
| `rss_generic` | فیدهای RSS عمومی | public_readonly | No | D·I | D·I | — | — | Read public RSS/Atom feeds; add feed URLs in the source `config`. |
| `website_generic` | خزنده وب‌سایت (مناقصات/آگهی‌ها) | public_readonly | No | D·I | D·I | — | — | Bounded, polite crawler of public listing/tender boards: depth-limited same-origin discovery + pagination, **respects robots.txt (Disallow + Crawl-delay)** and per-host rate limits, `Retry-After`-aware backoff on 429/5xx, conditional GET (ETag/Last-Modified). Verified live against ParsCoders public skill boards. |
| `test_adapter` | آداپتر تست (فقط تست) | test_only | No | D·I | D·I | D·I | D·I / D·I | **Internal only.** Validates the framework and acceptance pipeline without touching real platforms. Produces no real production data. |

### Implemented connector methods (source of truth)

| Connector | test_connection | search | read_details | submit_proposal | read_conversations | send_reply |
|---|:--:|:--:|:--:|:--:|:--:|:--:|
| ponisha | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| karlancer | ✓ | ✓ | — | ✓ | — | — |
| parscoders | ✓ | ✓ | ✓ | ✓ | — | — |
| linkedin | ✓ | (manual) | — | — | — | — |
| telegram | ✓ | ✓ | — | — | — | — |
| rss_generic | ✓ | ✓ | — | — | — | — |
| website_generic | ✓ | ✓ | — | — | — | — |
| test_adapter | ✓ | ✓ | — | ✓ | ✓ | ✓ |

Methods that are declared as capabilities but not yet implemented in a connector fall back to the
`BaseConnector` behaviour, which raises `CapabilityNotSupportedError`. This is deliberate: the
system never pretends an action succeeded.

## Acceptance gates

`POST /api/sources/{id}/acceptance` runs a real, staged validation and records the outcome in
`ConnectorAcceptance`. Gates: **connection → search → normalization → dedup → scoring →
error_handling**, plus an **authenticate_account** gate and a **proposal** gate.

- A source only advances to `tested` / `operational` when the real gates pass.
- If no AI provider is configured, the analysis/proposal gates are recorded as `skipped`
  (not `failed`), so a working connector is not falsely marked as errored.
- `submit_proposal` and `read_replies` remain **unverified** until a manually approved live test
  is performed. Auto-submission is therefore impossible out of the box — exactly as required.

---

## Coding-agent connectors (outbound dispatch)

Different from source connectors: these *send* an approved build brief out instead of pulling
opportunities in. Rows live in `coding_agents`; the admin panel manages them and the token is
Fernet-encrypted (`encrypted_token`, never returned by any endpoint).

| Field | Meaning |
|---|---|
| `agent_key` | Adapter id an `AgentTask.agent_kind` names — this is how dispatch finds the connector. |
| `base_url` + `dispatch_path` | `POST` target for a brief. Query strings in `base_url` are stripped. |
| `health_path` | `GET` target for the connectivity probe (`/health` by default). |
| `timeout_seconds` | Clamped to 3–300 by the API. |
| `is_enabled` | Only enabled, URL-valid, token-having connectors install an adapter. |

Request body sent to the agent:

```json
{"code": "PRJ-0001", "title": "...", "brief": "# markdown brief", "payload": { "project_id": 1 }}
```

The agent must answer 2xx with a JSON object containing one of `ref`, `id`, `task_id`, `taskId`,
`job_id`. That value becomes `AgentTask.result_ref`. Anything else — non-2xx, no id, connection
failure — raises `ConnectorError`, so the task is recorded `failed` with the real error and never
marked dispatched. The human approval gate is untouched: a draft task cannot be dispatched, and an
enabled connector cannot bypass approval.
## How to add a new source

1. Create `backend/app/connectors/<key>.py` subclassing `BaseConnector`; set `key`, `name`,
   `name_fa`, `integration_kind`, `requires_account`; implement the methods you support.
2. Register the class in `backend/app/connectors/registry.py`.
3. Add a seed entry (or create the `Source` row via the admin panel) with `capabilities`,
   `schedule_minutes`, `max_items_per_cycle`, `rate_limit_per_minute`, and `compliance_notes`.
4. Generate/apply a migration if you add columns, then run acceptance to verify capabilities.

No changes to scoring, dedup, proposals, conversations, or the pipeline are required.
