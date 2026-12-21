# NDR Rescue

Chats with customers whose cash-on-delivery order failed, confirms what they want,
and writes it back to the transport system (TMS).

## Run it
    pip install -r requirements.txt
    cp .env.example .env        # fill in the values
    set -a; . ./.env; set +a    # PowerShell: set each as $env:NAME="value"
    uvicorn app.main:app --reload

Console: http://localhost:8000 (login: OPS_USER / OPS_PASS). Each conversation has a customer chat link.

## Test
    python -m pytest
    python scripts/eval.py data/sample_conversations.jsonl

## Deploy (Render)
New Web Service, connect the repo, runtime Docker, add the variables from `.env.example`.
Use a Neon connection string for DATABASE_URL.

## Feature status
| Item | State |
| --- | --- |
| TMS client: retries, rate limit, pagination, idempotency | Failure tests on a fake TMS; repeat-key booking checked on the sandbox (21 Dec) |
| Agent in English, Hinglish, Hindi, Tamil | Rules; 300/300 on the samples they were written from |
| Write-back, ledger, timeline | Tested against a fake TMS only |
| Console, takeover, metrics | Built, not yet checked in a browser |
| Full conversation against the sandbox, live deployment | Not done |
| Brand config (allowed actions, languages) | Built; tone not done |
| Cost per rescue, voice | Not done |

## AI usage log
- 21 Dec: Claude designed the approach with me and wrote the first version of the code, tests and docs.
