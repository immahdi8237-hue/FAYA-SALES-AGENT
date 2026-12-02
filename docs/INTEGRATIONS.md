# Integrations That Require Credentials

The platform is **fully built** for every source and service below. Where a credential or
permission is missing, the integration is present and clearly reports *awaiting configuration* —
it never fakes a result. This page lists exactly what you must provide, where to enter it, and
what happens until you do.

> **Security rules that always apply.** Credentials are encrypted at rest with Fernet, decrypted
> only inside a connector call, never returned to the frontend, never written to logs, never sent
> to an AI model, and never committed to Git. Runtime credentials are entered through the
> **admin panel**, not environment variables, so they are stored encrypted in the database.

---

## 1. AI providers (required for analysis & proposals)

**Where:** Admin panel → *مدیریت سیستم* → **AI Providers** (`/api/admin/ai/providers`).
Seeded but disabled until a key is added: `openai`, `deepseek`, `anthropic`, `gemini`, `qwen`,
`minimax`.

| What to provide | Notes |
|---|---|
| API key per provider | Stored encrypted (`has_key` shown, key never returned). |
| Enable + select models per task | Analysis, scoring rationale, proposals, and conversation intent use task-based model selection. |

**Until configured:** opportunities are still collected, deduplicated, and scored by a
transparent **heuristic** (labelled `scored_by = heuristic`), and **no proposals are fabricated**.
Acceptance analysis/proposal gates are recorded as `skipped`, not `failed`.

**Cost guards:** `FAYA_DAILY_AI_COST_LIMIT` and `FAYA_MONTHLY_AI_COST_LIMIT` (env) cap spend.

---

## 2. Freelance marketplaces (Ponisha · Karlancer · ParsCoders)

**Where:** Sources page → *اتصال حساب‌ها* (`POST /api/sources/{id}/accounts`), then
`POST /api/sources/accounts/{id}/verify`.

| Source | Discovery | Account needed for | Credentials |
|---|---|---|---|
| **Ponisha** (پونیشا) | Public — works without an account | Submitting proposals, reading replies | Platform username + password (authorized browser session) |
| **Karlancer** (کارلنسر) | Public JSON API + browser fallback | Submitting proposals | Platform username + password |
| **ParsCoders** (پارس‌کدرز) | Public HTML | Submitting proposals | Platform username + password |

**Important:** these are **authorized-browser** integrations using Playwright. They log in with
*your own* account, respect each platform's rate limits, and **never bypass CAPTCHA or 2FA**. If a
login needs manual verification, the connector raises `AuthRequiredError`, the source is paused,
and admins are notified.

**Until an account is verified:** discovery/search still runs; submission is unavailable and
`submit_proposal` stays **unverified**, so no automated submission can occur.

---

## 3. Telegram — source connector (MTProto)

**Where:** Sources → Telegram → *اتصال حساب‌ها*.

| What to provide | Notes |
|---|---|
| `api_id`, `api_hash` | From <https://my.telegram.org> (API development tools). |
| Phone number / account | For the authorized user session. |
| `session_string` (optional) | To reuse an existing Telethon session. |
| **`telethon` library** | MTProto support requires `pip install telethon`. It is intentionally **not** in `requirements.txt`; the connector reports this clearly if missing. |

**Until configured:** Telegram search raises a clear "not configured" error. Only **public**
channels/groups are read; no unsolicited mass messaging is performed. First login (SMS code /
2FA) must be completed manually through the account panel — it is never automated around.

---

## 4. Telegram — notification bot (outbound alerts)

**Where:** Admin panel → **Settings → Telegram Bot** (`PUT /api/admin/settings/telegram-bot`).

| What to provide | Notes |
|---|---|
| Bot token | From @BotFather. Stored **encrypted** as `bot_token_enc`. |
| Default `chat_id` | Where operational notifications are sent. |

**Until configured:** in-app notifications still work; the Telegram channel is simply not
dispatched. Email/Telegram are opt-in per the notification preferences.

---

## 5. SMTP (email notifications) — optional

**Where:** environment variables (`FAYA_SMTP_*`) or admin settings.

| Variable | Purpose |
|---|---|
| `FAYA_SMTP_HOST`, `FAYA_SMTP_PORT` | Mail server. |
| `FAYA_SMTP_USER`, `FAYA_SMTP_PASSWORD` | Credentials. |
| `FAYA_SMTP_FROM`, `FAYA_SMTP_TLS` | Sender + transport security. |

**Until configured:** email is disabled; in-app (and Telegram, if set) notifications continue.

---

## 6. LinkedIn — compliance-gated, manual only

**Where:** `POST /api/sources/manual-lead`.

LinkedIn restricts automation. There are **no automation credentials** to provide. Leads are
ingested manually/semi-manually by an operator (paste URL + title + description). Any future
automated integration requires an explicit compliance review and, ideally, an official API
agreement. The connector does not attempt to scrape or bypass LinkedIn protections.

---

## 7. Public read-only sources — no credentials

| Source | What to configure | Where |
|---|---|---|
| `rss_generic` | Feed URLs | Source `config` (admin panel) |
| `website_generic` | Listing/tender page URLs + selectors | Source `config` (admin panel) |

These read **public** pages only. `website_generic` checks **robots.txt** and honors rate limits
before fetching.

---

## Summary checklist

- [ ] Add at least one **AI provider** key and enable task models → unlocks analysis + proposals.
- [ ] Verify a **Ponisha/Karlancer/ParsCoders** account → unlocks proposal submission (after an
      approved manual test).
- [ ] (Optional) Provide **Telegram api_id/api_hash** and install `telethon` → unlocks Telegram search.
- [ ] (Optional) Set the **Telegram bot token + chat_id** → outbound alerts.
- [ ] (Optional) Set **SMTP** → email alerts.
- [ ] Set strong **`FAYA_SECRET_KEY`** (and ideally **`FAYA_FERNET_KEY`**) before storing any
      credentials — changing `FERNET_KEY` later makes stored credentials undecryptable.
- [ ] Change the **bootstrap admin password** after first login.
