# FAYA Agent — the in-house builder (no paid model involved)

`app/faya_agent/` is the builder the platform ships with. It takes an approved build brief and produces
a real, reviewable deliverable: source files, docs, parameter sheet and a delivery note. It runs without
an API key, without a subscription, and without pretending to know anything the client never said.

## Why it is not a language model

A hosted model cannot be trusted with a client's business facts: it fills gaps with plausible inventions.
The builder instead composes three things that are all inspectable:

1. **A catalog** (`catalog.py`) — for each of the nine service branches FAYA sells, the parameters a
   build needs, the files it promises, and the human gates that must be cleared before delivery.
2. **An extractor** (`requirements.py`) — deterministic Persian text analysis of the brief: brand,
   contact, colour, duration, budget, domain, pages, modules, pipeline stages, flows, platforms.
3. **Blueprints** (`blueprints/`) — template renderers that emit the actual project (Python/FastAPI
   apps, WordPress themes, Flutter + PWA apps, Telegram bots, teaser packages, plus shared docs).

`engine.py` glues them together: `plan()` → `build()` → validate → write to disk → park the task in
`review`.

## Branches

| Branch key | Covers | What it emits |
|---|---|---|
| `teaser` | تیزر، موشن، بنر، کمپین | HTML/CSS/JS animation, script, storyboard, SRT captions, render guide |
| `wordpress` | سایت وردپرسی | Custom theme (PHP), mu-plugin, page content, install guide |
| `custom_site` | وب‌سایت اختصاصی | FastAPI app, RTL static front, SQL schema, seed, smoke test, runbook |
| `ecommerce` | فروشگاه اینترنتی | The webapp plus cart/checkout module and payment notes |
| `crm` | سیستم CRM | The webapp plus a sales-pipeline module and report notes |
| `erp` | سیستم ERP / مالی | The webapp plus module registry and approval-chain module, migration notes |
| `mobile_app` | اپلیکیشن موبایل | Flutter project (per-screen Dart) plus a working PWA fallback |
| `automation` | ربات و اتوماسیون | Bot package, flows, store, Dockerfile, compose, deploy/privacy docs |
| `custom_app` | نرم‌افزار اختصاصی | The generic webapp shape |

Classification is weighted: a decisive word (`وردپرس`, `crm`, `erp`, `تیزر`, `اپلیکیشن`, `فروشگاه`, …)
outranks several generic mentions, and an explicit service name from the sales catalog adds weight.
Ties break in a fixed priority order, so the same brief always produces the same branch.

## The honesty rule

A value is only written into the deliverable when it came from the project record, the brief, or a
declared **technical default** in the catalog (`20` seconds for a teaser, `تومان` as currency display,
`بله` for an admin panel). Everything else:

* becomes `⟪مقدار لازم: <label>⟫` inside the generated files,
* is listed in `PARAMS.md` with the question to ask the client,
* and is returned by the API as `builder.pending_parameters`.

The builder therefore never invents a brand name, a payment gateway, an accounting code range, a price,
or a claim about the client's business. `DELIVERY.md` lists the review gates a human must clear, and the
task always stops at `review` — the accept/rework endpoints are the only way to `completed`.

## Validation before anything is called done

`validator.py` classifies every emitted file as `ok`, `needs_input` (only parameter markers outstanding)
or `issue`:

* `.py` is compiled; `.js` runs through `node --check` when a toolchain exists; `.json` is parsed;
* `.html` must declare `<!doctype html>`, `lang="fa"`, `dir="rtl"` and have balanced tags;
* `.sql` is executed against an in-memory SQLite, which catches non-ASCII or hyphenated identifiers;
* `.env.example` must not carry a secret value; `.dart/.php/.css` are brace-balanced; `.php` must contain
  a PHP tag; `.yaml` must not use tabs;
* file paths are checked for traversal, and every path the plan promised must exist.

`tests/test_faya_agent.py` is the permanent eval loop: one real sample brief per branch, asserting the
branch is chosen correctly, no file has an issue, nothing promised is missing, and the two heaviest
branches actually execute (the generated webapp runs its own smoke test; the generated ERP package
imports in a fresh interpreter).

## Where the files go

`data/deliverables/<task-code>/` — gitignored. Per task: `PLAN.md`, `manifest.json` (branch, parameters,
pending questions, validation report, timestamps) and the deliverable itself.

## Engine selection (admin panel)

* `builder_engine` — `local` (default), `external`, or `auto`. `local` assigns every new task to
  `faya_agent.engine.AGENT_KIND` (`faya_local_agent`). `external` assigns it to the connector key
  (`mcp_coding_agent`) even while that connector is still being configured, so dispatch refuses with a
  clear message instead of quietly rerouting work. `auto` prefers the connector when it is usable.
* `ai_engine` — `local` / `ai` / `auto` for the analysis, proposal and marketing line (see
  `app/ai/engine_mode.py`).

Both are set through `PUT /api/admin/settings/engine`, are shown in `GET /api/admin/settings` under
`engine`, and are auditable as `engine_updated`. External models and coding agents are therefore
extensions: switching to them is a deliberate admin action, never a silent dependency.

## Flow through the API

1. `POST /api/agent-tasks/from-project/{id}` — brief + payload, `agent_kind` chosen by `builder_engine`.
2. `POST /api/agent-tasks/{id}/approve` — the human gate; nothing contacts any agent.
3. `POST /api/agent-tasks/{id}/dispatch` — for a local task the builder accepts the brief and writes
   `PLAN.md` + `manifest.json` (the ref is `FAYA-PLAN-<code>`); for an external task the payload goes to
   the registered adapter, and without one dispatch is refused.
4. `POST /api/agent-tasks/{id}/build` — generate, validate, write files, set `review`, record
   `agent_task_built` in the audit log, and notify the sales managers.
5. `GET /api/agent-tasks/{id}/artifacts` and `…/artifacts/download?path=…` — list and fetch output files;
   a path outside the task folder returns `404`.
6. `accept` / `rework` — the human decides. A crash during build marks the task `failed` with the real
   error; it is never reported as success.
