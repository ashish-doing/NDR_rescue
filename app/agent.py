"""The state machine. Given a conversation and one message, decide what to say and
what (if anything) to write. It does no network or database work, so it is easy to test.

States: open -> confirming -> resolved, or closed / opted_out / human.
"""
import re
from dataclasses import dataclass, field
from datetime import timedelta

from app import nlu
from app.replies import say


@dataclass
class Turn:
    replies: list = field(default_factory=list)
    action: tuple | None = None      # (name, payload) to write to the TMS


def to_human(conv, reason):
    """Hand the chat to a person and keep the reason, so the console can show why."""
    conv["state"] = "human"
    conv["data"].pop("pending", None)
    conv["data"]["handoff"] = reason


def confirm(conv, name, payload):
    conv["data"]["pending"] = [name, payload]
    conv["state"] = "confirming"
    values = dict(payload)
    values.setdefault("landmark", "-")
    return Turn([say(f"confirm_{name}", conv["language"], **values)])


SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 20}     # hour (IST) when each slot is over. Our assumption.


def window(today, hour=0):
    """The days we can book. Once today's last slot is over, the window starts tomorrow."""
    start = 1 if hour >= max(SLOT_ENDS.values()) else 0
    days = [today + timedelta(days=d) for d in range(start, 4)]
    days = [d for d in days if d.weekday() != 6]          # never offer a Sunday as the first or last day
    return {"first": days[0].isoformat(), "last": days[-1].isoformat()}


def prompt_for(conv, today, hour=0):
    """The question that fits where the chat has got to, so we never ask for something already given."""
    lang, data = conv["language"], conv["data"]
    parts, addr = data.get("slot_parts", {}), data.get("address") or {}
    if addr.get("line1") and not addr.get("pincode"):
        return say("ask_pincode", lang)
    if addr and not addr.get("line1"):
        return say("ask_address", lang)
    if parts.get("date") and not parts.get("slot"):
        return say("ask_slot", lang, date=parts["date"])
    if parts.get("slot") and not parts.get("date"):
        return say("ask_day_slot", lang, slot=parts["slot"], **window(today, hour))
    if conv["reason"] == "ADDRESS_ISSUE":
        return say("ask_address", lang)
    return say("ask_day", lang, **window(today, hour))


def followup(conv, today, hour=0):
    """Text for a reminder: carries on from where the chat stopped. None means use the opening message."""
    data, lang = conv["data"], conv["language"]
    if conv["state"] == "confirming" and data.get("pending"):
        name, payload = data["pending"]
        values = dict(payload)
        values.setdefault("landmark", "-")
        return say("nudge", lang) + say(f"confirm_{name}", lang, **values)
    if data.get("slot_parts") or data.get("address"):
        return say("nudge", lang) + prompt_for(conv, today, hour)
    return None


