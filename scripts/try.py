"""Type customer sentences and see what the agent does. No network, no TMS, nothing is written anywhere.
    python scripts/try.py                 # delivery failed because customer was not reachable
    python scripts/try.py ADDRESS_ISSUE   # other reasons: COD_NOT_READY, CUSTOMER_REFUSED, FUTURE_DELIVERY_REQUESTED
Commands: /new starts a fresh chat, /quit exits. Pincodes starting with 9 are treated as not serviceable.
"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import agent  # noqa: E402
from app.replies import say  # noqa: E402

reason = sys.argv[1] if len(sys.argv) > 1 else "CUSTOMER_NOT_REACHABLE"


def fresh():
    conv = {"state": "open", "language": "en", "reason": reason, "data": {}}
    print("\nnew chat, reason:", reason)
    return conv


conv = fresh()
while True:
    try:
        text = input("customer> ").strip()
    except (EOFError, KeyboardInterrupt):
        break
    if text == "/quit":
        break
    if text == "/new":
        conv = fresh()
        continue
    if not text:
        continue
    now = datetime.now(timezone(timedelta(hours=5, minutes=30)))     # real IST time, like the live app
    turn = agent.handle(conv, text, now.date(), pincode_ok=lambda p: not p.startswith("9"), hour=now.hour)
    for r in turn.replies:
        print("  bot:", r)
    if not turn.replies:
        print("  bot: (says nothing)")
    if turn.action:
        print("  WRITE TO TMS:", turn.action)
    print(f"  [state={conv['state']} lang={conv['language']}]")
