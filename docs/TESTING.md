# Testing Documentation

The backend has an automated **pytest** suite of **128 tests** covering the safety-critical logic:
Persian normalization, credential security, deduplication, scoring, submission gates, the CRM
pipeline, keyword matching, the daily-run orchestrator, the HTTP API (auth + RBAC), the outbound
HTTP client factory (proxy-env immunity), the guarded TEST-ONLY proposal path, the customer
conversation pipeline (acceptance gate, honest no-AI escalation, human-takeover invariant),
branding settings (public read, admin-only write, logo-URL XSS hardening), and the generic website
crawler (robots.txt respect, Retry-After-aware retries, conditional GET, depth-limited same-origin
discovery, dedup — all via `httpx.MockTransport`, no network).

## Running the tests

```bash
cd backend
source .venv/Scripts/activate        # Windows Git Bash  (or: source .venv/bin/activate)
pip install -r requirements-dev.txt  # first time only
pytest -q                            # 128 passed
```

Useful variants:
```bash
pytest -q tests/test_submission_gates.py     # one module
pytest -q -k "budget or scoring"             # by keyword
pytest -v                                    # per-test names
```

Tests run against an isolated **SQLite** database in a temp directory; no PostgreSQL, network,
or real credentials are required, and no external platform is contacted.

## Test architecture

- **No `pytest-asyncio`.** Async service functions are exercised through an `arun(coro)` helper
  (`asyncio.run`) defined in `tests/conftest.py`, keeping the suite dependency-light.
- **Environment isolation.** `conftest.py` sets `FAYA_DATABASE_URL` (temp dir),
  `FAYA_SCHEDULER_ENABLED=false`, and `FAYA_SECRET_KEY` **before** importing the app, so no
  scheduler starts and no real secret is used during tests.
- **Per-test DB reset.** A function-scoped `db` fixture drops/recreates all tables and re-seeds,
  giving every test a clean slate.
- **HTTP tests without lifespan.** `test_api.py` constructs `TestClient(app)` **without** the
  context manager, so the app lifespan (init/seed/scheduler) is skipped and the test controls the
  DB via fixtures. An `authed` fixture supplies a valid Bearer token.

## Coverage by module

| Test file | Tests | Focus |
|---|---:|---|
| `test_normalization.py` | 15 | Persian/Arabic digit folding, Jalali date parsing, Persian amount & budget-range parsing (میلیون/میلیارد/هزار), text cleanup. |
| `test_submission_gates.py` | 15 | `can_auto_submit` policy gates, verified-capability requirement, idempotency keys, "confirmed only on platform ack", approval-mode enforcement. |
| `test_api.py` | 12 | Login, `401`/`403` guards, admin-only routes, credential-never-exposed assertions on source/account/provider responses. |
| `test_security.py` | 10 | Password hashing/verify, JWT create/decode, Fernet encrypt/decrypt round-trips, secrets never leak as plaintext. |
| `test_website_crawler.py` | 10 | Generic website crawler via `httpx.MockTransport` (no network): robots.txt `Disallow` honored and surfaced as an error with zero items; 429/503 retried honoring `Retry-After`, exhaustion records an error without fabricating items; conditional GET (`ETag`→`If-None-Match`→`304`) reuses the cached body; depth-limited same-origin discovery; off-origin links never followed; duplicate anchors collapse to one opportunity. |
| `test_keyword_engine.py` | 8 | Include/exclude keyword matching, exclusion wins, profile source scoping, semantic-pass gating. |
| `test_dedup.py` | 7 | URL/dedup hashing, Jaccard similarity, auto-merge (≥0.92) vs candidate (≥0.75), duplicate linking preserves source links. |
| `test_scoring.py` | 7 | Weighted 0–100 scoring (25/20/20/10/10/10/5), classification thresholds, heuristic fallback, AI budget-guard behavior. |
| `test_pipeline.py` | 7 | Stage transitions, won/lost handling, manual duplicate merge, ownership/assignment. |
| `test_karlancer_connector.py` | 6 | Karlancer SSR search scraper: real `/search?query=` endpoint, slug-based project links, boilerplate/button filtering, budget carried in card text for normalization, empty/404 pages yield nothing (no fabrication). |
| `test_daily_run.py` | 5 | End-to-end orchestrator: collect → dedup → match → score → proposal gating; single-flight lock; idempotent re-run (collected=0). |
| `test_test_proposal.py` | 4 | Guarded TEST-ONLY proposal path: labeled `test-template` artifact for `test_adapter` only; real sources get an honest `503` and no fabricated proposal row. |
| `test_http_client.py` | 4 | Outbound HTTP factory is immune to the `NO_PROXY=[::1]` `InvalidURL` crash (sync + async), and honors explicit overrides. |
| `test_conversation_flow.py` | 4 | Conversation acceptance gate verifies `read_replies`/`send_reply` for the synthetic adapter only (never auto-verifies a real platform's send); inbound message escalates honestly with no fabricated reply when AI is unconfigured; human-takeover invariant blocks AI sending and resumes it on release. |
| `test_branding.py` | 14 | Branding settings: public unauthenticated read returns defaults; admin-only write (`403` for non-admin); logo-URL hardening rejects `javascript:`, `data:text/html`, `data:image/svg+xml` and protocol-relative URLs while allowing relative/`data:image/*`/`https`; rejected writes do not persist; empty values resolve back to defaults. |

## What the tests deliberately assert about safety

- **No fabrication offline.** With no AI provider configured, scoring falls back to a heuristic
  (`scored_by = "heuristic"`) and **no proposal content is invented**; the acceptance analysis /
  proposal gates are recorded as `skipped`, not `failed`.
- **Credentials never leak.** API responses for accounts and AI providers are asserted to contain
  neither the plaintext credential nor the ciphertext; providers expose only `has_key`.
- **No unverified live actions.** Auto-submission requires the source's `submit_proposal`
  capability to be **verified** and the proposal **approved**; idempotency prevents duplicates.

## Frontend

The frontend is validated with a production build:
```bash
cd frontend && npm ci && npm run build
```
The build must complete with no TypeScript/ESLint errors. See
[TROUBLESHOOTING.md](TROUBLESHOOTING.md) for common build issues.

## CI suggestion

A minimal pipeline:
```yaml
# .github/workflows/ci.yml (example)
jobs:
  backend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r requirements-dev.txt
        working-directory: backend
      - run: pytest -q
        working-directory: backend
  frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: "20" }
      - run: npm ci && npm run build
        working-directory: frontend
```
