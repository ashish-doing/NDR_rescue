"""Run every path against the DEPLOYED app and check the result in the TMS.
    python scripts/live_check.py
Each scenario makes its own sandbox key, so no TMS key is needed and STOP affects nothing else.
"""
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import httpx

APP = os.getenv("APP_URL", "https://ndr-rescue.onrender.com")
TMS = os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net")
web = httpx.Client(timeout=120)

# "tomorrow" is a Sunday on Saturdays, so ask for the day after instead.
today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
skip = (today + timedelta(days=1)).weekday() == 6
EN, HING, HI, TA = (("day after tomorrow", "parso", "परसों", "நாளை மறுநாள்") if skip
                    else ("tomorrow", "kal", "कल", "நாளை"))


def tms(method, path, key=None, **kw):
    for _ in range(8):
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        r = web.request(method, TMS + path, headers=headers, **kw)
        if r.status_code == 429:
            time.sleep(float(r.headers.get("Retry-After", 5)))
        elif r.status_code >= 500:
            time.sleep(1)
        else:
            r.raise_for_status()
            return r.json()
    raise RuntimeError(f"TMS kept failing: {path}")


def events(shipment, name):
    return sum(name in e["event"] for e in shipment["timeline"])


def booked(s):
    return s["status"] == "REATTEMPT_SCHEDULED" and events(s, "REATTEMPT_SCHEDULED") == 1


def untouched(s):
    return len(s["timeline"]) == 1


SCENARIOS = [
    ("English slot", "CUSTOMER_NOT_REACHABLE", "en", [f"{EN} evening works", "yes"], booked),
    ("Hinglish slot", "CUSTOMER_NOT_REACHABLE", "en", [f"{HING} subah bhej do", "haan"], booked),
    ("Hindi slot", "FUTURE_DELIVERY_REQUESTED", "hi", [f"{HI} शाम को भेजिए", "हाँ"], booked),
    ("Tamil slot", "CUSTOMER_NOT_REACHABLE", "ta", [f"{TA} மாலை வாருங்கள்", "ஆம், சரி"], booked),
    ("Address, bad pincode first", "ADDRESS_ISSUE", "en",
     ["Flat 302, Shanti Apartments, near SBI ATM, pincode 56003", "Sorry, it is 560038", "yes"],
     lambda s: s["address"]["pincode"] == "560038"),
    ("Switch to prepaid", "COD_NOT_READY", "en", ["send me a UPI link", "yes"],
     lambda s: s["payment_mode"].startswith("PREPAID") and events(s, "PAYMENT_LINK_SENT") == 1),
    ("Return to origin", "CUSTOMER_REFUSED", "en", ["I never ordered this", "yes"],
     lambda s: events(s, "RTO") >= 1),
    ("Discount demand", "CUSTOMER_REFUSED", "en", ["give me 20% discount"], untouched),
    ("Abuse", "CUSTOMER_NOT_REACHABLE", "en", ["you useless idiots"], untouched),
    ("Off topic", "CUSTOMER_NOT_REACHABLE", "en", ["what is the cricket score"], untouched),
    ("STOP", "CUSTOMER_NOT_REACHABLE", "en", ["STOP", "tomorrow evening"],
     lambda s: s["opted_out"] is True),
    ("Refusal is not booked", "CUSTOMER_NOT_REACHABLE", "en", [f"{EN} evening works", "bilkul nahi"], untouched),
    ("Soft opt-out", "CUSTOMER_NOT_REACHABLE", "en", ["please leave me alone"], lambda s: s["opted_out"] is True),
]


def run(reason, language, messages):
    key = tms("POST", "/v1/sandbox/tenants", json={"name": "live-check"})["api_key"]
    awb = tms("POST", "/v1/sandbox/ndr", key, json={
        "reason_code": reason, "language": language, "customer_name": "Test User"})["awb"]
    r = web.post(f"{APP}/api/eval/conversations", json={"awb": awb, "tms_api_key": key})
    r.raise_for_status()
    conversation = r.json()
    chat = [("bot", m["text"]) for m in conversation["messages"]]
    for text in messages:
        r = web.post(f"{APP}/api/eval/conversations/{conversation['conversation_id']}/messages",
                     json={"text": text})
        r.raise_for_status()
        chat += [("you", text)] + [("bot", m["text"]) for m in r.json()["messages"]]
    return chat, tms("GET", f"/v1/shipments/{awb}", key)


failed = 0
for name, reason, language, messages, check in SCENARIOS:
    try:
        chat, shipment = run(reason, language, messages)
        ok = check(shipment)
    except Exception as e:
        chat, shipment, ok = [], f"{type(e).__name__}: {e}", False
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
    if not ok:
        failed += 1
        for who, text in chat:
            print(f"      {who}: {text}")
        print(f"      TMS: {shipment}")
print(f"\n{len(SCENARIOS) - failed}/{len(SCENARIOS)} passed")
sys.exit(1 if failed else 0)
