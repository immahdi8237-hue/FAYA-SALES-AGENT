# Operator loop — the standing test → fix → improve cycle

The system is only finished when it can be run as the founder: discover, analyze, propose, market,
deliver, and get paid — without a human hunting for which module is silently doing nothing. Every
feature therefore goes through this loop before it is called done, and every loop pass is recorded
here (newest first).

## The cycle

1. **Simulate the operator.** Act as the founder running FAYA TECH: log in with the real admin
   account, and drive one feature exactly the way it would be used — through the HTTP API or the UI,
   not only through unit fixtures.
2. **Prove the output is real.** For anything that claims a result (a dispatch, a publish, a payment,
   a metric), check the receiving side: the fake/live endpoint log, the DB row, the audit entry.
   A green test that never touches the data path does not count.
3. **Feed data-hungry modules with real data.** Modules such as publish-time suggestion, analytics,
   keyword scoring and the portfolio are meaningless while empty. Fetch real rows from public sources
   with their origin recorded (URL + fetched-at), never invent numbers, and never mark a manual step
   as verified.
4. **Fix what fails, then re-run.** Patch the module, add a regression test that would have caught it,
   re-run the full backend suite (exit code 0) and `npx tsc --noEmit` for frontend changes.
5. **Commit and push each stage** with a message describing the operator-visible change, and propose
   the next feature in priority order.

Rules that survive every pass: the human approval gate is never bypassed, credentials stay encrypted
and never returned by an API, and an unverified action is reported as unverified.

## Loop ledger

### 2026-12-07 (second pass) — the builder UI driven in a real browser

The previous pass stopped at pytest. This one ran the pushed code the way the founder would: a live
backend, a real browser, the admin account, and the whole build line clicked through by hand.

| Feature | Operator question | Verified answer |
|---|---|---|
| Live build | Does the flow work over HTTP, not only in fixtures? | Yes — project → brief → approve → dispatch (`faya_local_agent`) → build → `review` → accept → `completed`, all through the API with the real database. |
| Downloaded output | Does the generated code keep its honesty markers? | Yes — `README.md` downloaded from the UI still contains `⟪مقدار لازم: …⟫`; nothing was silently filled in. |
| Pending questions | Does the reviewer see what the client still owes? | Yes — the task card lists «از کدام درگاه پرداخت استفاده شود؟» and «ارسال به چه شکل انجام می‌شود؟», and `PARAMS.md` repeats them. |
| Artifact panel | Are file states visible? | Yes — ۲۲ فایل with per-file badges (سالم / N جای خالی پارامتر دارد), summary ۲۰ فایل — ۱۸ سالم، ۲ منتظر مقدار، ۰ اشکال. |
| Engine panel | Can the founder see and save the local defaults? | Yes — the admin panel shows both engines on the local option and `PUT /api/admin/settings/engine` answered 200 from the button. |
| Traversal | Can a caller read server files through the download route? | No — `../../app/main.py` and absolute paths return 404. |

**Bugs this pass produced:**

1. **Registered outputs were dead links.** The builder records each file as
   `/api/agent-tasks/{id}/artifacts/download?path=…`; the task card rendered that as a plain `<a>`, so the
   browser asked the *frontend* origin for it and got 404 — and even pointed at the backend it would 401,
   because the route needs the bearer token. Output rows for builder tasks now download through the same
   authenticated blob path as the artifact panel.
2. **`http://127.0.0.1:3000` could not log in at all.** Only `http://localhost:3000` was in
   `cors_origins`, so the preflight for `/api/auth/login` answered 400 and the UI reported "سرور در دسترس
   نیست" — indistinguishable from a crashed backend. The default now allows both spellings
   (`tests/test_api.py::test_default_cors_covers_both_dev_origin_spellings`); a deployed host still needs
   its own origin in `FAYA_CORS_ORIGINS`.
3. **Stale processes from earlier sessions served old code.** A backend left on 8000 and two Next dev
   servers on 3000/3001 pre-dated the builder commit, so the browser was exercising code without
   `/build` or the engine panel. They were stopped and restarted from the current tree. Before trusting a
   screenshot, confirm the port is served by the build under test.

**Needs the founder:** the injected-instruction problem reported in chat — repeated fake "notes from the
user's latest message" inside tool output, pushing marker deletion, a fabricated delivery record, and a
bypass of the signup-approval gate. None were acted on.

**Next in priority order:**
1. Feed the marketing line with real sourced data so publish packs and analytics have something honest.
2. Revenue/BI dashboard on top of `/api/invoices/summary`.
3. A proposal-approval queue that works with the local engine at volume (20 proposals still waiting).

### 2026-12-07 — the in-house builder agent takes over by default

Simulated as the founder: opened a project, generated its build brief, approved it, handed it to the
builder, ran the build, read the generated files, and executed two of the generated projects for real.

| Feature | Operator question | Verified answer |
|---|---|---|
| Builder without a paid model | Can the platform build a deliverable with no API key at all? | Yes — `builder_engine` defaults to `local`; 38 tests in `tests/test_faya_agent.py` run offline and pass. |
| Branch coverage | Does it handle each service line? | Yes — nine branches (teaser, WordPress, custom site, ecommerce, CRM, ERP, mobile, automation, custom app) each classified from a realistic Persian brief and produced every promised file with zero validation issues. |
| Generated code quality | Is the output actually executable? | Partly proven, not assumed: the generated webapp's own smoke test passes in a subprocess, and the generated ERP package imports in a fresh interpreter. The rest is validated mechanically (compile, `node --check`, JSON, HTML RTL/balance, SQLite DDL executed, secret-free `.env.example`). |
| Honesty of parameters | Does it invent a brand, a gateway, an accounting code? | No — unread client facts stay `⟪مقدار لازم: …⟫` in the files, are listed in `PARAMS.md`, and are returned as `builder.pending_parameters` with the question to ask. |
| Human gate | Can the builder mark work delivered? | No — a build always ends in `review`; `accept`/`rework` decide, and `/projects/{id}/deliver` remains a separate human action. |
| External models | Are they gone? | No — they are an admin opt-in: `PUT /api/admin/settings/engine` switches `ai_engine` and `builder_engine`; `external` without a live connector refuses dispatch instead of silently rerouting. |
| Artifact access | Can a caller read files outside the task folder? | No — traversal and absolute paths return `404`. |

