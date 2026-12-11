# Clinic Assistant: Telegram bot + Mini App for medical-center bookings

A Telegram bot for a private clinic. Patients book a doctor in a Mini App in about a minute and ask questions to an AI assistant. Every booking is reported to Meta Ads, Odoo CRM and n8n, and a marketing dashboard shows the conversion funnel by ad campaign.

Unofficial prototype for VIVAMED CENTER (Tashkent). Services, prices and contacts come from the public site vivamed.uz; doctors are listed by role, schedules are demo values, and bookings are not sent to the clinic.

| Mini App | Marketing dashboard |
| --- | --- |
| <img src="docs/miniapp.png" width="300"> | <img src="docs/dashboard.png" width="560"> |

## What it does

**For patients (Telegram)**
- `/start` greets the patient, asks for a language (Uzbek, Russian, English) and the phone number through Telegram's contact button, then shows a main menu: book, services and prices, departments, my appointments, address and contacts (with a map pin), ask the AI, change language.
- Booking works **right in the chat** with inline buttons (service → doctor → day → time → confirm), so it needs no HTTPS; with an HTTPS address the same flow also opens as a **Mini App**.
- Free slots come from each doctor's working days and hours in clinic time (Asia/Tashkent). A database constraint makes double-booking impossible, even when two people tap the same slot at once.
- Any text message goes to an **AI assistant** (Claude, or a self-hosted model) that answers from the clinic's knowledge base (hours, prices, preparation for tests). It does not diagnose, sends urgent symptoms to 103, and never makes up facts.
- A confirmation after booking; `/mybookings` lists upcoming visits, each with a cancel button (a cancelled slot becomes free again, and staff get an alert).

**For the clinic**
- **Meta Pixel + Conversions API**: the Mini App fires `PageView`, `ViewContent` and `Schedule` in the browser, and the server sends the same `Schedule` event with hashed phone and name. Both use one `event_id`, so Meta counts each booking once and still receives it when the Pixel is blocked.
- **Google Tag Manager**: every funnel step is pushed to `dataLayer`.
- **Odoo CRM**: each booking becomes a `crm.lead` with the doctor, time and campaign source.
- **n8n / Make / Zapier**: an HMAC-signed `booking.created` webhook. An example n8n workflow is in [`n8n/`](n8n/booking-workflow.json).
- **Staff alert**: new bookings go to an admin Telegram group.
- **Marketing dashboard** (`/admin`): funnel *bot start → Mini App → service → time → booking* with step-to-step conversion, a table by campaign source (from deep links such as `t.me/<bot>?start=ig_story`), recent bookings, and a log of every integration call with its result.

## Architecture

```mermaid
flowchart LR
  P[Patient in Telegram] -->|messages| TG[Telegram Bot API]
  TG -->|webhook| APP
  P -->|Mini App + signed initData| APP

  subgraph APP[FastAPI app · Docker]
    BOT[aiogram bot] --> LLM[AI assistant<br>knowledge-base retrieval]
    API[Booking API] --> DB[(PostgreSQL)]
    API --> BG[background tasks]
    ADMIN[/admin dashboard/] --> DB
  end

  LLM -->|Anthropic SDK| C[Claude]
  LLM -.->|or OpenAI-compatible| M[Ollama on own server<br>· Groq · Gemini]
  BG --> META[Meta Conversions API]
  BG --> ODOO[Odoo CRM]
  BG --> N8N[n8n webhook]
  BG --> STAFF[Staff Telegram group]
```

- **Security**: every Mini App request carries Telegram's `initData`, and the server verifies its HMAC signature against the bot token, so nobody can book as another user. The Telegram webhook checks a secret token. The admin page uses HTTP Basic auth. Personal data sent to Meta is SHA-256 hashed.
- **Reliability**: integrations run after the patient already has an answer. Each one is independent (Odoo being down does not stop the Meta event) and its result is logged. If the LLM is down, declines or is not configured, the bot answers from the knowledge base. Claude requests use server-side fallback, so a policy decline is retried on a fallback model.

## Tech stack

