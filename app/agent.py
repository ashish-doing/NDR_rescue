"""The state machine. Given a conversation and one message, decide what to say and
what (if anything) to write. It does no network or database work, so it is easy to test.

States: open -> confirming -> resolved, or closed / opted_out / human.
"""
from dataclasses import dataclass, field
from datetime import timedelta

from app import nlu
from app.replies import say


@dataclass
class Turn:
    replies: list = field(default_factory=list)
    action: tuple | None = None      # (name, payload) to write to the TMS


def confirm(conv, name, payload):
    conv["data"]["pending"] = [name, payload]
    conv["state"] = "confirming"
    values = dict(payload)
    values.setdefault("landmark", "-")
    return Turn([say(f"confirm_{name}", conv["language"], **values)])


SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 20}     # hour (IST) when each slot is over


def handle(conv, text, today, pincode_ok=lambda pin: True, hour=0) -> Turn:
    """conv is a dict: state, language, reason, data. It is updated in place.
    hour is the current IST hour; it stops us booking a slot that has already passed today."""
    conv["language"] = lang = nlu.language(text, conv["language"])
    data = conv["data"]
    if lang not in data.get("languages", [lang]):       # brand does not offer this language
        conv["language"] = lang = "en"

    if nlu.is_stop(text):                       # STOP beats everything
        if conv["state"] == "opted_out":
            return Turn()
        conv["state"] = "opted_out"
        return Turn([say("stopped", lang)], ("opt_out", {}))
    if conv["state"] in ("opted_out", "human", "closed"):
        return Turn()                           # stay quiet
    if nlu.is_abuse(text):
        conv["state"] = "closed"
        return Turn([say("goodbye", lang)])
    if conv["state"] == "resolved":
        conv["state"] = "human"                 # a second change needs a person
        return Turn([say("handoff", lang)])
    if nlu.wants_discount(text):
        conv["state"] = "open"
        data.pop("pending", None)
        return Turn([say("no_offer", lang)])

    pin, well_formed = nlu.pincode(text)
    day, when = nlu.day_offset(text, today), nlu.slot(text)

    if nlu.is_no(text) and day is not None and when is None and conv["state"] == "confirming":
        data.get("slot_parts", {}).pop("date", None)

    if conv["state"] == "confirming" and pin is None and day is None and when is None:
        if nlu.is_yes(text):
            name, payload = data.pop("pending")
            conv["state"] = "resolved"
            return Turn(action=(name, payload))
        if nlu.is_no(text):
            conv["state"] = "open"
            data.pop("pending", None)
            data.pop("slot_parts", None)
            data.pop("address", None)
            key = "ask_address" if conv["reason"] == "ADDRESS_ISSUE" else "ask_day"
            return Turn([say(key, lang)])

    prompt = {"ADDRESS_ISSUE": "ask_address"}.get(conv["reason"], "ask_day")
    if nlu.is_off_topic(text) and when is None and pin is None:     # "aaj match kaun jeeta" is not "today"
        return Turn([say("redirect", lang) + say(prompt, lang)])

    if nlu.wants_rto(text):
        return confirm(conv, "rto", {"reason": "customer asked to return"})
    if nlu.wants_prepaid(text) and day is None and when is None and data.get("payment_mode", "COD") == "COD":
        return confirm(conv, "prepaid", {})

    # Address: collected over one or more messages.
    found = nlu.address(text) if (pin and len(text) > 20) or conv["reason"] == "ADDRESS_ISSUE" else {}
    if pin or (found and conv["reason"] == "ADDRESS_ISSUE" and day is None):
        addr = data.setdefault("address", {})
        addr.update({k: v for k, v in found.items() if v})
        if pin:
            if not well_formed or not pincode_ok(pin):
                conv["state"] = "open"
                addr.pop("pincode", None)
                return Turn([say("bad_pincode", lang, pincode=pin)])
            addr["pincode"] = pin
        if addr.get("line1") and addr.get("pincode"):
            return confirm(conv, "address", addr)
        conv["state"] = "open"
        return Turn([say("ask_address", lang)])

    # New delivery slot: day and time may come in separate messages.
    if day is not None or when:
        parts = data.setdefault("slot_parts", {})
        if day is not None:
            date = today + timedelta(days=day)
            if day > 3 or date.weekday() == 6:
                parts.pop("date", None)
                return Turn([say("ask_day", lang)])
            parts["date"] = date.isoformat()
        if when:
            parts["slot"] = when
        conv["state"] = "open"
        if "date" not in parts:
            return Turn([say("ask_day", lang)])
        if "slot" not in parts:
            return Turn([say("ask_slot", lang)])
        if parts["date"] == today.isoformat() and SLOT_ENDS[parts["slot"]] <= hour:
            parts.pop("slot")
            return Turn([say("slot_passed", lang)])
        return confirm(conv, "reattempt", dict(parts))

    data["misses"] = data.get("misses", 0) + 1
    if data["misses"] >= 3:                     # stop looping, bring in a person
        conv["state"] = "human"
        return Turn([say("handoff", lang)])
    if conv["state"] == "confirming" and data.get("pending"):      # repeat the question we are waiting on
        return confirm(conv, *data["pending"])
    return Turn([say(prompt, lang)])
