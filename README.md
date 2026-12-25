# NDR Rescue

Chats with customers whose cash-on-delivery order failed, finds out what they want, and writes it back to the transport system (TMS). Built for the India AI Open Round 2 brief, "Dellivery NDR Rescue".

**Live:** https://ndr-rescue.onrender.com · [Architecture](./ARCHITECTURE.md) · [Discovery note](./docs/discovery.md) · [Sentences tested](./docs/phrases.md) · [Explainer site](https://ashish-doing.github.io/NDR_rescue/)

**Console test login:** user `ops`, password `ca02b05bcf2a1fcb068a0ba0c7db5953`. The live app only holds TMS sandbox data. Sign in at `/login` (the form sends you on to `/console`). `/` is a public landing page and the story behind the design is at the explainer site below.

> The free Render service sleeps when idle, so the first request after a quiet spell can take up to a minute.

## What it does

| Step | What happens |
| --- | --- |
| 1 | An NDR (non-delivery report) arrives from the TMS: the courier could not deliver, with a reason |
| 2 | The agent sends a message that fits the reason, in the customer's language |
| 3 | The customer replies in English, Hinglish, Hindi or Tamil |
| 4 | The agent works out what they want, repeats it back, and waits for a yes |
| 5 | One write goes to the TMS: new slot, corrected address, prepaid, or return |
| 6 | No reply: one reminder, then the desk. Abuse: polite close. STOP: never messaged again |
| 7 | The ops console shows every chat and timeline, lets staff take over, and shows metrics |

## Features