Python 3.12 · FastAPI · aiogram 3 · SQLAlchemy 2 (async) · PostgreSQL / SQLite · Anthropic SDK (Claude) · OpenAI SDK (Ollama and other compatible APIs) · httpx · Jinja2 · vanilla JS Telegram Mini App · Docker / Docker Compose · Caddy · Ollama · GitHub Actions · pytest · ruff

## Run it locally

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env
```

**In a normal browser, no Telegram needed.** Set `DEV_ALLOW_BROWSER=true` in `.env`, then:

```bash
uv run python -m scripts.demo_data      # optional: 320 fake users for the dashboard
uv run uvicorn app.main:app --reload
```

- Mini App: http://localhost:8000/webapp
- Dashboard: http://localhost:8000/admin (login from `ADMIN_USERNAME` / `ADMIN_PASSWORD`)

**With a real Telegram bot.** Telegram only opens Mini Apps over HTTPS, so expose your laptop with a tunnel:

```bash
cloudflared tunnel --url http://localhost:8000    # prints https://<random>.trycloudflare.com
```

In `.env` set `TELEGRAM_BOT_TOKEN` (from @BotFather), `PUBLIC_URL=https://<random>.trycloudflare.com`, `TELEGRAM_MODE=polling` and `DEV_ALLOW_BROWSER=false`. Restart the app and send `/start` to your bot.

## Configuration

Everything is set with environment variables (see [`.env.example`](.env.example)). Leave an integration's variables empty and it is switched off; the dashboard shows which are on.

| Area | Variables |
| --- | --- |
| Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_MODE`, `ADMIN_CHAT_ID` |
| Claude | `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` (default `claude-opus-5-5`), `ANTHROPIC_EFFORT` |
| Other LLM | `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` (Ollama, Groq, Gemini; used when no Anthropic key) |
| Meta | `META_PIXEL_ID`, `META_ACCESS_TOKEN`, `META_TEST_EVENT_CODE` |
| Google Tag Manager | `GTM_ID` |
| Odoo | `ODOO_URL`, `ODOO_DB`, `ODOO_LOGIN`, `ODOO_API_KEY` |
| n8n | `AUTOMATION_WEBHOOK_URL`, `AUTOMATION_WEBHOOK_SECRET` |

To check the Meta setup, put the code from Events Manager → Test events into `META_TEST_EVENT_CODE` and make a booking: the browser and server events appear there, marked as deduplicated.

## Deploy

- **Any Linux server**: `docker compose --profile https up -d --build` runs the app, PostgreSQL and Caddy with automatic HTTPS. Add `--profile local-llm` to run an LLM on the same server with Ollama.
- **Google Cloud**: step-by-step for a Compute Engine VM or Cloud Run in [`deploy/GCP.md`](deploy/GCP.md).

## Tests

```bash
uv run pytest        # 40 tests
uv run ruff check .
```

They cover the bot handlers (run through the real aiogram dispatcher), slot generation across timezones and days off, double-booking, phone validation, Telegram `initData` signature checks (valid, forged, expired), funnel maths, the Meta event payload and hashing, Odoo JSON-RPC calls, webhook signatures, the LLM prompt, Claude request and refusal/network fallbacks, and one integration failing without blocking the others. CI runs them on every push and checks that the Docker image starts.

## Project structure

```
app/
  main.py            FastAPI app, Telegram webhook, startup
  bot.py             Telegram handlers (aiogram)
  api/webapp.py      Mini App API: services, slots, events, bookings
  api/admin.py       Marketing dashboard
  booking.py         Slots and booking rules
  analytics.py       Funnel tracking and reports
  llm.py             AI assistant with knowledge-base retrieval
  claude.py          Claude via the Anthropic SDK
  knowledge/         Clinic knowledge base (Markdown)
  integrations/      Meta Conversions API, Odoo, signed webhook
  notifications.py   Runs integrations after each booking
  telegram_auth.py   Mini App initData verification
  static/, templates/  Mini App and dashboard UI
deploy/              Caddyfile, Google Cloud guide
n8n/                 Example n8n workflow
scripts/demo_data.py Fake traffic for the dashboard
tests/
```

## Possible next steps

Appointment reminders the day before, cancelling and rescheduling in the bot, Alembic migrations, embeddings-based retrieval for a larger knowledge base, and two-way sync of booking status with Odoo.
