"""Connects the state machine to the database and the TMS."""
import asyncio
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, insert, select, update
from sqlalchemy.exc import IntegrityError

from app import agent, brands, config, llm, nlu
from app.db import conversations, engine, events, now, opt_outs, writes
from app.replies import Said, say, status_now
from app.security import decrypt, digest, encrypt, mask
from app.tms import TMSClient, TMSError, TMSUnavailable

IST = timezone(timedelta(hours=5, minutes=30))
locks = defaultdict(asyncio.Lock)      # one message at a time per conversation
clients = {}                           # one client (and rate limiter) per TMS key
work = asyncio.Event()                 # wakes the background worker


def client_for(key):
    tenant = digest(key)
    if tenant not in clients:
        clients[tenant] = TMSClient(config.TMS_BASE_URL, key)
    return clients[tenant]


def log(conv_id, kind, text, speech=None, vlang=None):
    with engine.begin() as db:
        db.execute(insert(events).values(conversation_id=conv_id, at=now(), kind=kind, text=text, speech=speech, vlang=vlang))


def log_bot(conv_id, text, names=(), like=None):
    """A bot message, with the spoken version that came with it (taken from `like` if the text was altered)."""
    src = text if like is None else like
    speech = getattr(src, "speech", None)
    log(conv_id, "bot", mask(str(text), names), mask(speech, names) if speech else None, getattr(src, "vlang", None))


def last_bot(conv_id):
    """The last thing we said, as a Said (text plus how to speak it), or None."""
    with engine.begin() as db:
        row = db.execute(select(events.c.text, events.c.speech, events.c.vlang).where(
            events.c.conversation_id == conv_id, events.c.kind == "bot").order_by(events.c.id.desc()).limit(1)).first()
    return Said(row[0], row[1], row[2]) if row else None


def load(conv_id):
    with engine.begin() as db:
        row = db.execute(select(conversations).where(conversations.c.id == conv_id)).mappings().first()
    return dict(row) if row else None


def save(conv):
    with engine.begin() as db:
        db.execute(update(conversations).where(conversations.c.id == conv["id"]).values(**conv))


def parse_ndr(body):
    """GET /v1/ndr returns {"data": [...], "page", "next_page", ...}."""
    if not body["data"]:
        raise TMSError(404, "no NDR for this shipment")
    return body["data"][-1]


def is_opted_out(tenant, phone_hash):
    with engine.begin() as db:
        return db.execute(select(opt_outs).where(
            opt_outs.c.tenant == tenant, opt_outs.c.phone_hash == phone_hash)).first() is not None


async def start(awb, key):
    tms, tenant = client_for(key), digest(key)
    ndr = parse_ndr(await tms.ndr_for(awb))
    customer = ndr.get("customer") or {}
    phone_hash = digest(customer.get("phone", awb))
    brand = ndr.get("brand", "your")
    allowed = brands.settings(brand)
    lang = customer.get("preferred_language") or "en"
    if lang not in allowed["languages"]:
        lang = "en"
    stopped = is_opted_out(tenant, phone_hash)
    conv_id = uuid.uuid4().hex
    with engine.begin() as db:
        db.execute(insert(conversations).values(
            id=conv_id, tenant=tenant, key_enc=encrypt(key), awb=awb, phone_hash=phone_hash,
            state="opted_out" if stopped else "open", reason=ndr["reason_code"], language=lang,
            data={"ndr_id": ndr.get("ndr_id", awb), "city": (ndr.get("address") or {}).get("city", ""),
                  "names": customer.get("name", "").split(), "brand": brand, "languages": allowed["languages"],
                  "payment_mode": ndr.get("payment_mode", "COD")},
            created_at=now(), last_bot_at=now()))
    if stopped:
        log(conv_id, "system", "Not messaged: customer opted out earlier")
        return conv_id, []
    spoken = say(f"open_{ndr['reason_code']}", lang, brand=brand)
    opening = brands.opening(brand, lang, spoken)
    conv_names = customer.get("name", "").split()
    log_bot(conv_id, opening, conv_names, like=spoken)
    work.set()
    return conv_id, [opening]


async def pincode_serviceable(tms, pin):
    try:
        body = await tms.pincode(pin)
    except TMSError:
        return False
    except TMSUnavailable:
        return True                    # the address write will still be checked by the TMS
    return body.get("serviceable", True)


async def send_write(tms, conv, name, payload):
    awb, ndr_id = conv["awb"], conv["data"]["ndr_id"]
    if name == "reattempt":
        await tms.reattempt(awb, ndr_id, payload["date"], payload["slot"], "booked on chat")
    elif name == "address":
        await tms.update_address(awb, ndr_id, payload["line1"], payload.get("landmark", ""),
                                 conv["data"]["city"], payload["pincode"])
    elif name == "prepaid":
        await tms.switch_to_prepaid(awb, ndr_id)
    elif name == "rto":
        await tms.rto(awb, ndr_id, payload["reason"])
    elif name == "opt_out":
        await tms.opt_out(awb, ndr_id)


