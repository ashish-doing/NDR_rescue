# Architecture

```mermaid
flowchart LR
  C[Customer chat / eval API] --> S[service.py]
  S --> A[agent.py state machine]
  A --> N[nlu.py rules]
  S -. only if rules fail, masked .-> L[LLM]
  S --> D[(Postgres)]
  S --> T[tms.py] --> M[TMS]
  W[worker + poller] --> S
  O[Ops console] --> D
```

## Data model
- `conversations`: one per NDR chat; state, language, encrypted TMS key.
- `events`: the timeline (messages, writes, system notes).
- `writes`: ledger. Unique on (tenant, ndr_id, action), so one NDR gets one booking.
- `opt_outs`: hashed phone numbers.

## Request flow
1. An AWB arrives (eval API, console, or poller). The NDR is read from the TMS.
2. A template for the failure reason is sent.
3. Each reply: opt-out check, pincode check, rules, then LLM only if the rules failed.
4. Nothing is written until the customer says yes. STOP is the exception and is immediate.
5. The write is recorded in the ledger, then sent with an Idempotency-Key.
6. If the TMS stays down, the row stays pending and the worker resends it with the same key.

## Trade-offs
- Rules before LLM: predictable and free, but weaker on unusual phrasing.
- Templates only: cannot promise anything, but sounds less natural.
- Confirm before write: one extra message, fewer wrong reschedules.
- Locks and rate limiter live in memory: correct for one server, not for several.
- Database calls are synchronous: fine at pilot size.
