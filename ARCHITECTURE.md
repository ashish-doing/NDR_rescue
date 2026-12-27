# Redeliver (NDR Rescue for Dellivery): Architecture

> How a failed delivery becomes a confirmed re-attempt, a fixed address or a return, with one write to the TMS.
> Back to the [README](./README.md)

---

## 1. Design principles

1. **The model reads, the code decides.** Rules read the customer's message. A state machine decides what to say and what to write. The optional LLM is a second reader: for a short message the rules missed it may name one item from a fixed list (a delivery time, cancel, pay online, change address, a person) and the rules then run on that. It can never say yes, no or stop (so it cannot confirm a write or opt anyone out), never sees anything that looks like an address, never talks to a customer and never triggers a write.
2. **Every customer-facing word is a template.** `app/replies.py` holds all of it, in five language styles (English, Hinglish, Hindi, Tamil, Telugu). Nothing the model produces reaches a customer, so it cannot promise a refund or a discount.
3. **Nothing is written without a yes.** The agent repeats the decision back and waits. A reply counts as yes only when every word in it is an agreeing word ("haan ji", "ok bhai", "ஆமாம்"); "yes but cancel it", "ok what is the price?" and "ji nahi" are not. When unsure, it asks again. STOP is the only action that does not wait.
4. **A write happens once.** Each write is recorded first (unique per tenant, NDR and action), then sent with an Idempotency-Key, and retried with the same key.
5. **The agent has no I/O.** `agent.py` takes a conversation and a message and returns replies and an action. That makes it testable without a database or a network.

---

## 2. System overview

```mermaid
flowchart LR
    TMS[("Dellivery TMS<br/>sandbox API")]
    subgraph App["FastAPI app (one Render service)"]
        API["main.py<br/>eval hooks · chat · console API"]
        SVC["service.py<br/>conversations · ledger · retries"]
        AG["agent.py<br/>state machine"]
        NLU["nlu.py<br/>rules"]
        REP["replies.py<br/>templates"]
        CL["tms.py<br/>client"]
        LLM["llm.py<br/>optional fallback"]
        W["worker<br/>reminders · resend pending writes · poller"]
    end
    DB[("Postgres (Neon)")]
    GROQ["Groq API"]
    CUST["Customer chat<br/>(web, eval API)"]
    OPS["Ops console"]

    CUST --> API --> SVC --> AG
    AG --> NLU
    AG --> REP
    SVC -. "only if rules fail" .-> LLM -.-> GROQ
    SVC --> DB
    SVC --> CL --> TMS
    W --> SVC
    W --> CL
    OPS --> API
```

One Docker service serves the API, both pages and the background worker. State lives in Postgres, so the app can restart freely.

---

## 3. Request flows

### 3.1 A reschedule, including a lost reply

```mermaid
sequenceDiagram
    participant C as Customer
    participant S as service.py
    participant A as agent.py
    participant D as Postgres
    participant T as TMS
    C->>S: "kal shaam ko bhej do"
    S->>A: handle(message)
    A-->>S: "Confirm: Tue 22 Dec, evening?" (state: confirming)
    C->>S: "haan"
    S->>A: handle(message)
    A-->>S: action = reattempt(2026-12-22, evening)
    S->>D: insert into writes (unique: tenant, ndr, action), status pending
    S->>T: POST /reattempt, Idempotency-Key = hash(ndr, action)
    T-->>S: 500 (the booking was saved, the reply was lost)
    S->>T: same call, same key
    T-->>S: 200 (answered from its record, no second booking)
    S->>D: status done, timeline event
    S-->>C: "Done. Delivery is booked."
```

If the TMS stays down for all 5 tries, the ledger row stays `pending`, the customer is told it is noted but not confirmed, and the worker resends it with the same key. Until the TMS accepts, the chat holds the request as `queued`, not `booked`, so "where is my order?" answers "not confirmed yet". The worker takes the same per-chat lock as a customer message, so a write that is still in flight is never sent or announced twice.

