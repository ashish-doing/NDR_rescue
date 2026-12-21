# Discovery note (draft: edit in your own words)

## Users
NDR desk (40 people, Gurugram), customers with a failed COD delivery, brands.

## Today
The desk phones customers from a spreadsheet. It reaches about 35%, usually after the parcel is marked for return. About 18% of COD shipments fail first time.

## Success metrics (4 weeks, pilot brands)
| Metric | Now | Target |
| --- | --- | --- |
| RTO rate | 31% | below 24% |
| Re-attempt success | not given | above 70% |
| Median time to resolve | not given | under 2 hours |
| Cost per rescued shipment | not given | about ₹10 or less |

First contact within 30 minutes of the failed attempt.

## In scope
Chat in 4 language styles; new slot, address fix, prepaid switch, return; TMS write-back; ops console; STOP.

## Not in scope
Real WhatsApp, voice calls, discounts or refunds, editing order contents.

## Risks
| Risk | Response |
| --- | --- |
| Double booking | Idempotency key and write ledger |
| Wrong reschedule | Confirm before writing |
| TMS down | Retry, queue, tell the customer it is not confirmed |
| Rate limit delays first contact | Polling is capped so live chats go first |
| Personal data leak | Masking; no addresses sent to the LLM |
