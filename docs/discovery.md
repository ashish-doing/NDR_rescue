# Discovery note: NDR rescue pilot

## Who and what
- **NDR desk** (40 people, Gurugram, lead Fatima) phones failed-delivery customers from a spreadsheet. They reach about 35%, usually after the courier has already marked the parcel for return.
- **Ritu (ops head)** wants a screen where her team sees every chat, can jump in, and she sees how many were rescued and what each costs. Above ₹10 per rescue she needs a story for finance.
- **Karan (TMS)** wants no double bookings. A vendor once retried a reschedule and a courier got the same parcel twice.
- **Customers** reply in Hinglish (Roman script), Hindi script, Tamil or English, and some are abusive. Legal: STOP means never again, and no phone numbers or addresses in third-party AI logs.
- **Brands** pay ₹150 to ₹200 per return and are leaving over RTO rates.

## What the data says (2,000 NDR events, 6 days)
- Reasons: customer not reachable 38%, address issue 23%, future delivery requested 14%, customer refused 13%, COD not ready 12%.
- Every shipment is COD. Median order ₹899, so one return eats roughly a fifth of the order value.
- 51% are already on their second attempt. There is little time left to save them.
- Profile language: Hindi 34%, English 23%, Tamil 13%, blank 31%. The profile is not what customers type (Fatima says the north writes Hinglish), so I read the language from each message.
- Volume is uneven: 74 events on the quietest day, 421 on the busiest. The 30 requests a minute limit matters on the busy day.
- The 300 sample chats include opt-outs, abuse, off-topic and discount demands (70 of 300, about a quarter), so the agent cannot be only a slot booker.

## Pilot goals (4 weeks)
| Metric | Now | Target | How I measure it |
| --- | --- | --- | --- |
| RTO rate, pilot brands | 31% | below 24% | RTOs / failed attempts, against brands left on the phone desk |
| Re-attempt success | not given | above 70% | delivered on the booked attempt / bookings. Needs delivery status from the TMS |
| Median time to resolve | not given | under 2 hours | first message to resolved, from the timeline |
| First contact | after courier marks RTO | within 30 minutes | NDR created to first message |
| Cost per rescue | not given | ₹10 or less | messages plus model calls / rescues. Rates are placeholders until I get quotes |

"Rescued" in the console means a new slot, a fixed address or a prepaid switch was written to the TMS. It is not "delivered", and a prepaid switch only means the payment link was sent. The number will look better than the real one until the TMS reports delivery results.

## What I found by testing the sandbox
- The host in the pack README is not the one that answers. I probed and made it a setting.
- Sending the same Idempotency-Key twice gives one booking event. I build the key from the NDR and the action only, not the date or slot, so a retry after the customer changes their mind still cannot book twice.
- The pincode endpoint says valid and serviceable separately. I check it before writing any address.
- A prepaid switch moves the shipment to a pending-payment state and the TMS sends the link.
- 30 requests a minute is shared by polling and live chats, so polling is capped lower to leave room for customers.

## What I changed after trying real sentences
Typing Hinglish into the agent found things the samples did not:
- "Aaj match kaun jeeta?" was read as "today". "online nahi karunga" switched to prepaid. "messages nahi chahiye" asked to return the order instead of opting out.
- "aaj nhi, shaam" booked today evening. It could also book a slot already over.
- It asked for the day again after a bad pincode. It now asks for what is missing.
- "Aaj se 3 din tak" confused people. It now shows real dates ("Wed 23 Dec to Sat 26 Dec") and names Sunday.
- Dates like "25 ko" and "25/12" were ignored. They work now.
- The sample set hid some of this, because I wrote rules while reading it. Hand-typed sentences are the better test.

## Scope
**In:** chat in four languages, new slot, address fix, prepaid, return to origin, confirm before every write, one reminder then the desk, STOP, console with take-over, report page, per-brand settings.
**Out, on purpose:** real WhatsApp (needs a provider and template approval; web chat now, channel swaps in one place), real phone calls (a Twilio hook exists but is untested on a phone), any discount or refund, changing order contents.

## Risks
| Risk | What I do |
| --- | --- |
| Double booking | Idempotency-Key, write ledger with a unique constraint, test with a TMS that loses replies |
| Wrong reschedule | Nothing is written before a clear yes. Sundays, past slots and dates beyond 3 days are refused |
| Data to an AI vendor | Rules handle most messages. The model sees short, digit-masked text only, never address chats |
| Promising a discount | Every reply is a fixed template, the model never writes to customers |
| TMS slow or down | Retry with backoff, queue the write, tell the customer it is not confirmed |
| Rules miss new wording | Count misses weekly, add rules, hand over after 3 misses |

**If a reschedule goes wrong:** the timeline shows what the customer said, the confirm question, their yes, and the write with its key. Ops can take over from the console and fix it. A wrong booking always traces to a "yes" the customer gave, so the fix is a rule, not a guess.

## Week-1 rollout, what I would watch
Rescue rate by reason, language and brand (report page). First-message delay. Reply rate. Hand-over rate and why. Opt-out and "upset customer" rate (a jump means wording is wrong). Writes stuck as pending. TMS error rate. Cost per rescue. Duplicate bookings, which must stay at zero.

## Questions for the client
- Does the TMS report when a re-attempt succeeds?
- What are the actual hours for morning, afternoon and evening? I assumed they end at 12, 4 and 8 pm.
- Which brands go first, and do their return rules differ?
- Who owns the WhatsApp number and templates, and how long may we keep messages?