async def write(conv, name, payload, write_id=None):
    """Record first, then send. Returns done, pending, rejected or duplicate."""
    if write_id is None:
        try:
            with engine.begin() as db:
                write_id = db.execute(insert(writes).values(
                    conversation_id=conv["id"], tenant=conv["tenant"], ndr_id=conv["data"]["ndr_id"],
                    action=name, payload=payload, status="pending")).inserted_primary_key[0]
        except IntegrityError:
            with engine.begin() as db:
                old = db.execute(select(writes).where(
                    writes.c.tenant == conv["tenant"], writes.c.ndr_id == conv["data"]["ndr_id"],
                    writes.c.action == name)).mappings().first()
            same = old is not None and dict(old["payload"] or {}) == dict(payload)
            if old is not None and old["status"] in ("rejected", "cancelled"):   # not sent before: a new try is allowed
                write_id = old["id"]
                with engine.begin() as db:
                    db.execute(update(writes).where(writes.c.id == write_id).values(payload=payload, status="pending"))
            elif same and old["status"] in ("done", "pending"):       # same request again: answer from what we already did
                log(conv["id"], "write", f"{name}: already {old['status']}, not sent again")
                return old["status"]
            else:
                return "duplicate"                                    # a different change for the same NDR needs a person
    try:
        await send_write(client_for(decrypt(conv["key_enc"])), conv, name, payload)
        status = "done"
    except TMSError as e:
        status = "rejected"
        log(conv["id"], "system", f"TMS rejected {name}: {e.status}")
    except TMSUnavailable:
        status = "pending"             # the worker retries with the same key
        work.set()
    with engine.begin() as db:
        db.execute(update(writes).where(writes.c.id == write_id).values(status=status))
    log(conv["id"], "write", f"{name}: {status}")
    return status


APPLIED = {"reattempt": "REATTEMPT", "address": "ADDRESS", "prepaid": "PAYMENT", "rto": "RTO"}


async def cancel_pending(conv, why, everywhere=False):
    """Stop queued writes from ever being sent (the opt-out write is not touched). `everywhere` covers every chat of this customer.
    A write that timed out may already have reached the TMS, so look at the shipment and tell ops if it did."""
    with engine.begin() as db:
        ids = [conv["id"]]
        if everywhere:
            ids = [r[0] for r in db.execute(select(conversations.c.id).where(
                conversations.c.tenant == conv["tenant"], conversations.c.phone_hash == conv["phone_hash"]))]
        rows = db.execute(select(writes.c.id, writes.c.action).where(
            or_(writes.c.conversation_id.in_(ids),                       # this customer's chats ...
                and_(writes.c.tenant == conv["tenant"], writes.c.ndr_id == conv["data"].get("ndr_id"))),   # ... and the shipment itself
            writes.c.status == "pending", writes.c.action != "opt_out")).all()
        for wid, _ in rows:
            db.execute(update(writes).where(writes.c.id == wid).values(status="cancelled"))
    actions = sorted({a for _, a in rows})
    conv["data"].pop("queued", None)
    if not actions:
        return []
    log(conv["id"], "system", f"Queued {', '.join(actions)} cancelled before it was sent: {why}")
    try:
        ship = await client_for(decrypt(conv["key_enc"])).shipment(conv["awb"])
        seen = [a for a in actions if any(APPLIED.get(a, "?") in e.get("event", "") for e in ship.get("timeline", []))]
        note = f"the TMS timeline already shows {', '.join(seen)}: check it" if seen else None
    except (TMSError, TMSUnavailable):
        note = f"could not check whether the cancelled {', '.join(actions)} had already reached the TMS: check it"
    if note:
        log(conv["id"], "system", f"CHECK: {note}")
        if conv["state"] == "human":
            conv["data"]["handoff"] = f"{conv['data'].get('handoff', 'customer changed their mind')}; {note}"
    return actions


def shipment_has_queued(conv):
    with engine.begin() as db:
        return db.execute(select(writes.c.id).where(
            writes.c.tenant == conv["tenant"], writes.c.ndr_id == conv["data"].get("ndr_id"),
            writes.c.status == "pending", writes.c.action != "opt_out")).first() is not None


def say_status(conv, timeline):
    return status_now(conv["language"], timeline, conv["data"].get("booked"))


def hold(conv):
    """The chat is with a person. If nobody has written to the customer yet, tell them when to expect a reply,
    at most once per HOLD_EVERY_MIN. After ops has replied, stay quiet."""
    if conv["data"].get("ops"):
        return []
    last = conv["data"].get("held_at")
    if last and now() - datetime.fromisoformat(last) < timedelta(minutes=config.HOLD_EVERY_MIN):
        return []
    conv["data"] = {**conv["data"], "held_at": now().isoformat()}
    save(conv)
    text = say("hold", conv["language"])
    log_bot(conv["id"], text, conv["data"]["names"])
    return [text]


