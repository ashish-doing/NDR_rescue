# NDR Rescue

Chats with customers whose cash-on-delivery order failed, confirms what they want,
and writes it back to the transport system (TMS).

## Run it
    pip install -r requirements.txt
    cp .env.example .env        # fill in the values
    set -a; . ./.env; set +a    # PowerShell: set each as $env:NAME="value"
    uvicorn app.main:app --reload

Console: http://localhost:8000 (login: OPS_USER / OPS_PASS). Each conversation has a customer chat link.

## Live demo
https://ndr-rescue.onrender.com

Test login (console): user `ops`, password `<ADD BEFORE SUBMITTING>`

## Test
    python -m pytest
    python scripts/eval.py data/sample_conversations.jsonl
    python scripts/live_check.py        # runs every path against the live app and the TMS sandbox

## Deploy (Render)
New Web Service, connect the repo, runtime Docker, add the variables from `.env.example`.
Use a Neon connection string for DATABASE_URL. Point an uptime monitor at `/health`.

## Feature status
| Item | State |
| --- | --- |
| TMS client: retries, rate limit, pagination, idempotency | Built; failure cases tested on a fake TMS |
| Agent in English, Hinglish, Hindi, Tamil | Rules; samples 300/300 (rules were written from them) |
| Write-back and timeline | Reschedule checked live on 21 Dec; other paths: see live_check |
| One reminder, then ops | Tested locally |
| Ops console, takeover, metrics | Built |
| Brand config: actions, languages, formal tone | Built |
| Cost per rescue | Estimate from placeholder rates (MSG_COST_INR, LLM_CALL_COST_INR) |
| Pincode serviceability check, Hindi and Tamil script replies | Built |
| LLM fallback (Groq) | Built, off unless LLM_API_KEY and LLM_MODEL are set |
| Voice call | Not built |

## AI usage log
- 21 Dec: Claude designed the approach with me, wrote the code, tests and docs, and pushed some commits. I ran the sandbox probe and the deployment.