def handle(conv, text, today, pincode_ok=lambda pin: True, hour=0) -> Turn:
    """conv is a dict: state, language, reason, data. It is updated in place.
    hour is the current IST hour; it stops us booking a slot that has already passed today."""
    previous = conv["language"]
    conv["language"] = lang = nlu.language(text, previous)
    if (conv["state"] == "confirming" and previous == "hinglish" and lang == "en"
            and len(text.split()) <= 4 and text.isascii()):
        conv["language"] = lang = previous          # "you got it" is not a switch to English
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
    if not text.strip():                        # nothing typed or chosen: kept apart from "could not understand"
        if conv["state"] == "resolved":
            return Turn()
        data["blank"] = data.get("blank", 0) + 1
        if data["blank"] >= 2:
            to_human(conv, "customer sent empty messages (typed or chose nothing)")
            return Turn([say("handoff", lang)])
        if conv["state"] == "confirming" and data.get("pending"):
            return confirm(conv, *data["pending"])
        return Turn([prompt_for(conv, today, hour)])
    data.pop("blank", None)                     # empties only count when they come one after another
    if nlu.abusive(text, today):
        conv["state"] = "closed"
        return Turn([say("goodbye", lang)])
    if conv["state"] == "resolved":
        if nlu.wants_person(text):
            to_human(conv, "customer asked for a person")
            return Turn([say("handoff", lang)])
        if (nlu.is_thanks_bye(text) or nlu.is_yes(text)) and not nlu.asks_status(text):
            return Turn([say("thanks", lang)])  # "ok", "yes again", "bye": not a request, so no ticket for the team
        if (nlu.asks_status(text) or nlu.is_greeting(text)) and data.get("queued"):
            return Turn([say("pending", lang)])  # the write has not gone through yet: do not say it is booked
        if (nlu.asks_status(text) or nlu.is_greeting(text)) and data.get("booked"):
            name, payload = data["booked"]      # the service layer answers with the live status; this is the fallback
            return Turn([say(f"done_{name}", lang, **payload)])
        to_human(conv, "asked for a second change after the booking")     # a second change needs a person
        return Turn([say("handoff", lang)])
    if nlu.wants_person(text):
        to_human(conv, "customer asked for a person")
        return Turn([say("handoff", lang)])
    if nlu.wants_discount(text):
        conv["state"] = "open"
        data.pop("pending", None)
        return Turn([say("no_offer", lang)])

    if (re.fullmatch(r"\s*\d{1,2}\s*", text) and conv["state"] == "open"
            and not data.get("address") and conv["reason"] != "ADDRESS_ISSUE"):
        text = f"{text.strip()} ko"             # a bare "26" while we ask for a day means the 26th

    pin, well_formed = nlu.pincode(text)
    day, when = nlu.day_offset(text, today), nlu.slot(text)

    if nlu.asks_status(text) and day is None and when is None and pin is None:
        again = confirm(conv, *data["pending"]).replies[0] if conv["state"] == "confirming" and data.get("pending") else prompt_for(conv, today, hour)
        return Turn([say("not_booked", lang) + again])      # nothing is booked yet: say so, then ask again

    if nlu.is_no(text) and day is not None and when is None and conv["state"] == "confirming":
        data.get("slot_parts", {}).pop("date", None)

    cancels = nlu.is_no(text) and nlu.wants_rto(text) and nlu.has(text, nlu.STRONG_RTO + r"|cancel")
    if conv["state"] == "confirming" and pin is None and day is None and when is None and not cancels:
        if nlu.is_yes(text):
            name, payload = data.pop("pending")
            data["booked"] = [name, payload]
            conv["state"] = "resolved"
            return Turn(action=(name, payload))
        if nlu.is_no(text):
            was = data.get("pending", [None])[0]
            conv["state"] = "open"
            data.pop("pending", None)
            data.pop("slot_parts", None)
            data.pop("address", None)
            if was == "address":                # wrong address: ask for it again, not for a day
                data["address"] = {"line1": None}
            return Turn([prompt_for(conv, today, hour)])

    win = window(today, hour)
    if nlu.is_off_topic(text) and when is None and pin is None:     # "aaj match kaun jeeta" is not "today"
        return Turn([say("redirect", lang) + prompt_for(conv, today, hour)])
    if nlu.asks_hours(text) and day is None and when is None and pin is None:
        return Turn([say("slot_info", lang, **win)])

    if nlu.wants_rto(text):
        return confirm(conv, "rto", {"reason": "customer asked to return"})
    if nlu.wants_prepaid(text) and day is None and when is None and data.get("payment_mode", "COD") == "COD":
        return confirm(conv, "prepaid", {})

    # Address: collected over one or more messages.
    house = len(text) > 25 and re.search(r"\b(flat|house|plot|h\.?\s?no)\b", text, re.I)
    found = nlu.address(text) if (pin and len(text) > 20) or conv["reason"] == "ADDRESS_ISSUE" or house else {}
    if pin or (found and (conv["reason"] == "ADDRESS_ISSUE" or house) and day is None):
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
        return Turn([prompt_for(conv, today, hour)])

    if day is None and not when and re.search(r"\b(address|pata(?!\s+n(?:ahi|hi|ahin))|pate)\b|पता|முகவரி|చిరునామా", text, re.I):
        conv["state"] = "open"                  # "back to address", "address change karna hai"
        data.pop("pending", None)
        data["address"] = data.get("address") or {"line1": None}
        return Turn([prompt_for(conv, today, hour)])

    # New delivery slot: day and time may come in separate messages.
    if day is not None or when:
        parts = data.setdefault("slot_parts", {})
        if day is not None:
            date = today + timedelta(days=day)
            if date.weekday() == 6 and day >= 0:
                parts.pop("date", None)
                return Turn([say("no_sunday", lang, **win)])
            if day > 3 or day < 0:
                parts.pop("date", None)
                return Turn([say("day_out", lang, **win)])
            if day == 0 and hour >= max(SLOT_ENDS.values()):
                parts.pop("date", None)
                return Turn([say("today_over", lang, **win)])
            parts["date"] = date.isoformat()
        if when:
            parts["slot"] = when
        conv["state"] = "open"
        if "date" not in parts or "slot" not in parts:
            return Turn([prompt_for(conv, today, hour)])
        if parts["date"] == today.isoformat() and SLOT_ENDS[parts["slot"]] <= hour:
            parts.pop("slot")
            return Turn([say("slot_passed", lang)])
        return confirm(conv, "reattempt", dict(parts))

    if nlu.is_thanks_bye(text) or nlu.is_greeting(text):    # small talk is not a miss
        if conv["state"] == "confirming" and data.get("pending"):
            return confirm(conv, *data["pending"])
        return Turn([prompt_for(conv, today, hour)])
    if nlu.refused_slot(text):                  # "don't come tomorrow morning": we know what they refused, not what they want
        data.pop("slot_parts", None)
        data.pop("pending", None)
        conv["state"] = "open"
        return Turn([prompt_for(conv, today, hour)])
    data["misses"] = data.get("misses", 0) + 1
    if data["misses"] >= 3:                     # stop looping, bring in a person
        to_human(conv, "three messages we could not understand")
        return Turn([say("handoff", lang)])
    if conv["state"] == "confirming" and data.get("pending"):      # repeat the question we are waiting on
        return confirm(conv, *data["pending"])
    return Turn([prompt_for(conv, today, hour)])
