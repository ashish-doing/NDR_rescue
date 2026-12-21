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

## Trade-offs
- Rules before LLM: predictable and free, but weaker on unusual phrasing.
- Templates only: cannot promise anything, but sounds less natural.
- Confirm before write: one extra message, fewer wrong reschedules.
- Locks and rate limiter live in memory: correct for one server, not for several.
- Database calls are synchronous: fine at pilot size.