| Feature | Detail | Where |
| --- | --- | --- |
| Reason-specific opening | 5 failure reasons x 4 language styles | `app/replies.py` |
| Slot, address, prepaid, return | Day and time in many wordings, pincode check, landmark | `app/agent.py`, `app/nlu.py` |
| TMS client | Retries with backoff, 30/min limiter, pagination, Idempotency-Key | `app/tms.py` |
| Write ledger | One write per NDR and action, even after crashes or lost replies | `app/service.py`, `app/db.py` |
| Timeline | Every message, write and system event per shipment | `events` table |
| Ops console | Live list, filters, chat view, take over, reply, metrics | `app/static/console.html` |
| Safety | PII masked, templates only, STOP across chats | [Architecture, section 7](./ARCHITECTURE.md#7-safety-and-privacy) |
| Per-brand settings | Allowed actions, languages, tone, name, colour | `app/brands.json` |
| Cost per rescue | Estimate from message and model-call counts | `/api/ops/metrics` |
| LLM fallback (Groq) | Only for short messages without digits, never in address chats | `app/llm.py` |
| Pincode check, Hindi and Tamil script replies | Bonus items | `app/service.py`, `app/replies.py` |

## Evaluation map

| Brief item | Status | Where |
| --- | --- | --- |
| M1 Discovery note | Done | `docs/discovery.md` |
| M2 TMS integration | Done, tested against a TMS that fails on purpose | `app/tms.py`, `tests/test_flaky_tms.py` |
| M3 Conversation agent | Done, rules based | `app/agent.py`, `app/nlu.py` |
| M4 Write-back and timeline | Done | `app/service.py` |
| M5 Ops console | Done | `app/static/console.html` |
| M6 Safety | Done, with known gaps listed | [Architecture, section 7](./ARCHITECTURE.md#7-safety-and-privacy) |
| G1 Eval harness and cost | Done. Cost uses placeholder rates | `scripts/eval.py`, `/api/ops/metrics` |
| G2 Config per brand | Done | `app/brands.json` |
| Bonus: pincode check, Hindi and Tamil script | Done | |
| Bonus: voice | Browser voice on the chat page (Chrome/Edge): Speak (dictate), Call (hands-free call screen: it listens, speaks each reply, listens again), a listen button on every reply and a Repeat chip. Tested with a faked microphone and speaker only, not with real hardware. Phone call webhook for Twilio, tested with simulated webhooks only | `app/static/chat.html`, `app/voice.py` |
| Customer extras | Track button (the TMS timeline for the order), "repeat" says the last message again, "where is my order" after booking answers from the delivery system's live timeline, "ok / thanks / bye" gets a polite close and no ticket for the team, asking for status before anything is booked says "not confirmed yet" and asks for the day again, a status bar under the chat header shows where the order stands, spoken replies read full day and month names, "talk to a human" hands off, and a customer waiting for a person is told when to expect a reply (`REPLY_ETA_HOURS`, an assumption) | `app/service.py`, `app/agent.py` |
| Console login | A sign-in form with a signed cookie session (12 hours). Sign out cancels it on the server. Pages open only with the cookie; scripts can still use Basic auth on the API | `app/main.py`, `app/static/login.html` |

## Tech stack

| Layer | Choice |
| --- | --- |
| App | Python 3.12, FastAPI, SQLAlchemy |
| Database | Postgres on Neon (SQLite for local runs) |
| Understanding | Hand-written rules; Groq (`openai/gpt-oss-20b`) as an optional fallback |
| Pages | Plain HTML and JavaScript, served by the same app |
| Hosting | Render (Docker, free plan) |
| CI | GitHub Actions: `pytest` on every push |

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env       # then fill it in
set -a; . ./.env; set +a   # PowerShell: set each one as $env:NAME="value"
uvicorn app.main:app --reload
```

Open http://localhost:8000 and sign in with `OPS_USER` and `OPS_PASS`. To start a chat from the console, set `TMS_API_KEY` to a sandbox key (`POST /v1/sandbox/tenants`).

No TMS to hand? `python tests/fake_tms.py` starts a local one (add `FLAKY=1` for random failures), then set `TMS_BASE_URL=http://127.0.0.1:9101`.

## Environment variables

| Variable | Purpose |
| --- | --- |
| `TMS_BASE_URL` | TMS address |
| `TMS_API_KEY` | Key used by the console and the poller |
| `DATABASE_URL` | Postgres URL (default: a local SQLite file) |
| `SECRET_KEY` | Hashes phone numbers and encrypts stored TMS keys |
| `EVAL_HOOKS` | `1` turns on the two `/api/eval/...` endpoints |
| `OPS_USER`, `OPS_PASS` | Console login. Locked if `OPS_PASS` is empty |
| `OPS_USERS` | Several console logins, `asha:pw1,ravi:pw2`. Takeovers are signed with the name |
| `CHAT_TTL_HOURS` | Customer chat links stop working after this many hours (72) |
| `PUBLIC_URL`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM` | Phone calls. Off unless all are set |
| `POLL`, `POLL_LIMIT` | `1` starts the poller; cap on chats it may start |
| `REMIND_AFTER_MIN` | Minutes of silence before the one reminder (default 30) |
| `REPLY_ETA_HOURS` | Hours we tell a customer to expect a reply from a person (default 4; our assumption, no SLA was given) |
| `HOLD_EVERY_MIN` | One holding reply per chat in this many minutes (default 30) |
| `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` | Optional fallback model. Off unless key and model are set |
| `PRODUCT_NAME`, `PRODUCT_TAGLINE`, `ACCENT` | Name and colour shown in the console |
| `MSG_COST_INR`, `LLM_CALL_COST_INR` | Placeholder rates for the cost estimate |

## Making it fit a company

Edit `app/brands.json`. Anything not listed gets the defaults.

```json
{ "Lenskart Lite": { "color": "#1f3a8a", "tone": "formal", "actions": ["reattempt", "address", "rto"] },
  "Plum": { "languages": ["en", "hinglish", "hi"] } }
```

`actions` limits what the agent may write (a request outside it goes to a person), `languages` limits reply languages, `tone: formal` changes the greeting, `display_name` and `color` brand the customer chat page.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/eval/conversations` | Start a chat for `{awb, tms_api_key}` (test hook) |
| `POST` | `/api/eval/conversations/{id}/messages` | Send one customer message, get the replies (test hook) |
| `GET` | `/chat/{id}` | Customer chat page |
| `GET`, `POST` | `/api/chat/{id}` | Chat history, send a message |
| `GET` | `/api/chat/{id}/info` | Brand name and colour |
| `GET` | `/` | Public landing page |
| `GET` | `/login` | Sign-in form |
| `POST` | `/api/login`, `/api/logout` | Start or end a console session |
| `GET` | `/api/chat/{id}/track` | The order's TMS timeline, for the customer |
| `GET` | `/console` | Ops console (login) |
| `GET` | `/report` | Rescue report (login) |
| `GET` | `/api/ops/conversations?state=&reason=` | List, with filters (login) |
| `GET` | `/api/ops/conversations/{id}` | Timeline (login) |
| `POST` | `/api/ops/start/{awb}` | Start a chat (login) |
| `POST` | `/api/ops/conversations/{id}/takeover` | Human takes over (login) |
| `POST` | `/api/ops/conversations/{id}/messages` | Reply as ops (login) |
| `GET` | `/api/ops/metrics` | Contacted, resolved, rescued, rescued %, median minutes, cost per rescue (login) |
| `GET`, `HEAD` | `/health` | Uptime check |

## Tests

```bash
python -m pytest                                   # 102 tests, offline
python scripts/eval.py path/to/sample_conversations.jsonl
python scripts/phrase_report.py                    # rewrites docs/phrases.md
python scripts/try.py                               # type your own sentences, no network needed
python scripts/live_check.py                       # 11 scenarios against the deployed app + sandbox
```

## Deploy

Render: New Web Service, connect the repo, runtime Docker, add the variables above. Use a Neon connection string for `DATABASE_URL`. Point an uptime monitor at `/health`.

## Project structure

```
app/
  main.py         routes, console and chat APIs, worker and poller
  service.py      conversations, write ledger, retries, reminders
  agent.py        state machine (no I/O)
  nlu.py          rules that read messages
  replies.py      every customer-facing message
  tms.py          TMS client
  llm.py          optional Groq fallback
  brands.py       per-brand settings (+ brands.json)
  db.py security.py config.py
  static/         chat.html, console.html
tests/            102 tests, plus fake_tms.py
scripts/          eval.py, live_check.py, phrase_report.py, try.py, probe.py
docs/             discovery.md, phrases.md
```

## Known limits

- Understanding is rule based. Unusual wording is missed; after 3 misses the chat goes to the desk. The 300 samples score 300/300, but I wrote the rules while reading them, so treat that number as a floor on effort, not a measure of accuracy.
- "Rescued" counts bookings, address fixes and prepaid switches. It does not know whether the parcel was then delivered.
- Cost per rescue uses placeholder prices.
- The web chat stands in for WhatsApp.
- Locks and the rate limiter live in memory, so this runs as one instance.
- The reminder check runs about once a minute.
- Console logins are named (`OPS_USERS`) but there are no roles and no per-brand logins.

## AI usage log

- Claude (Anthropic) helped plan the design, wrote the first version of the code, tests and docs, and pushed commits to this repo.
- I ran the sandbox probe, the deployment and the live checks, and I review every change.
- The rules, templates and tests were reviewed against the 300 sample conversations and the kick-off transcript.

## Brand names

Brand names such as Wakefit, boAt, Mamaearth, Plum and Lenskart Lite come from the pilot pack's sample data and are used only as test data. They belong to their owners; no affiliation or endorsement is implied.

## Author

Ashish Kumar, B.Tech ECE, IIIT Guwahati. [github.com/ashish-doing](https://github.com/ashish-doing)

## Licence

All rights reserved. See [LICENSE](./LICENSE).