If the customer changes their mind while a write is queued ("no, cancel it", "make it morning"), the queued write is cancelled (by shipment, so "cancel it" in a second chat works too), the chat goes to ops, and the TMS timeline is checked in case a timed-out write had already landed; ops see a CHECK note either way. Every chat that was told "not confirmed yet" is told how that write ended (booked, or handed to the team if it was cancelled or rejected), whichever chat it was sent from. "ok thanks" at a confirm question is asked again; "yes thanks" books.

A second chat for the same NDR and action does not hand off if the request is the same: it is answered from the earlier write. A different change for the same NDR goes to a person, and a write the TMS rejected may be tried again.

### 3.2 One message, step by step

1. Look up the conversation. If this customer said STOP in any chat, stay silent.
2. If an ops person has taken over, store the message and say nothing.
3. Check the pincode with the TMS if the message contains one.
4. `agent.handle` runs, in this order: STOP, abuse, discount demand, off-topic, yes/no on a pending question, return, prepaid, address, delivery slot.
5. If the rules did not understand and the LLM is allowed for this message, ask it to name one item from the fixed list and run the agent again on that. A yes or no from the model is thrown away.
6. If the agent returned an action, write it (section 3.1). Reply with the template for the result.
7. Save the conversation and the timeline events.

### 3.3 Conversation states

```mermaid
stateDiagram-v2
    [*] --> open
    open --> confirming: request understood
    confirming --> resolved: customer says yes, write sent
    confirming --> open: customer says no
    open --> closed: abuse
    open --> human: 3 messages not understood
    confirming --> human: TMS rejected the write
    open --> human: no reply after the reminder
    resolved --> human: customer asks for another change
    open --> human: ops take over
    open --> opted_out: STOP
    confirming --> opted_out: STOP
    human --> opted_out: STOP
    opted_out --> [*]
    closed --> [*]
```

---

## 4. Decision logic

