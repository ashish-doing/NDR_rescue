"""A fake TMS for local end-to-end runs, shaped like the sandbox.
    python tests/fake_tms.py            # port 9101
    FLAKY=1 python tests/fake_tms.py    # 20% random 500s, and 20% of writes succeed but the reply is lost
Limit 30 calls a minute per key (429 + Retry-After). Repeated Idempotency-Keys are answered from memory.
"""
import os
import random
import time
import uuid
from datetime import datetime, timedelta, timezone

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

FLAKY = os.getenv("FLAKY") == "1"
IST = timezone(timedelta(hours=5, minutes=30))
app = FastAPI()
tenants, seen_keys, history = {}, {}, {}
stats = {"writes_applied": 0, "replies_lost": 0, "errors": 0}


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@app.middleware("http")
async def trouble(request: Request, call_next):
    path = request.url.path
    if not path.startswith("/v1/") or path == "/v1/sandbox/tenants":
        return await call_next(request)
    key = request.headers.get("authorization", "").removeprefix("Bearer ")
    if key not in tenants:
        return JSONResponse({"error": "bad key"}, 401)
    now = time.monotonic()
    recent = [t for t in history.get(key, []) if now - t < 60]
    history[key] = recent
    if len(recent) >= 30:
        return JSONResponse({"error": "rate limit"}, 429, headers={"Retry-After": "3"})
    recent.append(now)
    if FLAKY and random.random() < 0.2:
        stats["errors"] += 1
        return JSONResponse({"error": "random failure"}, 500)
    response = await call_next(request)
    if FLAKY and request.method == "POST" and not path.startswith("/v1/sandbox") and random.random() < 0.2:
        stats["replies_lost"] += 1                     # the write happened; the answer never arrives
        return JSONResponse({"error": "gateway timeout"}, 500)
    return response


def tenant(request):
    return tenants[request.headers["authorization"].removeprefix("Bearer ")]


def view(s):
    return {k: s[k] for k in ("awb", "status", "payment_mode", "address", "opted_out")} | {
        "next_attempt": s["next_attempt"], "payment_link": s["payment_link"]}


async def write(request, apply):
    """Runs `apply` once per Idempotency-Key, like the real TMS."""
    body = await request.json()
    key = request.headers.get("authorization", "") + request.headers.get("idempotency-key", "")
    if request.headers.get("idempotency-key") and key in seen_keys:
        return seen_keys[key]
    s = tenant(request)["shipments"].get(request.path_params["awb"])
    if not s:
        return JSONResponse({"error": "no such shipment"}, 404)
    result = apply(s, body)
    if isinstance(result, JSONResponse):
        return result
    stats["writes_applied"] += 1
    answer = view(s)
    if request.headers.get("idempotency-key"):
        seen_keys[key] = answer
    return answer


def event(s, name, detail):
    s["timeline"].append({"at": stamp(), "event": name, "detail": detail})


@app.post("/v1/sandbox/tenants", status_code=201)
async def new_tenant():
    key = "sk_" + uuid.uuid4().hex
    tenants[key] = {"shipments": {}, "ndrs": []}
    return {"tenant_id": uuid.uuid4().hex[:8], "api_key": key, "ndr_events": 0}


@app.post("/v1/sandbox/ndr", status_code=201)
async def new_ndr(request: Request):
    body, t = await request.json(), tenant(request)
    awb = "DLVS" + uuid.uuid4().hex[:8].upper()
    ndr = {"ndr_id": "NDR" + awb[4:], "awb": awb, "brand": random.choice(["Wakefit", "Plum", "boAt", "Lenskart Lite"]),
           "reason_code": body["reason_code"], "courier_remark": "test", "attempt_no": 1, "attempted_at": stamp(),
           "payment_mode": "COD", "cod_amount": 399,
           "customer": {"name": body.get("customer_name", "Test User"), "phone": "9" + str(random.randint(10**8, 10**9 - 1)),
                        "preferred_language": body.get("language")},
           "address": {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"}, "items": []}
    t["ndrs"].append(ndr)
    t["shipments"][awb] = {"awb": awb, "brand": ndr["brand"], "status": "NDR", "payment_mode": "COD", "address": ndr["address"],
                           "next_attempt": None, "opted_out": False, "payment_link": None,
                           "timeline": [{"at": ndr["attempted_at"], "event": "DELIVERY_FAILED", "detail": body["reason_code"]}]}
    return ndr


@app.get("/v1/ndr")
async def list_ndr(request: Request, awb: str = "", page: int = 1, per_page: int = 50):
    items = [n for n in tenant(request)["ndrs"] if not awb or n["awb"] == awb]
    chunk = items[(page - 1) * per_page: page * per_page]
    return {"data": chunk, "page": page, "per_page": per_page, "total": len(items),
            "next_page": page + 1 if page * per_page < len(items) else None}


@app.get("/v1/shipments/{awb}")
async def get_shipment(request: Request, awb: str):
    s = tenant(request)["shipments"].get(awb)
    return view(s) | {"brand": s["brand"], "timeline": s["timeline"]} if s else JSONResponse({"error": "no such shipment"}, 404)


@app.get("/v1/pincodes/{pin}")
async def pincode(pin: str):
    valid = len(pin) == 6 and pin.isdigit()
    return {"pincode": pin, "valid": valid, "serviceable": valid and not pin.startswith("9")}


@app.post("/v1/shipments/{awb}/reattempt")
async def reattempt(request: Request, awb: str):
    def apply(s, b):
        today = datetime.now(IST).date()
        day = datetime.strptime(b["date"], "%Y-%m-%d").date()
        if not today <= day <= today + timedelta(days=3) or day.weekday() == 6 or b["slot"] not in ("morning", "afternoon", "evening"):
            return JSONResponse({"error": "bad date or slot"}, 422)
        s["status"], s["next_attempt"] = "REATTEMPT_SCHEDULED", {"date": b["date"], "slot": b["slot"]}
        event(s, "REATTEMPT_SCHEDULED", f"{b['date']} {b['slot']}: {b.get('note', '')}")
    return await write(request, apply)


@app.post("/v1/shipments/{awb}/address")
async def address(request: Request, awb: str):
    def apply(s, b):
        if len(b["pincode"]) != 6 or b["pincode"].startswith("9"):
            return JSONResponse({"error": "pincode not serviceable"}, 422)
        s["address"] = {"line1": b["line1"], "landmark": b.get("landmark", ""), "city": b["city"], "pincode": b["pincode"]}
        event(s, "ADDRESS_UPDATED", b["pincode"])
    return await write(request, apply)


@app.post("/v1/shipments/{awb}/payment-mode")
async def payment(request: Request, awb: str):
    def apply(s, b):
        s["payment_mode"], s["payment_link"] = "PREPAID_PENDING", f"https://pay.example/{s['awb']}"
        event(s, "PAYMENT_LINK_SENT", s["payment_link"])
    return await write(request, apply)


@app.post("/v1/shipments/{awb}/rto")
async def rto(request: Request, awb: str):
    def apply(s, b):
        s["status"] = "RTO_CONFIRMED"
        event(s, "RTO_CONFIRMED", b.get("reason", ""))
    return await write(request, apply)


@app.post("/v1/shipments/{awb}/opt-out")
async def opt_out(request: Request, awb: str):
    def apply(s, b):
        s["opted_out"] = True
        event(s, "OPTED_OUT", "")
    return await write(request, apply)


@app.get("/stats")
async def get_stats():
    return stats


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PORT", "9101")), log_level="warning")
