# Discovery note: NDR rescue pilot

## Who and what
- **NDR desk** (40 people, Gurugram, lead Fatima) phones failed-delivery customers from a spreadsheet and reaches about 35%, usually after the courier has marked the parcel for return.
- **Ritu (ops head)** wants one screen to see every chat, jump in, and see how many were rescued. Above ₹10 per rescue she needs a story for finance.
- **Karan (TMS)** wants no double bookings. A vendor once retried a reschedule and a courier got the same parcel twice.
- **Customers** write Hinglish, Hindi script, Tamil or English, and some are abusive. Legal: STOP means never again, and no phone numbers or addresses in third-party AI logs.
- **Brands** pay ₹150 to ₹200 per return and are leaving over RTO rates.

## What the data says (2,000 NDR events, 6 days)
- Reasons: customer not reachable 38%, address issue 23%, future delivery 14%, refused 13%, COD not ready 12%.
- All COD, median order ₹899, so one return costs about a fifth of the order. 51% are already on attempt two.
- Profile language: Hindi 34%, English 23%, Tamil 13%, blank 31%. Customers do not type what their profile says (Fatima: the north writes Hinglish), so I read language from each message.
- Busiest day had 421 events, quietest 74. The 30 requests a minute limit matters on the busy day.
- About a quarter of the 300 sample chats are opt-outs, abuse, off-topic or discount demands, so this cannot be only a slot booker.

## Pilot goals (4 weeks)
| Metric | Now | Target | How I measure it |
| --- | --- | --- | --- |
| RTO rate, pilot brands | 31% | below 24% | RTOs / failed attempts, against brands left on the phone desk |
| Re-attempt success | not given | above 70% | delivered on the booked attempt / bookings (needs delivery status from the TMS) |
| Median time to resolve | not given | under 2 hours | first message to resolved, from the timeline |
| First contact | after RTO is marked | within 30 min | NDR created to first message |
| Cost per rescue | not given | ₹10 or less | messages plus model calls / rescues (placeholder rates) |

"Rescued" means a new slot, fixed address or prepaid switch was written to the TMS. It is not "delivered", and a prepaid switch only means the link was sent. The number will flatter the truth until the TMS reports delivery results.

## Found by testing
**The sandbox:** the host in the pack README is not the one that answers, so it is a setting. The same Idempotency-Key twice gives one booking, and I build the key from the NDR and action only (not date or slot) so a retry after a change of mind cannot book twice. The pincode endpoint gives valid and serviceable separately, so I check it before any address write. The 30 requests a minute is shared, so polling is capped to leave room for live chats.

**My own agent**, once I typed real sentences:
- "Aaj match kaun jeeta?" was read as today. "online nahi karunga" switched to prepaid. "messages nahi chahiye" asked to return the order instead of opting out.
- "aaj nhi, shaam" booked today evening, and it could book a slot already over.
- "Aaj se 3 din tak" confused people. Replies now show real dates ("Wed 23 Dec to Sat 26 Dec") and name Sunday. "25 ko" and "25/12" now work. After a bad pincode it asks for the pincode, not the day again.
- The samples hid most of this because I wrote rules while reading them.

## Scope
**In:** chat in five languages (English, Hinglish, Hindi, Tamil, Telugu), new slot, address fix, prepaid, return to origin, confirm before every write, one reminder then the desk, STOP, console with take-over and a report page, per-brand settings.
**Out, on purpose:** real WhatsApp (needs a provider and template approval; the channel is one small swap), real phone calls (a Twilio hook exists, untested on a phone), any discount or refund, changing order contents.

## Risks
| Risk | What I do |
| --- | --- |
| Double booking | Idempotency-Key, write ledger with a unique constraint, test with a TMS that loses replies |
| Wrong reschedule | Nothing is written before a clear yes. Sundays, past slots and dates beyond 3 days are refused |
| Data to an AI vendor | Rules read most messages. The model sees short, digit-masked text only, never address chats |
| Promising a discount | Every reply is a fixed template; the model never writes to customers |
| TMS slow or down | Retry with backoff, queue the write, tell the customer it is not confirmed |
| Rules miss new wording | Count misses weekly, add rules, hand over after 3 misses |

**If a reschedule goes wrong:** the timeline shows the customer's words, the confirm question, their yes and the write with its key. Ops can take over and fix it.

## Week 1: what I would watch
Rescue rate by reason, language and brand. First-message delay. Reply rate. Hand-over rate and why. Opt-out and "upset customer" rate (a jump means the wording is wrong). Writes stuck pending. TMS errors. Cost per rescue. Duplicate bookings, which must be zero.

## Questions for the client
- Does the TMS report when a re-attempt succeeds?
- What are the real hours for morning, afternoon, evening? I assumed they end at 12, 4 and 8 pm.
- Which brands go first, and do their return rules differ?
- Who owns the WhatsApp number and templates, and how long may we keep messages?