- **Language.** Tamil, Telugu and Devanagari are detected by script. Roman text is Hinglish when it contains common Hindi words, otherwise English. Very short messages ("ok", "411021") keep the earlier language. A brand can restrict languages, and the reply falls back to English.
- **Day.** "kal", "parso", "3 din baad", "23 tarikh", weekday names in English, Hindi, Tamil and Telugu. "kal nahi, parso" means parso. A date of the month needs a marker such as "tarikh", so "2nd Cross" in an address is not a date.
- **Slot.** Words (subah, dopahar, shaam, raat, morning, afternoon, evening) or a clock time ("5 baje").
- **Limits.** Today to 3 days ahead, no Sunday. A slot that is already over today is refused (morning ends 12:00, afternoon 16:00, evening 20:00 IST).
- **Address.** Collected over several messages: line 1, landmark, pincode. The pincode must be 6 digits and serviceable according to `GET /v1/pincodes/{pin}`.
- **Yes and no.** Any refusal word anywhere (nahi, mat, not, don't, cancel, venam, வேண்டாம், నహీ...) beats yes. Yes needs every word to be an agreeing word. What the customer refused ("don't come tomorrow morning", "cancel the morning slot", "I am not at home tomorrow", "out of town till Friday") is removed before days and slots are read, so it is never proposed back.
- **Tanglish.** "naalaiku maalai", "seri", "aama", "venam" are read as tomorrow, evening, yes and no.
- **Abuse.** Slurs close the chat. Mild rudeness ("worst", "useless") closes it only if the message asks for nothing else, so "worst case send tomorrow evening" is a booking. "Is this a scam?" goes to a person.
- **Speaking.** Every bot message is stored with two extra fields: `speech` (how to say it) and `vlang` (the voice language). Hinglish is shown in Roman letters but spoken with the Hindi wording by a Hindi voice, because a Hindi voice reading English letters sounds forced. Spoken text uses full weekday and month names ("Saturday 26 December"), pincodes digit by digit and no abbreviations. The browser picks the best installed voice for `vlang`; if the device has none (for example Telugu on a plain Windows install) the page says so instead of letting an English voice read out only the numbers. Tapping an old message uses that message's own voice language, not the current dropdown.
- **Misses.** After 3 messages that are not understood, the chat goes to the desk. While a question is pending, the agent repeats it.
- **Brands.** `app/brands.json` sets allowed actions, languages, tone, display name and colour per brand.

---

**Ops desk.** `GET /api/ops/conversations/{id}/shipment` shows the TMS's own view of the order and the ledger. `POST .../actions` lets a person cancel a write that is still waiting (also by shipment), book a re-attempt, or return the order. These use the same ledger, per-chat lock and idempotency key as the agent, and the customer is told in their language. Taking over a chat does not by itself stop a booking the customer already confirmed; the desk cancels it with the button.

---

## 5. TMS client (`app/tms.py`)

| Concern | What it does |
| --- | --- |
| Rate limit | Sliding window, 30 calls per 60 s per key. Background polling may use 20 of them, so a waiting customer is never queued behind it |
| Retries | Timeouts, dropped connections and 5xx are retried up to 5 times with exponential backoff and jitter. 429 waits for `Retry-After` |
| 4xx | Not retried. The write is marked `rejected` and the chat goes to the desk |
| Pagination | `open_ndrs()` follows `next_page` until it is null |
| Idempotency | Every write carries `Idempotency-Key = sha256(ndr_id:action)`. The date and slot are left out on purpose: one NDR gets one booking, and a customer who changes their mind goes to a person |
| Polling | Webhooks drop events, so the poller is the source of truth. It is capped (`POLL_LIMIT`) so it cannot message thousands of customers |

---

## 6. Data model

```mermaid
erDiagram
    CONVERSATIONS ||--o{ EVENTS : "timeline"
    CONVERSATIONS ||--o{ WRITES : "ledger"
    CONVERSATIONS {
        text id PK "random, also the chat link"
        text tenant "hash of the TMS key"
        text key_enc "TMS key, encrypted"
        text awb
        text phone_hash
        text state
        text reason
        text language
        json data "ndr id, pending action, address parts, misses"
        datetime created_at
        datetime last_bot_at
        datetime resolved_at
    }
    EVENTS {
        int id PK
        text conversation_id
        datetime at
        text kind "bot, customer, ops, write, system, llm"
        text text "masked"
    }
    WRITES {
        int id PK
        text tenant
        text ndr_id
        text action "unique with tenant and ndr_id"
        json payload
        text status "pending, done, rejected, cancelled"
    }
    OPT_OUTS {
        text tenant PK
        text phone_hash PK
    }
```

Tables are created on start-up (`create_all`), so a fresh database needs no migration.

---

## 7. Safety and privacy

| Concern | Control | Where |
| --- | --- | --- |
| No refund or discount promises | Customers only receive templates. Discount and refund words get a fixed refusal and offer a new slot or a return | `replies.py`, `nlu.wants_discount` |
| STOP | Checked before everything, in the common phrasings of the five languages ("stop", "please stop", "leave me alone", "do not disturb", "band karo ye sab", ...). An opt-out is a bare STOP or a clear "no more messages" request and nothing else in the message; anything that also mentions a call, number, time, address or delivery is not an opt-out and gets a question instead. Unusual wording can be missed. A queued (not yet sent) booking is cancelled on STOP, by customer and by shipment, and the worker never sends a write for an opted-out customer. Calls the TMS opt-out, stores a hashed phone number, and silences that customer in every chat | `agent.py`, `service.py`, `opt_outs` |
| PII in stored messages | Phones, emails and the customer's name are masked before a message is stored | `security.mask` |
| PII to the LLM | The model is called only for short messages with no run of 3 or more digits, never in address chats and never when the text looks like an address (house, road, near, landmark, ...). Names are masked and every digit is replaced | `llm.allowed`, `security.mask_for_llm` |
| PII in logs | The worker logs only the exception type. No message text goes to logs | `main.py` |
| Phone numbers at rest | Stored as an HMAC hash | `security.digest` |
| TMS key at rest | Encrypted with a key derived from `SECRET_KEY` | `security.encrypt` |
| Console access | Sign-in form, constant-time compare, several named users, lock-out after 8 wrong tries per address, takeover is signed with the user's name. Locked if no password is set | `main.ops`, `main.login` |
| Sessions | Signed cookie (HttpOnly, SameSite=Lax, Secure on https) holding a random id. Sign out revokes the id. Pages accept only the cookie, so a password the browser remembered cannot reopen them. The API still accepts Basic auth for scripts | `main.session_user`, `main.page` |
| Cross-site requests | A POST to the ops API or login with an Origin from another site gets 403 | `main.safety_headers` |
| Headers | Content-Security-Policy, nosniff, frame denial, no referrer, microphone only for this site, HSTS on https, no-store and no-index on private pages | `main.safety_headers` |
| Injected CSS | Brand and accent colours must match `#rrggbb` | `brands.safe_color` |
| Pages | Messages are inserted as text nodes, never as HTML | `static/*.html` |

**Known gaps.** The address a customer types is stored in our own database unmasked, because the ops desk needs it. The eval endpoints have no authentication because the brief requires them, and are switched on only by `EVAL_HOOKS=1`. The chat link is an unguessable id and acts as the customer's password; it expires after `CHAT_TTL_HOURS` (72) and is limited to 20 messages a minute per chat and 60 per address. The console has named logins (`OPS_USERS`) and locks an address for 10 minutes after 8 wrong passwords, but there are no roles and no per-brand logins. The limits are in memory, so they reset on restart and work for one instance only.

---

## 8. Testing

274 tests, all offline (`python -m pytest`, run in CI on every push).

| File | Focus |
| --- | --- |
| `test_tms.py` | Retries, 429, rejection, giving up, rate limiter |
| `test_agent.py` | Confirm-before-write, Sunday, pincode, STOP, takeover, brand language, past slots, off-topic |
| `test_stress.py` | About 40 wordings that are not in the samples |
| `test_api.py` | Full chat, reminder then hand-off, STOP across chats, branding, health |
| `test_llm.py` | What may leave the server, failures mean "no answer" |
| `test_rereview.py` | Second and final review: STOP and change of mind while a write is queued, delivery asks that are not opt-outs, model cannot opt out, repeat yes, second chat on a queued shipment, laughs and 👎, more opt-out and yes wordings, ops text masked, eval message cap, report outcomes add up |
| `test_rereview.py` (ops part) | Desk can see the order, cancel a waiting booking, book a re-attempt and return an order; opted-out customers refused |
| `test_judge.py` | Cases from an outside review: refusals are never booked, Tanglish and Tamil yes, soft STOP, rude-but-booking, cancelled slots and days, address shapes, not booked while the TMS is down, no double Done, repeat shipment, model yes ignored, hand-off reasons |
| `test_flaky_tms.py` | 10 shipments against a TMS with random 500s and lost replies: every one booked exactly once |

Other checks: `scripts/eval.py` scores the 300 sample conversations, `scripts/phrase_report.py` writes `docs/phrases.md` for a person to read, and `scripts/live_check.py` runs 13 scenarios against a deployed app and reads the result back from the TMS.

---

## 9. Decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Rules first, LLM only as a fallback | Predictable, free, works when the quota is gone | Unusual wording is missed. The 300 samples score 300/300 but the rules were written while reading them |
| Templates only | Cannot promise anything | Sounds less natural |
| Confirm before write | Wrong reschedules cost a courier penalty | One extra message |
| Web chat, not WhatsApp | Allowed by the brief, no approval needed | A real rollout needs a WhatsApp provider |
| One idempotency key per NDR and action | A retry can never double-book | A second change needs a person |
| In-memory locks and rate limiter | Simple | Correct for one server, not for several |
| Synchronous database calls | Simple, enough for a pilot | Would need async or a pool at volume |
| Cost per rescue from placeholder rates | Shows the shape of the number | Replace `MSG_COST_INR` and `LLM_CALL_COST_INR` with real quotes |

---

## 10. Extension points

- **Another channel:** replace what calls `service.receive` and `service.start`. The agent does not know about channels.
- **Another TMS:** `tms.py` is the only file that knows its API shape.
- **Another company:** add an entry to `brands.json` and set `PRODUCT_NAME` and `ACCENT`.
- **Another model provider:** `llm.py` uses an OpenAI-style chat endpoint, so `LLM_BASE_URL` and `LLM_MODEL` are enough.
