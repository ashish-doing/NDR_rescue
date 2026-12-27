"""The web app: eval hooks, customer chat, ops console and the background worker."""
import asyncio
import hashlib
import hmac
import logging
import time
import secrets
import statistics
from contextlib import asynccontextmanager
from pathlib import Path

from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel
from sqlalchemy import func, select

from app import brands, config, guard, replies, service, voice
from app.security import digest, mask
from app.db import conversations, engine, events, writes
from app.tms import TMSError, TMSUnavailable

log = logging.getLogger("ndr")
STATIC = Path(__file__).parent / "static"


async def worker():
    while True:
        try:
            busy = await service.tick()
        except Exception as e:                 # keep the worker alive; no PII in logs
            log.error("worker failed: %s", type(e).__name__)
            busy = True
        if not busy:                           # sleep fully so the database can sleep too
            service.work.clear()
            await service.work.wait()
        await asyncio.sleep(60)


async def poll_once():
    """Start chats for new NDRs, but never more than POLL_LIMIT chats in total (survives restarts)."""
    tenant = digest(config.TMS_API_KEY)
    async for ndr in service.client_for(config.TMS_API_KEY).open_ndrs():
        with engine.begin() as db:
            total = db.execute(select(func.count()).select_from(conversations)
                               .where(conversations.c.tenant == tenant)).scalar()
            known = db.execute(select(conversations.c.id).where(conversations.c.awb == ndr["awb"])).first()
        if total >= config.POLL_LIMIT:               # never blast 2,000 people
            return
        if not known:
            await service.start(ndr["awb"], config.TMS_API_KEY)


async def poller():
    while True:
        try:
            await poll_once()
        except Exception as e:
            log.error("poll failed: %s", type(e).__name__)
        await asyncio.sleep(300)


@asynccontextmanager
async def lifespan(_):
    if config.SECRET_KEY == "dev-only-change-me" and (config.OPS_PASS or config.OPS_USERS):
        log.warning("SECRET_KEY is the default. Anyone can forge a console login. Set a long random SECRET_KEY.")
    tasks = [asyncio.create_task(worker())]
    if config.POLL and config.TMS_API_KEY:
        tasks.append(asyncio.create_task(poller()))
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="NDR Rescue", lifespan=lifespan)


PRIVATE = ("/console", "/report", "/login", "/api/ops", "/api/login", "/api/logout", "/chat/", "/api/chat/")
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


