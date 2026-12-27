<div align="center">

<img src="docs/branding/redeliver-banner.png" alt="Redeliver: save the delivery before it turns into a return" width="100%">

<a href="https://ndr-rescue.onrender.com"><img src="https://readme-typing-svg.demolab.com?font=Source+Serif+Pro&weight=600&size=22&duration=3200&pause=900&color=0F766E&center=true&vCenter=true&width=700&lines=Failed+COD+delivery%3F+Fix+it+on+chat.;English+%C2%B7+Hinglish+%C2%B7+Hindi+%C2%B7+Tamil+%C2%B7+Telugu;The+LLM+reads.+The+code+decides.;One+confirmed+write+to+the+TMS" alt="Typing SVG"></a>

<br>

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Postgres](https://img.shields.io/badge/Neon_Postgres-00E599?style=for-the-badge&logo=postgresql&logoColor=white)
![Render](https://img.shields.io/badge/Render-46E3B7?style=for-the-badge&logo=render&logoColor=black)
![Tests](https://img.shields.io/badge/tests-291_passing-0f766e?style=for-the-badge)
![CI](https://img.shields.io/github/actions/workflow/status/ashish-doing/NDR_rescue/ci.yml?style=for-the-badge&label=CI)

<br>

[![Live demo](https://img.shields.io/badge/Live_demo-ndr--rescue.onrender.com-0f766e?style=for-the-badge)](https://ndr-rescue.onrender.com)
[![Demo video](https://img.shields.io/badge/Demo_video-watch-b91c1c?style=for-the-badge&logo=youtube&logoColor=white)](https://youtu.be/ZfmdJs2Zpyk)
[![Explainer](https://img.shields.io/badge/Explainer_site-read-1c1917?style=for-the-badge)](https://ashishdoing.me/NDR_rescue/)

[Architecture](./ARCHITECTURE.md) · [Discovery note](./docs/discovery.md) · [Sentences tested](./docs/phrases.md) · [Evaluation map](#evaluation-map) · [Screenshots](#screenshots) · [Quick start](#quick-start) · [Known limits](#known-limits)

</div>

---

**Names:** Redeliver is the product and the team name. It answers the "NDR Rescue" brief and plugs into the delivery platform's TMS.

**Built for:** India AI Open Round 2 · AccioJob · Forward Deployed Engineer (Build) · problem "NDR Rescue: save failed deliveries on WhatsApp".

> Redeliver talks to customers whose cash-on-delivery order failed, finds out what they want in their own language, and writes the answer back to the transport system (TMS) once. The model only reads the message. Every sentence the customer sees is a fixed template, and nothing is written until they say yes.

**Console test login:** user `ops`, password `ca02b05bcf2a1fcb068a0ba0c7db5953`. Sign in at `/login` (it sends you on to `/console`). The live app only holds TMS sandbox data. `/` is a public landing page.

> The free Render service sleeps when idle, so the first request after a quiet spell can take up to a minute.

<div align="center">

[![Redeliver demo video](https://img.youtube.com/vi/ZfmdJs2Zpyk/maxresdefault.jpg)](https://youtu.be/ZfmdJs2Zpyk)

▶️ [Watch the demo on YouTube](https://youtu.be/ZfmdJs2Zpyk)

*About 5 minutes: a rescue in Hinglish, safety, the ops console and the write-back.*

</div>

## Screenshots

<table>
  <tr>
    <td width="50%" align="center"><img src="docs/img/01-chat-booking.png" width="300" alt="Hinglish chat seen in the ops console on a phone"></td>
    <td width="50%" align="center"><img src="docs/img/02-chat-hindi-status.png" width="300" alt="Hindi customer chat on a phone"></td>
  </tr>
  <tr>
    <td><em>A Hinglish rescue as the ops desk sees it: the customer asks for a morning slot, the date is read back, and they reply “haan”</em></td>
    <td><em>A Hindi chat handed to the team: the customer is told when to expect a reply, with quick replies, Track, Speak and Call below</em></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/img/03-chat-safety.png" alt="Discount request refused in the customer chat"></td>
    <td align="center"><img src="docs/img/04-chat-address.png" alt="Address fix in the ops console"></td>
  </tr>
  <tr>
    <td><em>A discount request gets a fixed refusal, and a later Tamil message is answered in Tamil with the team’s reply time</em></td>
    <td><em>Address fix: a five-digit pincode is rejected, then the corrected address is read back and confirmed</em></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/img/05-console.png" alt="Ops console after taking over a chat"></td>
    <td align="center"><img src="docs/img/06-report.png" alt="Report page"></td>
  </tr>
  <tr>
    <td><em>Ops console: an agent takes over a chat where the customer had switched to online payment</em></td>
    <td><em>Report: where chats ended, rescue rate by reason, language and brand, and estimated cost per rescue</em></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/img/07-call-mode.png" alt="Full-screen call mode"></td>
    <td align="center"><img src="docs/img/08-landing.png" alt="Landing page"></td>
  </tr>
  <tr>
    <td><em>Hands-free call mode: the agent speaks each message, with Mute and End call</em></td>
    <td><em>Landing page: the problem, a sample chat and the way into the ops console</em></td>
  </tr>
</table>

## What it does

| Step | What happens |
| --- | --- |
| 1 | An NDR (non-delivery report) arrives from the TMS: the courier could not deliver, with a reason |
| 2 | The agent sends a message that fits the reason, in the customer's language |
| 3 | The customer replies in English, Hinglish, Hindi, Tamil or Telugu |
| 4 | The agent works out what they want, repeats it back, and waits for a yes |
| 5 | One write goes to the TMS: new slot, corrected address, prepaid, or return |
| 6 | No reply: one reminder, then the desk. Abuse: polite close. STOP: never messaged again |
| 7 | The ops console shows every chat and timeline, lets staff take over, and shows metrics |

## How it fits together

```mermaid
flowchart LR
    C([Customer chat]) --> API[FastAPI]
    API --> NLU[Rules read the message<br/>optional LLM fallback]
    NLU --> SM{State machine<br/>no I/O}
    SM -->|template id| R[Replies in 5 languages]
    R --> C
    SM -->|clear yes| L[(Write ledger<br/>one write per NDR + action)]
    L --> TMS[TMS client<br/>retries, limiter, idempotency key]
    TMS --> T[(TMS)]
    API --> DB[(Postgres<br/>chats, timeline)]
    O([Ops console]) --> API
```

Full diagram, data model and trade-offs: [ARCHITECTURE.md](./ARCHITECTURE.md).

## Features

| Feature | Detail | Where |
| --- | --- | --- |
| Reason-specific opening | 5 failure reasons x 5 language styles | `app/replies.py` |
| Slot, address, prepaid, return | Day and time in many wordings, pincode check, landmark | `app/agent.py`, `app/nlu.py` |
| TMS client | Retries with backoff, 30/min limiter, pagination, Idempotency-Key | `app/tms.py` |
| Write ledger | One write per NDR and action, even after crashes or lost replies | `app/service.py`, `app/db.py` |
| Timeline | Every message, write and system event per shipment | `events` table |
| Ops console | Live list, filters, chat view, take over, reply, metrics. Chats waiting for a person come first, each with the reason it reached the desk. An order panel shows the TMS status live and lets the desk cancel a booking that is still waiting, book a re-attempt, or return the order | `app/static/console.html` |
| Safety | PII masked, templates only, STOP across chats | [Architecture, section 7](./ARCHITECTURE.md#7-safety-and-privacy) |
| Per-brand settings | Allowed actions, languages, tone, name, colour | `app/brands.json` |
| Cost per rescue | Estimate from message and model-call counts | `/api/ops/metrics` |
| LLM fallback (Groq) | Only for short messages without digits, never in address chats | `app/llm.py` |
| Pincode check, Hindi, Tamil and Telugu script replies | Bonus items | `app/service.py`, `app/replies.py` |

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
| Bonus: pincode check, Hindi, Tamil and Telugu script | Done | |
| Bonus: voice | Browser voice on the chat page (Chrome/Edge): Speak (dictate), Call (hands-free call screen: it listens, speaks each reply, listens again), a listen button on every reply (each message is read in its own language, even after you change the dropdown) and a Repeat chip. Tested with a faked microphone and speaker only, not with real hardware. Phone call webhook for Twilio, tested with simulated webhooks only | `app/static/chat.html`, `app/voice.py` |
| Customer extras | Track button (the TMS timeline for the order), "repeat" says the last message again, "where is my order" after booking answers from the TMS's live timeline, "ok / thanks / bye" gets a polite close and no ticket for the team, asking for status before anything is booked says "not confirmed yet" and asks for the day again, a status bar under the chat header shows where the order stands, spoken replies read full day and month names, "talk to a human" hands off, and a customer waiting for a person is told when to expect a reply (`REPLY_ETA_HOURS`, an assumption) | `app/service.py`, `app/agent.py` |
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
| `GET` | `/api/chat/{id}/info` | Brand name, colour and the status strip |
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
| `GET` | `/api/ops/conversations/{id}/shipment` | The order as the TMS shows it now, plus writes sent or waiting (login) |
| `POST` | `/api/ops/conversations/{id}/actions` | Cancel a waiting booking, book a re-attempt, or return the order; the customer is told (login) |
| `GET` | `/api/ops/metrics` | Contacted, resolved, rescued, rescued %, median minutes, cost per rescue (login) |
| `GET`, `HEAD` | `/health` | Uptime check |

## Tests

```bash
python -m pytest                                   # 291 tests, offline
python scripts/eval.py path/to/sample_conversations.jsonl
python scripts/phrase_report.py                    # rewrites docs/phrases.md (134 sentences)
python scripts/try.py                              # type your own sentences, no network needed
python scripts/live_check.py                       # 13 scenarios against the deployed app + sandbox
```

## Deploy

Render: New Web Service, connect the repo, runtime Docker, add the variables above. Use a Neon connection string for `DATABASE_URL`. Point an uptime monitor at `/health` (every 5 minutes keeps the free service awake). New database columns are added automatically on start.

## Project structure

```
NDR_rescue/
├── app/
│   ├── main.py          routes, console and chat APIs, worker and poller
│   ├── service.py       conversations, write ledger, retries, reminders
│   ├── agent.py         state machine (no I/O)
│   ├── nlu.py           rules that read messages, five languages
│   ├── replies.py       every customer-facing message, plus the spoken version
│   ├── tms.py           TMS client
│   ├── llm.py           optional Groq fallback
│   ├── voice.py         phone-call webhook (Twilio)
│   ├── guard.py         abuse, STOP and PII checks
│   ├── brands.py        per-brand settings (reads brands.json)
│   ├── db.py  security.py  config.py
│   └── static/          chat, console, report, login, landing (HTML) and ui.css
├── tests/               291 tests, plus a fake TMS that fails on purpose
├── scripts/             eval.py, live_check.py, demo_seed.py, phrase_report.py, try.py, probe.py
├── docs/
│   ├── discovery.md     the M1 note
│   ├── phrases.md       131 tested sentences in 5 languages
│   ├── index.html       explainer site (GitHub Pages)
│   ├── branding/        logo, banner, demo thumbnail
│   └── img/             README screenshots
├── ARCHITECTURE.md
├── Dockerfile  requirements.txt  .env.example
└── .github/workflows/ci.yml
```

## Known limits

- A yes must be made only of agreeing words, so "ok thanks" or "yes, but evening" is asked again instead of booked. That costs a message now and then and avoids wrong writes.
- An opt-out is a bare STOP or a clear "no more messages" request and nothing else in the message ("stop", "don't message me", "no more messages", "remove my number", "do not call me ever again", "band karo ye sab", ...). Anything that also mentions a call, a number, a time, an address or a delivery ("stop sending it in the morning", "don't call, I'm in a meeting", "my bus stop") is not an opt-out and the agent asks instead. Unusual wording can be missed. After a STOP, any queued booking for that customer or shipment is cancelled and never sent.
- The model can only name a delivery time, cancel, pay online, change address or a person. It cannot say yes, no or stop, so it can never confirm a write or opt a customer out.
- Keep the Twilio variables unset on the public app: the shared test login could otherwise place calls.
- Understanding is rule based. Unusual wording is missed; after 3 misses the chat goes to the desk. The 300 samples score 300/300, but I wrote the rules while reading them, so treat that number as a floor on effort, not a measure of accuracy.
- "Rescued" counts bookings, address fixes and prepaid switches. It does not know whether the parcel was then delivered.
- Cost per rescue uses placeholder prices.
- The web chat stands in for WhatsApp.
- Locks and the rate limiter live in memory, so this runs as one instance.
- The reminder check runs about once a minute.
- Console logins are named (`OPS_USERS`) but there are no roles and no per-brand logins.
- Voice uses the browser's own voices. Chrome on a laptop often has only English and Hindi; Tamil and Telugu need an installed voice (Edge and Android Chrome have good ones). With no voice for a language the chat says so and stays silent instead of reading it in English. Telugu was added last and is tested less than the other four.

## AI usage log

- Claude (Anthropic) helped plan the design, wrote the first version of the code, tests and docs, and pushed commits to this repo.
- I ran the sandbox probe, the deployment and the live checks, and I review every change.
- The rules, templates and tests were reviewed against the 300 sample conversations and the kick-off transcript.

## Brand names

Brand names such as Wakefit, boAt, Mamaearth, Plum and Lenskart Lite come from the pilot pack's sample data and are used only as test data. They belong to their owners; no affiliation or endorsement is implied.

## Author

**Ashish Kumar** · B.Tech ECE (2nd year), IIIT Guwahati

[![GitHub](https://img.shields.io/badge/GitHub-ashish--doing-181717?style=for-the-badge&logo=github)](https://github.com/ashish-doing)
[![Portfolio](https://img.shields.io/badge/Portfolio-ashishdoing.me-0f766e?style=for-the-badge)](https://ashishdoing.me)

<div align="center">

## Licence

All rights reserved. See [LICENSE](./LICENSE).

---

<img src="docs/branding/redeliver-mark.svg" width="44" alt="">

**Redeliver** · built solo for **India AI Open Round 2** (AccioJob) · Forward Deployed Engineer, Build track
*Every failed delivery is one message away from fixed.*

</div>
