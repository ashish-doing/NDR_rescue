"""Wordings that are NOT in the sample file. Monday 21 Dec 2026 is "today"."""
from datetime import date

import pytest

from app import agent

MONDAY = date(2026, 12, 21)


def chat(reason, *messages):
    conv = {"state": "open", "language": "en", "reason": reason, "data": {}}
    action = None
    for m in messages:
        action = agent.handle(conv, m, MONDAY).action or action
    return conv, action


@pytest.mark.parametrize("text,day,slot", [
    ("3 din baad shaam ko", 24, "evening"),
    ("do din baad subah aana", 23, "morning"),
    ("in 2 days, morning please", 23, "morning"),
    ("23 tarikh ko dopahar mein", 23, "afternoon"),
    ("deliver on 24th Dec evening", 24, "evening"),
    ("thursday 5pm", 24, "evening"),
    ("kal 10 baje", 22, "morning"),
    ("kal nahi, parso shaam", 23, "evening"),
    ("not today, tomorrow after lunch", 22, "afternoon"),
    ("cancel mat karna, kal subah bhejo", 22, "morning"),
    ("please don't cancel, send tomorrow evening", 22, "evening"),
    ("गुरुवार को सुबह भेजिए", 24, "morning"),
    ("வியாழன் காலை அனுப்புங்கள்", 24, "morning"),
])
def test_slot_wordings(text, day, slot):
    _, action = chat("CUSTOMER_NOT_REACHABLE", text, "theek hai")
    assert action == ("reattempt", {"date": f"2026-12-{day}", "slot": slot})


@pytest.mark.parametrize("answer", ["sahi nahi hai", "not correct", "nahi nahi", "that's wrong", "सही नहीं है"])
def test_negative_answers_never_write(answer):
    conv, action = chat("CUSTOMER_NOT_REACHABLE", "tomorrow evening", answer)
    assert action is None and conv["state"] != "resolved"


@pytest.mark.parametrize("answer", ["ok", "done", "bilkul", "sure", "ji haan", "👍", "ठीक है", "சரி", "haan kar do"])
def test_positive_answers(answer):
    assert chat("CUSTOMER_NOT_REACHABLE", "tomorrow evening", answer)[1]


@pytest.mark.parametrize("text,name", [
    ("mujhe ye order lena hi nahi hai", "rto"),
    ("मुझे नहीं लेना", "rto"),
    ("gpay se kar dunga", "prepaid"),
    ("phonepe link bhejo", "prepaid"),
    ("please don't contact me again", "opt_out"),
    ("message karna band karo", "opt_out"),
])
def test_other_intents(text, name):
    _, action = chat("COD_NOT_READY", text, "haan")
    assert action and action[0] == name


@pytest.mark.parametrize("text", ["4 din baad subah", "next week", "30 tarikh ko shaam"])
def test_too_far_is_not_booked(text):
    assert chat("CUSTOMER_NOT_REACHABLE", text, "yes")[1] is None


def test_address_with_ordinal_is_not_a_date():
    conv, _ = chat("ADDRESS_ISSUE", "House 14, 2nd Cross, Kamaraj Nagar, near Hanuman temple, 411021")
    assert conv["data"]["pending"][0] == "address"