async def receive(conv_id, text):
    async with locks[conv_id]:
        conv = load(conv_id)
        if conv is None:
            return None
        log(conv_id, "customer", mask(text, conv["data"]["names"]) if text.strip() else "(empty message)")
        if conv["state"] == "human" and not nlu.is_stop(text):   # STOP works even after takeover
            if nlu.is_thanks_bye(text) and not nlu.asks_status(text):
                reply = say("thanks", conv["language"])          # "ok thanks" is not a new request
                log_bot(conv_id, reply, conv["data"]["names"])
                return [reply]
            return hold(conv)          # a person owns this chat: say so, with a time, then stay quiet
        if is_opted_out(conv["tenant"], conv["phone_hash"]):     # STOP said in another chat
            conv["state"] = "opted_out"
            save(conv)
            return []
        if nlu.wants_repeat(text) and not nlu.is_stop(text):
            again = last_bot(conv_id)
            if again:                                           # for people who cannot read well: say it again
                log_bot(conv_id, again, conv["data"]["names"])
                return [again]
        tms = client_for(decrypt(conv["key_enc"]))
        if (conv["state"] == "resolved" and (nlu.asks_status(text) or nlu.is_greeting(text)) and not conv["data"].get("queued")
                and not nlu.wants_person(text) and not nlu.is_stop(text)):
            conv["language"] = nlu.language(text, conv["language"])
            try:                                                # a booked order asks "where is it?": answer from the TMS
                ship = await tms.shipment(conv["awb"])
                reply = say_status(conv, ship.get("timeline", []))
                save(conv)
                log_bot(conv_id, reply, conv["data"]["names"])
                return [reply]
            except (TMSError, TMSUnavailable):
                pass                                            # fall back to what we booked
        today = datetime.now(IST).date()
        pin, well_formed = nlu.pincode(text)
        ok = await pincode_serviceable(tms, pin) if well_formed else True
        before = {**conv, "data": dict(conv["data"])}
        queued_before = conv["data"].get("queued") or shipment_has_queued(conv)      # a write for this shipment, from any chat
        clock = datetime.now(IST)
        hour = clock.hour + clock.minute / 60
        turn = agent.handle(conv, text, today, pincode_ok=lambda _: ok, hour=hour)
        if conv["data"].get("misses", 0) > before["data"].get("misses", 0) and llm.allowed(text, conv["reason"]):
            log(conv_id, "llm", "fallback call")
            simple = await llm.simplify(text, conv["data"]["names"])
            if simple and (simple.split()[0] in ("yes", "no", "stop") or nlu.is_stop(simple)):
                simple = None               # the model never gives a yes, a no or an opt-out: only the customer's own words do
            if simple:
                conv = before
                turn = agent.handle(conv, simple, today, pincode_ok=lambda _: ok, hour=hour)
                conv["language"] = nlu.language(text, before["language"])

        replies = turn.replies
        pending = conv["data"].get("pending") if conv["state"] == "confirming" else None
        if pending and pending[0] not in brands.settings(conv["data"]["brand"])["actions"]:
            agent.to_human(conv, f"{pending[0]} is not allowed for this brand")
            replies = [say("handoff", conv["language"])]
        if turn.action and turn.action[0] == "opt_out":
            await cancel_pending(conv, "the customer said STOP", everywhere=True)      # no booking after a STOP
        elif queued_before and (conv["state"] == "human" or (turn.action or [None])[0] == "rto" or nlu.wants_rto(text)
                                or (nlu.is_no(text) and not nlu.is_thanks_bye(text))):
            if conv["state"] != "human" and (turn.action or [None])[0] != "rto":      # "cancel it", even from another chat of the shipment
                agent.to_human(conv, "customer cancelled while a booking was queued")
                replies = [say("handoff", conv["language"])]
                turn.action = None
            await cancel_pending(conv, "the customer changed their mind")              # no old slot after a change of mind
        if turn.action:
            name, payload = turn.action
            status = await write(conv, name, payload)
            if name == "opt_out":
                if not is_opted_out(conv["tenant"], conv["phone_hash"]):
                    with engine.begin() as db:
                        db.execute(insert(opt_outs).values(tenant=conv["tenant"], phone_hash=conv["phone_hash"]))
            elif status == "done":
                replies = [say(f"done_{name}", conv["language"], **payload)]
            elif status == "pending":
                queued = conv["data"].pop("booked", [name, payload])
                conv["data"] = {**conv["data"], "queued": queued}          # not booked until the TMS accepts
                replies = [say("pending", conv["language"])]
            else:
                conv["data"] = {k: v for k, v in conv["data"].items() if k not in ("booked", "queued")}
                agent.to_human(conv, "the delivery system rejected the request" if status == "rejected"
                               else "a different change was already written for this shipment")
                replies = [say("handoff", conv["language"])]

        if conv["state"] in ("resolved", "closed", "opted_out") and not conv["resolved_at"]:
            conv["resolved_at"] = now()
        if replies:
            conv["last_bot_at"] = now()
        save(conv)
        for reply in replies:
            log_bot(conv_id, reply, conv["data"]["names"])
        work.set()
        return replies


