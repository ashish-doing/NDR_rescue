"""Make fresh sandbox shipments for recording the demo, one per clip, and print their AWBs.
    python scripts/demo_seed.py          # one shipment per clip
    python scripts/demo_seed.py stop     # only a fresh one for the STOP clip
Reads TMS_API_KEY (the key the deployed app uses) from the environment or .env, so the chats show up in the console.
Paste each AWB into the console's "Start conversation" box. Nothing is written to the app here.
"""
import os
import time
from pathlib import Path

import httpx

TMS = os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net")
key = os.getenv("TMS_API_KEY")
env = Path(__file__).resolve().parents[1] / ".env"
if not key and env.exists():
    for line in env.read_text(encoding="utf-8").splitlines():
        if line.startswith("TMS_API_KEY="):
            key = line.split("=", 1)[1].strip().strip('"\'')
if not key:
    raise SystemExit("Set TMS_API_KEY (the key the live app uses) in the environment or .env")

CLIPS = [
    ("Clip 3  Hinglish rescue", "CUSTOMER_NOT_REACHABLE", "hinglish", "parso shaam ko bhej do -> haan"),
    ("Clip 4a Hindi + status", "CUSTOMER_NOT_REACHABLE", "hi", "type in Devanagari, then ask for status"),
    ("Clip 4b Tamil", "CUSTOMER_NOT_REACHABLE", "ta", "reply in Tamil, tap the speaker"),
    ("Clip 4c Telugu", "FUTURE_DELIVERY_REQUESTED", "te", "reply in Telugu"),
    ("Clip 5  Address fix", "ADDRESS_ISSUE", "en", "new address, 6 digit pincode, confirm"),
    ("Clip 6a Discount", "CUSTOMER_REFUSED", "en", "give me 20% discount"),
    ("Clip 6b Refusal at confirm", "CUSTOMER_NOT_REACHABLE", "en", "tomorrow evening -> ji nahi (nothing written)"),
    ("Clip 7  Ops desk", "CUSTOMER_REFUSED", "en", "Take over -> Book re-attempt, then Return order"),
    ("Clip 9  STOP (record last)", "CUSTOMER_NOT_REACHABLE", "en", "please leave me alone"),
]
import sys
if len(sys.argv) > 1 and sys.argv[1] == "stop":      # just a fresh shipment for the STOP clip
    CLIPS = [c for c in CLIPS if "STOP" in c[0]]
for name, reason, lang, note in CLIPS:
    for _ in range(6):
        r = httpx.post(f"{TMS}/v1/sandbox/ndr", headers={"Authorization": f"Bearer {key}"}, timeout=60,
                       json={"reason_code": reason, "language": lang, "customer_name": "Demo Customer"})
        if r.status_code == 429:
            time.sleep(float(r.headers.get("Retry-After", 5)))
            continue
        break
    print(f"{name:30} {r.json().get('awb') if r.is_success else 'FAILED ' + str(r.status_code)}   {note}")
