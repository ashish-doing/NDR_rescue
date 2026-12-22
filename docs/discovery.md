# Discovery note: NDR rescue pilot

## Who this is for
- **The NDR desk** (about 40 people, Gurugram). They phone failed-delivery customers from a spreadsheet today. Lead: Fatima. Ops head: Ritu.
- **Customers** whose cash-on-delivery order failed. They write Hinglish in Roman script, Hindi script, Tamil or English. Some are angry or abusive.
- **Brands** (D2C). They pay for every return, ₹150 to ₹200 each, and some are leaving over RTO rates.
- **TMS team** (Karan). They own the sandbox and want no double bookings.

## How it works today
About 18% of COD orders fail the first attempt. The desk reaches roughly 35% of those customers, usually after the courier has already marked the parcel for return. The 5 reasons seen in the data are: customer not reachable (38%), address issue (23%), customer refused (13%), future delivery requested (14%) and COD not ready (12%).

## What success looks like (4 weeks, pilot brands)
| Metric | Now | Target | How I would measure it |
| --- | --- | --- | --- |
| RTO rate | 31% | below 24% | RTOs / failed attempts, pilot brands vs brands left on the phone desk |
| Re-attempt success | not given | above 70% | delivered on the booked re-attempt / re-attempts booked (needs delivery status back from the TMS) |
| Median time to resolve | not given | under 2 hours | first message to resolved, from our timeline |
| First contact | after courier marks RTO | within 30 minutes | NDR created to first message |
| Cost per rescued shipment | not given | about ₹10 or less | messages and model calls / rescued shipments |

"Rescued" in the console means a re-attempt, address fix or prepaid switch was written to the TMS. It does not yet mean the parcel was delivered, so the console flatters the real number until the TMS sends delivery results back.

## In scope
- Chat in English, Hinglish, Hindi and Tamil, started by the failure reason.
- New slot, corrected address (with pincode check), landmark, prepaid switch, return to origin.
- Confirm before every write. Writes carry an Idempotency-Key.
- One reminder, then the desk takes over. Polite close on abuse. STOP opts out for good.
- Per-shipment timeline, ops console with filters, take-over and metrics.
- Per-brand settings: allowed actions, languages, tone.

## Not in scope (on purpose)
- Real WhatsApp. The pilot uses a web chat. The channel is one small piece to swap.
- Phone voice calls (real telephony). The chat page has a browser voice mode instead.
- Discounts, refunds, free delivery. Nobody can promise these.
- Changing order contents or amounts.
- Courier-side app changes.

## Main risks
| Risk | What I do about it |
| --- | --- |
| Double booking (couriers get penalised) | Idempotency-Key per NDR and action, a write ledger with a unique constraint, a test with a TMS that loses replies |
| Wrong reschedule | Nothing is written until the customer says yes. Past slots, Sundays and dates beyond 3 days are refused |
| Customer data leaking to an AI vendor | Rules read most messages. The model only sees short messages with digits and names removed, never in address chats |
| Promising a discount | The model never writes to customers. Every reply is a fixed template |
| TMS down or slow | Retry with backoff, queue the write, tell the customer it is not confirmed yet |
| 30 requests a minute | Rate limiter that keeps room for live chats ahead of polling |
| Rules miss new wording | Measure misses in week 1, add them, hand the chat to a person after 3 misses |

## Questions I would ask the client
- Does the TMS tell us when a re-attempt succeeds, so we can measure it?
- Which brands go first, and do they have different rules about returns?
- Who owns the WhatsApp number and templates?
- How long may we keep customer messages?
