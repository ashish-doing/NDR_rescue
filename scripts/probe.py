"""Run this on YOUR machine against the real sandbox and paste the output back.
It makes a test NDR, books it twice with one key, and shows what the TMS did.
    pip install httpx
    TMS_BASE_URL=https://... python scripts/probe.py
"""
import json
import os
from datetime import datetime, timedelta, timezone

import httpx

base = os.environ["TMS_BASE_URL"]
http = httpx.Client(base_url=base, timeout=20, transport=httpx.HTTPTransport(retries=2))


def call(method, path, **kw):
    for _ in range(6):
        r = http.request(method, path, **kw)
        if r.status_code < 500:
            break
    body = r.text
    if "tenants" in path:
        body = "(hidden: contains your key)"
    print(f"\n### {method} {path} -> {r.status_code}\n{body[:900]}")
    return r


key = call("POST", "/v1/sandbox/tenants", json={"name": "probe"}).json()
print("tenant fields:", list(key))
token = next(v for k, v in key.items() if "key" in k.lower())
http.headers["Authorization"] = f"Bearer {token}"

made = call("POST", "/v1/sandbox/ndr", json={
    "reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en", "customer_name": "Test User"}).json()
awb = made.get("awb") or next(v["awb"] for v in made.values() if isinstance(v, dict))
call("GET", "/v1/ndr", params={"awb": awb})
call("GET", "/v1/ndr", params={"status": "open", "page": 1, "per_page": 2})

day = datetime.now(timezone(timedelta(hours=5, minutes=30))).date() + timedelta(days=1)
if day.weekday() == 6:
    day += timedelta(days=1)
body = {"date": day.isoformat(), "slot": "morning", "note": "probe"}
for _ in range(2):
    call("POST", f"/v1/shipments/{awb}/reattempt", json=body,
         headers={"Idempotency-Key": f"probe-{awb}"})
call("GET", f"/v1/shipments/{awb}")
call("GET", "/v1/pincodes/560038")
call("GET", "/v1/pincodes/999999")