async def reconcile(remaining):
    """Chats that were told "not confirmed yet" learn how their write ended, whichever chat it was sent from."""
    with engine.begin() as db:
        ids = [r[0] for r in db.execute(select(conversations.c.id).where(conversations.c.state == "resolved"))]
    for cid in ids:
        async with locks[cid]:
            conv = load(cid)
            queued = conv["data"].get("queued")
            if conv["state"] != "resolved" or not queued:
                continue
            with engine.begin() as db:
                row = db.execute(select(writes.c.status).where(
                    writes.c.tenant == conv["tenant"], writes.c.ndr_id == conv["data"].get("ndr_id"),
                    writes.c.action == queued[0])).first()
            status = row[0] if row else "cancelled"
            if status == "pending":
                remaining = True
                continue
            conv["data"] = {k: v for k, v in conv["data"].items() if k != "queued"}
            silent = is_opted_out(conv["tenant"], conv["phone_hash"])
            if silent:
                conv["state"] = "opted_out"
                reply = None
            elif status == "done":
                conv["data"]["booked"] = list(queued)
                reply = say(f"done_{queued[0]}", conv["language"], **queued[1])
            else:
                agent.to_human(conv, "the booking was cancelled or rejected before it was sent" if status == "cancelled"
                               else "the delivery system rejected the request")
                reply = say("handoff", conv["language"])
            save(conv)
            if reply:
                log_bot(cid, reply, conv["data"]["names"])
    return remaining


async def tick():
    """Retry unsent writes and send the one reminder. Returns True if work remains."""
    remaining = False
    with engine.begin() as db:
        unsent = db.execute(select(writes).where(writes.c.status == "pending")).mappings().all()
        waiting = db.execute(select(conversations).where(conversations.c.state.in_(["open", "confirming"]))).mappings().all()
    for w in unsent:
        async with locks[w["conversation_id"]]:        # not while a chat message is sending the same write
            with engine.begin() as db:
                now_status = db.execute(select(writes.c.status).where(writes.c.id == w["id"])).scalar()
            if now_status != "pending":
                continue
            conv = load(w["conversation_id"])
            if w["action"] != "opt_out" and (conv["state"] == "opted_out" or is_opted_out(conv["tenant"], conv["phone_hash"])):
                with engine.begin() as db:
                    db.execute(update(writes).where(writes.c.id == w["id"]).values(status="cancelled"))
                continue                       # never send a booking for someone who said STOP
            status = await write(conv, w["action"], w["payload"], write_id=w["id"])
            if w["action"] != "opt_out" and status in ("done", "rejected"):
                conv["data"] = {k: v for k, v in conv["data"].items() if k != "queued"}
                if status == "done":
                    conv["data"]["booked"] = [w["action"], w["payload"]]
                    reply = say(f"done_{w['action']}", conv["language"], **w["payload"])
                else:
                    agent.to_human(conv, "the delivery system rejected the request")
                    reply = say("handoff", conv["language"])
                save(conv)
                log_bot(conv["id"], reply, conv["data"]["names"])
            remaining |= status == "pending"
    remaining = await reconcile(remaining)
    for row in waiting:
        async with locks[row["id"]]:
            conv = load(row["id"])
            last = conv["last_bot_at"]
            if last.tzinfo is None:            # SQLite drops the timezone
                last = last.replace(tzinfo=timezone.utc)
            if conv["state"] not in ("open", "confirming") or is_opted_out(conv["tenant"], conv["phone_hash"]):
                continue
            remaining = True
            if now() - last < timedelta(minutes=config.REMIND_AFTER_MIN):
                continue
            if conv["data"].get("reminded"):
                agent.to_human(conv, "no reply after the reminder")
                log(conv["id"], "system", "No reply after reminder: handed to ops")
            else:
                conv["data"] = {**conv["data"], "reminded": True}
                conv["last_bot_at"] = now()
                stamp = datetime.now(IST)
                log_bot(conv["id"], agent.followup(conv, stamp.date(), stamp.hour)
                        or say("nudge", conv["language"]) + say(f"open_{conv['reason']}", conv["language"], brand=conv["data"]["brand"]),
                        conv["data"]["names"])
            save(conv)
    return remaining