@app.middleware("http")
async def safety_headers(request: Request, call_next):
    path = request.url.path
    if request.method == "POST" and path.startswith(("/api/ops", "/api/login", "/api/logout")):
        origin = request.headers.get("origin")      # a page on another site must not be able to act as a signed-in person
        if origin and origin.split("://", 1)[-1] != request.headers.get("host"):
            return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
    response = await call_next(request)
    h = response.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["Referrer-Policy"] = "no-referrer"
    h["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self)"
    h["X-Frame-Options"] = "DENY"
    if not path.startswith(("/docs", "/redoc", "/openapi.json")):
        h["Content-Security-Policy"] = CSP
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        h["Strict-Transport-Security"] = "max-age=31536000"
    if path.startswith(PRIVATE):
        h["Cache-Control"] = "no-store"             # nothing private stays in a shared or back-button cache
        h["X-Robots-Tag"] = "noindex, nofollow"
    return response


@app.exception_handler(TMSError)
async def tms_error(_, e):
    return JSONResponse({"detail": f"TMS error {e.status}"}, status_code=502)


@app.exception_handler(TMSUnavailable)
async def tms_down(_, e):
    return JSONResponse({"detail": "TMS unavailable"}, status_code=503)


class Start(BaseModel):
    awb: str
    tms_api_key: str


class Message(BaseModel):
    text: str


def wrap(texts):
    return [{"text": t} for t in texts]


def hooks_on():
    if not config.EVAL_HOOKS:
        raise HTTPException(404)


@app.post("/api/eval/conversations", dependencies=[Depends(hooks_on)])
async def eval_start(body: Start):
    if not (body.tms_api_key.isascii() and body.tms_api_key.isprintable() and 0 < len(body.tms_api_key.strip()) <= 200
            and 0 < len(body.awb.strip()) <= 64):
        raise HTTPException(422, "tms_api_key or awb is not valid")      # an odd key would break the Authorization header
    conv_id, messages = await service.start(body.awb, body.tms_api_key)
    return {"conversation_id": conv_id, "messages": wrap(messages)}


@app.post("/api/eval/conversations/{conv_id}/messages", dependencies=[Depends(hooks_on)])
async def eval_message(conv_id: str, body: Message):
    replies = await service.receive(conv_id, body.text[:1000])        # same cap as the customer chat
    if replies is None:
        raise HTTPException(404)
    return {"messages": wrap(replies)}


# ---- customer chat: the long random conversation id is the access token ----
def timeline(conv_id, kinds=None):
    query = select(events).where(events.c.conversation_id == conv_id).order_by(events.c.id)
    if kinds:
        query = query.where(events.c.kind.in_(kinds))
    with engine.begin() as db:
        return [dict(r) for r in db.execute(query).mappings()]


@app.get("/chat/{conv_id}")
def chat_page(conv_id: str):
    return FileResponse(STATIC / "chat.html")


chat_limit = guard.Window(20, 60)         # messages per chat per minute
ip_limit = guard.Window(60, 60)           # messages per address per minute
login_fails = guard.Window(8, 600)        # wrong console passwords per address per 10 minutes


def chat_alive(conv_id):
    """Customer links stop working after CHAT_TTL_HOURS."""
    conv = service.load(conv_id)
    if not conv:
        raise HTTPException(404)
    made = conv["created_at"]
    made = made if made.tzinfo else made.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - made > timedelta(hours=config.CHAT_TTL_HOURS):
        raise HTTPException(410, "This chat link has expired")


@app.get("/api/chat/{conv_id}")
def chat_history(conv_id: str):
    chat_alive(conv_id)
    return timeline(conv_id, ["bot", "customer", "ops"])


@app.get("/api/chat/{conv_id}/info")
def chat_info(conv_id: str):
    conv = service.load(conv_id)
    if not conv:
        raise HTTPException(404)
    brand = conv["data"]["brand"]
    chosen = brands.settings(brand)
    return {"name": chosen.get("display_name", brand), "color": brands.safe_color(chosen.get("color")),
            "language": conv["language"], "languages": conv["data"].get("languages", ["en"]),
            "strip": replies.strip(conv["state"], conv["language"], conv["data"].get("booked"))}


EVENT_NAMES = {"DELIVERY_FAILED": "Delivery attempt failed", "REATTEMPT_SCHEDULED": "Re-delivery booked",
               "ADDRESS_UPDATED": "Address updated", "RTO_INITIATED": "Return started", "PAYMENT_MODE_CHANGED": "Switched to online payment"}


def _plain(detail):
    """CUSTOMER_NOT_REACHABLE becomes "customer not reachable"; free text stays as it is."""
    detail = detail or ""
    return detail.replace("_", " ").lower() if detail.replace("_", "").isupper() else detail


@app.get("/api/chat/{conv_id}/track")
async def chat_track(conv_id: str):
    """The shipment's own timeline from the TMS, so the customer sees what is booked and what happened."""
    chat_alive(conv_id)
    conv = service.load(conv_id)
    try:
        ship = await service.client_for(service.decrypt(conv["key_enc"])).shipment(conv["awb"])
    except (TMSError, TMSUnavailable):
        raise HTTPException(502, "Tracking is not available right now")
    return [{"at": e.get("at"), "event": EVENT_NAMES.get(e.get("event"), str(e.get("event", "")).replace("_", " ").capitalize()),
             "detail": _plain(e.get("detail"))} for e in ship.get("timeline", [])]


class Language(BaseModel):
    lang: str


@app.post("/api/chat/{conv_id}/language")
async def chat_language(conv_id: str, body: Language):
    chat_alive(conv_id)
    async with service.locks[conv_id]:
        conv = service.load(conv_id)
        if body.lang not in conv["data"].get("languages", ["en"]):
            raise HTTPException(400, "This brand does not offer that language")
        conv["language"] = body.lang
        service.save(conv)
    return {"ok": True}


@app.post("/api/chat/{conv_id}")
async def chat_send(conv_id: str, body: Message, request: Request):
    chat_alive(conv_id)
    if not (chat_limit.check(conv_id) and ip_limit.check(guard.client_ip(request))):
        raise HTTPException(429, "Too many messages, slow down")
    if await service.receive(conv_id, body.text[:1000]) is None:
        raise HTTPException(404)
    return {"ok": True}


# ---- ops console: password protected ----
basic = HTTPBasic(auto_error=False)
SESSION_SECONDS = 12 * 3600


def ops_users():
    users = {}
    for pair in config.OPS_USERS.split(","):
        if ":" in pair:
            name, password = pair.strip().split(":", 1)
            users[name] = password
    if config.OPS_PASS:
        users.setdefault(config.OPS_USER, config.OPS_PASS)
    return users


revoked = set()                 # session ids that were signed out (kept in memory; a restart only matters for a stolen cookie)


def _sign(user, expires, sid):
    return hmac.new(config.SECRET_KEY.encode(), f"session|{user}|{expires}|{sid}".encode(), hashlib.sha256).hexdigest()


def session_parts(request: Request):
    try:
        user, expires, sid, sig = request.cookies.get("ndr_session", "").rsplit("|", 3)
        if int(expires) > time.time() and hmac.compare_digest(sig.encode(), _sign(user, expires, sid).encode()):
            return user, sid
    except (ValueError, TypeError, UnicodeError):
        pass
    return None, None


def session_user(request: Request):
    """The name in a valid, unexpired, not signed-out login cookie, else None."""
    user, sid = session_parts(request)
    return user if user and sid not in revoked and user in ops_users() else None


def ops(request: Request, c: HTTPBasicCredentials | None = Depends(basic)):
    """Returns the name of the ops person, from the login cookie or from Basic auth (scripts, curl).
    Eight wrong tries from one address lock it for ten minutes."""
    ip = guard.client_ip(request)
    if login_fails.blocked(ip):
        raise HTTPException(429, "Too many wrong passwords, try later")
    user = session_user(request)
    if user:
        return user
    password = ops_users().get(c.username) if c else None
    if c is None or password is None or not secrets.compare_digest(c.password.encode(), password.encode()):
        if c is not None:
            login_fails.check(ip)
        raise HTTPException(401, "Sign in first")      # no WWW-Authenticate: browsers must not show their own popup
    return c.username


def page(file):
    """A protected page. Only the login cookie opens it, never a password the browser remembered,
    so signing out really signs out. Everyone else goes to the login form."""
    def view(request: Request):
        if login_fails.blocked(guard.client_ip(request)):
            raise HTTPException(429, "Too many wrong passwords, try later")
        if not session_user(request):
            return RedirectResponse(f"/login?next=/{file.removesuffix('.html')}", status_code=303)
        return FileResponse(STATIC / file)
    return view


class Login(BaseModel):
    username: str
    password: str


@app.get("/login")
def login_page():
    return FileResponse(STATIC / "login.html")


@app.post("/api/login")
def login(body: Login, request: Request):
    ip = guard.client_ip(request)
    if login_fails.blocked(ip):
        raise HTTPException(429, "Too many wrong passwords, try later")
    password = ops_users().get(body.username.strip())
    if password is None or not secrets.compare_digest(body.password.encode(), password.encode()):
        login_fails.check(ip)
        raise HTTPException(401, "Wrong name or password")
    user = body.username.strip()
    expires = int(time.time()) + SESSION_SECONDS
    sid = secrets.token_hex(8)
    reply = JSONResponse({"user": user})
    reply.set_cookie("ndr_session", f"{user}|{expires}|{sid}|{_sign(user, expires, sid)}", max_age=SESSION_SECONDS,
                     httponly=True, samesite="lax", secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https")
    return reply


@app.post("/api/logout")
def logout(request: Request):
    _, sid = session_parts(request)
    if sid:
        if len(revoked) > 5000:
            revoked.clear()
        revoked.add(sid)                    # the old cookie stops working even if someone kept a copy
    reply = JSONResponse({"ok": True})
    reply.delete_cookie("ndr_session")
    return reply


@app.get("/api/ops/me")
def me(who: str = Depends(ops)):
    return {"user": who, "name": who.capitalize()}


app.get("/console")(page("console.html"))


@app.get("/api/ops/config", dependencies=[Depends(ops)])
def console_config():
    return {"product": config.PRODUCT_NAME, "tagline": config.PRODUCT_TAGLINE,
            "accent": brands.safe_color(config.ACCENT),
            "calls": bool(config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and config.TWILIO_FROM and config.PUBLIC_URL)}


@app.get("/api/ops/conversations", dependencies=[Depends(ops)])
def list_conversations(state: str = "", reason: str = ""):
    """Newest first, except chats waiting for a person, which come first. `handoff` says why the chat reached the desk."""
    c = conversations.c
    query = select(c.id, c.awb, c.state, c.reason, c.language, c.created_at, c.data).order_by(c.created_at.desc()).limit(200)
    if state:
        query = query.where(c.state == state)
    if reason:
        query = query.where(c.reason == reason)
    with engine.begin() as db:
        rows = [dict(r) for r in db.execute(query).mappings()]
    for row in rows:
        data = row.pop("data") or {}
        row["handoff"] = data.get("handoff")
        row["waiting"] = row["state"] == "human" and not data.get("ops")      # nobody from the team has answered yet
    return sorted(rows, key=lambda r: not r["waiting"])                       # stable: waiting first, then newest


@app.get("/api/ops/conversations/{conv_id}", dependencies=[Depends(ops)])
def one_conversation(conv_id: str):
    return timeline(conv_id)


@app.get("/api/ops/conversations/{conv_id}/shipment", dependencies=[Depends(ops)])
async def ops_shipment(conv_id: str):
    """What the desk needs to serve the customer: writes sent or waiting, and the TMS's own view of the order, live."""
    conv = service.load(conv_id)
    if not conv:
        raise HTTPException(404)
    with engine.begin() as db:
        rows = db.execute(select(writes.c.action, writes.c.status, writes.c.payload).where(
            writes.c.tenant == conv["tenant"], writes.c.ndr_id == conv["data"].get("ndr_id")).order_by(writes.c.id)).all()
    live = None
    try:
        ship = await service.client_for(service.decrypt(conv["key_enc"])).shipment(conv["awb"])
        live = {"status": ship.get("status"), "payment_mode": ship.get("payment_mode"), "next_attempt": ship.get("next_attempt"),
                "address": ship.get("address"), "opted_out": ship.get("opted_out"), "timeline": ship.get("timeline", [])[-6:]}
    except (TMSError, TMSUnavailable):
        pass                                          # the panel says the TMS could not be reached
    return {"writes": [{"action": a, "status": st, "payload": p} for a, st, p in rows], "live": live,
            "queued": any(st == "pending" and a != "opt_out" for a, st, _ in rows), "state": conv["state"]}


class OpsAction(BaseModel):
    action: str
    date: str = ""
    slot: str = ""
    reason: str = ""


@app.post("/api/ops/conversations/{conv_id}/actions")
async def ops_action(conv_id: str, body: OpsAction, who: str = Depends(ops)):
    """Serve a customer request from the desk: cancel a booking that is still waiting, book a re-attempt, or return the order.
    Goes through the same ledger, lock and idempotency key as the agent, and the customer is told in their language."""
    async with service.locks[conv_id]:
        conv = service.load(conv_id)
        if not conv:
            raise HTTPException(404)
        if conv["state"] == "opted_out":
            raise HTTPException(409, "this customer opted out; nothing can be sent")
        if body.action == "cancel_queued":
            cancelled = await service.cancel_pending(conv, f"{who} cancelled it from the console")
            conv["data"] = {k: v for k, v in conv["data"].items() if k != "queued"}
            service.save(conv)
            if not cancelled:
                raise HTTPException(409, "nothing is waiting to be sent")
            if not service.is_opted_out(conv["tenant"], conv["phone_hash"]):      # an opted-out customer is not messaged
                service.log_bot(conv_id, service.say("handoff", conv["language"]), conv["data"]["names"])
                conv["state"] = "human"          # they were promised a call: the chat must sit in the team's queue
                conv["data"] = {**conv["data"], "handoff": f"{who} cancelled the waiting booking"}
                service.save(conv)
            return {"ok": True, "cancelled": cancelled}
        if conv["state"] != "human":
            raise HTTPException(409, "take over the chat first")
        if service.is_opted_out(conv["tenant"], conv["phone_hash"]):          # STOP said in another chat
            raise HTTPException(409, "this customer opted out; nothing can be sent")
        if body.action == "reattempt":
            try:
                day = datetime.strptime(body.date, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(422, "pick a date")
            today = datetime.now(service.IST).date()
            if body.slot not in ("morning", "afternoon", "evening") or not today <= day <= today + timedelta(days=7) or day.weekday() == 6:
                raise HTTPException(422, "pick a slot, and a day from today to 7 days ahead, not a Sunday")
            name, payload = "reattempt", {"date": body.date, "slot": body.slot}
        elif body.action == "rto":
            name, payload = "rto", {"reason": body.reason.strip()[:120] or "customer asked ops to return it"}
        else:
            raise HTTPException(422, "unknown action")
        await service.cancel_pending(conv, f"{who} chose a different action")
        status = await service.write(conv, name, payload)
        service.log(conv_id, "system", f"{who} did {name} from the console: {status}")
        if status == "done":
            conv["data"] = {**{k: v for k, v in conv["data"].items() if k != "queued"}, "booked": [name, payload]}
            service.log_bot(conv_id, service.say(f"done_{name}", conv["language"], **payload), conv["data"]["names"])
        elif status == "pending":
            conv["data"] = {**conv["data"], "queued": [name, payload]}
            service.log_bot(conv_id, service.say("pending", conv["language"]), conv["data"]["names"])
        service.save(conv)
        if status in ("rejected", "duplicate"):
            raise HTTPException(409, "the TMS refused it" if status == "rejected"
                                else "a different change is already recorded for this shipment: change it in the TMS")
        return {"ok": True, "status": status}


@app.post("/api/ops/start/{awb}", dependencies=[Depends(ops)])
async def ops_start(awb: str):
    conv_id, _ = await service.start(awb, config.TMS_API_KEY)
    return {"conversation_id": conv_id}


@app.post("/api/ops/conversations/{conv_id}/takeover")
async def takeover(conv_id: str, who: str = Depends(ops)):
    async with service.locks[conv_id]:
        conv = service.load(conv_id)
        if not conv or conv["state"] == "opted_out":
            raise HTTPException(409, "cannot take over")
        conv["state"] = "human"
        conv["data"] = {**conv["data"], "ops": who}      # a person is on it: no automatic holding replies
        conv["data"].setdefault("handoff", f"{who} took over")
        service.save(conv)
    service.log(conv_id, "system", f"Ops took over ({who})")
    return {"ok": True}


@app.post("/api/ops/conversations/{conv_id}/messages")
async def ops_message(conv_id: str, body: Message, who: str = Depends(ops)):
    async with service.locks[conv_id]:                 # same lock as the customer's messages, so a save cannot overwrite one
        conv = service.load(conv_id)
        if not conv or conv["state"] != "human":
            raise HTTPException(409, "take over first; opted-out customers cannot be messaged")
        service.log(conv_id, "ops", mask(body.text, conv["data"]["names"]))        # phone numbers and emails are not stored in clear
        if not conv["data"].get("ops"):
            conv["data"] = {**conv["data"], "ops": who}
            service.save(conv)
        return {"ok": True}


class Call(BaseModel):
    to: str


@app.post("/api/ops/conversations/{conv_id}/call", dependencies=[Depends(ops)])
async def call_customer(conv_id: str, body: Call):
    if not service.load(conv_id):
        raise HTTPException(404)
    return await voice.place_call(conv_id, body.to)


def pct(part, whole):
    return round(100 * part / whole, 1) if whole else 0


@app.get("/")
def home():
    return FileResponse(STATIC / "landing.html")


@app.get("/ui.css")
def ui_css():
    return FileResponse(STATIC / "ui.css", media_type="text/css")


@app.get("/theme.js")
def theme_js():
    return FileResponse(STATIC / "theme.js", media_type="application/javascript")


@app.get("/api/public")
def public_info():
    """Only what the landing page shows. No secrets, no data."""
    return {"product": config.PRODUCT_NAME, "tagline": config.PRODUCT_TAGLINE, "accent": brands.safe_color(config.ACCENT)}


app.get("/report")(page("report.html"))


@app.get("/api/ops/report", dependencies=[Depends(ops)])
def report():
    """The week-1 view: what was rescued, for whom, and what it cost."""
    with engine.begin() as db:
        convs = db.execute(select(conversations.c.id, conversations.c.state, conversations.c.reason,
                                  conversations.c.language, conversations.c.data)).all()
        contacted_ids = {r[0] for r in db.execute(select(events.c.conversation_id).where(events.c.kind == "bot").distinct())}
        done = db.execute(select(writes.c.conversation_id, writes.c.action).where(writes.c.status == "done")).all()
        count = dict(db.execute(select(events.c.kind, func.count()).group_by(events.c.kind)).all())
    rescued = {c for c, a in done if a in ("reattempt", "address", "prepaid")}
    returned = {c for c, a in done if a == "rto"} - rescued
    rows = [c for c in convs if c[0] in contacted_ids]

    def split(pick):
        groups = {}
        for c in rows:
            g = groups.setdefault(pick(c), [0, 0])
            g[0] += 1
            g[1] += c[0] in rescued
        return sorted(({"key": k, "contacted": v[0], "rescued": v[1], "pct": pct(v[1], v[0])} for k, v in groups.items()),
                      key=lambda x: -x["contacted"])

    def outcome(c):
        """One outcome per chat, so the lines add up to the contacted total."""
        if c[0] in rescued:
            return "rescued"
        if c[0] in returned:
            return "returned to origin"
        return {"opted_out": "opted out", "human": "handed to ops", "closed": "closed (upset customer)",
                "resolved": "waiting for the delivery system"}.get(c[1], "waiting for customer")

    states = [outcome(c) for c in rows]
    cost = count.get("bot", 0) * config.MSG_COST_INR + count.get("llm", 0) * config.LLM_CALL_COST_INR
    n = len(rows)
    return {"contacted": n, "rescued": len(rescued), "rescue_rate_pct": pct(len(rescued), n),
            "outcomes": {k: states.count(k) for k in ("rescued", "returned to origin", "opted out", "handed to ops",
                                                      "closed (upset customer)", "waiting for the delivery system",
                                                      "waiting for customer")},
            "by_reason": split(lambda c: c[2]), "by_language": split(lambda c: c[3]),
            "by_brand": split(lambda c: (c[4] or {}).get("brand", "?")),
            "messages_per_conversation": round(count.get("bot", 0) / n, 1) if n else 0,
            "llm_calls": count.get("llm", 0),
            "est_cost_per_rescue_inr": round(cost / len(rescued), 2) if rescued else None}


@app.get("/api/ops/metrics", dependencies=[Depends(ops)])
def metrics():
    with engine.begin() as db:
        contacted = db.execute(select(func.count(func.distinct(events.c.conversation_id)))
                               .where(events.c.kind == "bot")).scalar()
        done = db.execute(select(conversations.c.created_at, conversations.c.resolved_at)
                          .where(conversations.c.resolved_at.is_not(None))).all()
        rescued = db.execute(select(func.count(func.distinct(writes.c.conversation_id)))
                             .where(writes.c.status == "done",
                                    writes.c.action.in_(["reattempt", "address", "prepaid"]))).scalar()
    with engine.begin() as db:
        count = dict(db.execute(select(events.c.kind, func.count()).group_by(events.c.kind)).all())
    cost = count.get("bot", 0) * config.MSG_COST_INR + count.get("llm", 0) * config.LLM_CALL_COST_INR
    minutes = [(end - start).total_seconds() / 60 for start, end in done]
    return {"contacted": contacted, "resolved": len(done), "rescued": rescued,
            "rescued_pct": round(100 * rescued / contacted, 1) if contacted else 0,
            "median_minutes_to_resolve": round(statistics.median(minutes), 1) if minutes else None,
            "est_cost_per_rescue_inr": round(cost / rescued, 2) if rescued else None}


app.include_router(voice.router)


@app.api_route("/health", methods=["GET", "HEAD"])   # uptime monitors send HEAD
def health():
    return {"ok": True}
