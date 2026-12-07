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