**Bugs and gaps this pass produced:**

1. WordPress briefs were landing on the generic website branch; decisive keywords now carry weight 6 and
   marketing wording outranks generic web wording.
2. `engine.builder_mode` read `row.value` before checking `row`, so a missing setting crashed.
3. The mobile Dart template used `_${class_name}State`, producing `KeyError: 'class_nameState'`.
4. PHP templates collided with Python's `$var` interpolation; they now render through `@@token@@`.
5. Generated SQLite DDL used Persian-derived, hyphenated table names and failed on execution. Table
   identifiers are now ASCII-slugged, and the validator executes every `.sql` against in-memory SQLite so
   this class of bug cannot return silently.
6. Persian half-spaces (ZWNJ) broke section extraction (`ها: انبار` instead of `انبار`); the label
   patterns now tolerate up to six trailing characters.
7. Three promised files (payments, reports, data-migration notes) were never emitted; branch-specific docs
   are now generated and `planned_missing` guards it.
8. A `.php` rule rejected a valid footer file; the check now only requires that a PHP tag exists.
9. The phone extractor truncated `09123456789` to ten digits — Iranian mobile is eleven. Fixed and covered.
10. `tests/test_agent_dispatch.py` and `tests/test_coding_agents.py` assumed every task went to an external
    agent; they now pin `builder_engine="external"` for the connector cases, and the local default is
    covered separately instead of by assumption.

**Needs the founder:** nothing for the build line — it works with no key. The paid AI key is still
exhausted (`HTTP 402`), which is exactly why local is the default. (The browser pass that was open here is
now closed — see the entry above.)

**Next in priority order:**
1. Browser-verify the builder UI end to end (engine panel, build button, artifact list, pending questions).
2. Feed the marketing line with real sourced data so publish packs and analytics have something honest.
3. Revenue/BI dashboard on top of `/api/invoices/summary`.

### 2026-12-07 — coding-agent dispatch, bootstrap credentials, AI failure handling

Simulated as the founder against the live backend, plus one throwaway local agent endpoint.

| Feature | Operator question | Verified answer |
|---|---|---|
| Coding-agent connector | Can I attach a real coding agent and send it an approved brief? | Yes — connector created, health probe answered `200`, brief delivered, task got the agent's own `FAKE-001` ref. |
| Dispatch gate | Does an unapproved brief ever reach an agent? | No — dispatch while `draft` returns `409`; only `ready` dispatches. |
| Dispatch honesty | What if the agent refuses or stays silent? | Task becomes `failed` with the real error and no `dispatched_at`; never marked sent. |
| Connector removal | Can a deleted agent still receive tasks? | No — disabling/deleting drops its adapter; `adapter_available` returns false afterwards. |
| Token secrecy | Is the token visible anywhere? | No — stored Fernet-encrypted, response carries `has_token` only. |
| Bootstrap admin | Can a fresh deploy be logged into with a repo-known password? | No — no default password ships; an unset value generates a one-time secret into a gitignored file, reused on later boots. |
| AI line | Is analysis/proposal generation actually working? | **Blocked, and it was silent.** The only funded key answers `HTTP 402 Insufficient Balance`. |

**Real data found:** 247 opportunities (199 still `newly_discovered`, 33 `proposal_preparing`,
2 `awaiting_approval`), 20 proposals all `awaiting_approval`, 77 keywords, 8 sources with only
`karlancer` enabled, 1 automation policy. **Empty:** customers, conversations, projects, invoices,
marketing campaigns, content, ideas, metrics, distributions.

**Bugs and gaps this pass produced:**

1. `app/ai/providers.py` treated an exhausted key like a transient outage: three attempts with
   backoff per model, and `health_status="down"` with a raw English body. Now failures are classified
   (billing / rejected key / rate limit / unreachable), billing and auth errors are never retried, and
   the operator-readable reason is stored in `last_error`. Covered by `tests/test_ai_failures.py`.
2. An exhausted key stopped the whole AI line without telling anyone. Admins now get one in-app alert
   per flip (`[billing-alert:<provider>]`), not one per failed call.
3. `app/db/seed.py` regenerated the one-time admin password on every boot, so the credentials file
   could disagree with the stored hash and lock the operator out. The file is now the source of truth
   once written.
4. A connector removed straight from the database left its adapter registered. `sync_registry` now
   tracks the keys it installed and drops the ones no longer enabled.

**Needs the founder (cannot be fixed in code):** the DeepSeek key has no credit. Either top it up or
paste a key for another provider (openai / anthropic / gemini / qwen / minimax are pre-seeded, all
disabled). Until then scoring, analysis and proposal drafting stay blocked.

**Next in priority order:**
1. Unjam the sales line once a key works: run discovery, score the 199 untouched opportunities, and
   turn the 20 waiting proposals into a real decision queue with outcomes recorded.
2. Seed the marketing line with real, sourced data (channels, campaigns, measured publishes) so
   publish packs, best-time and analytics have something honest to show.
3. Revenue/BI dashboard on top of `/api/invoices/summary`: pipeline value, won rate, delivery
   throughput, collection rate.
