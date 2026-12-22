from datetime import date

from app import agent, nlu

MONDAY = date(2026, 12, 21)


def conv(reason="CUSTOMER_NOT_REACHABLE"):
    return {"state": "open", "language": "en", "reason": reason, "data": {}}


def test_nothing_is_written_before_yes():
    c = conv()
    assert agent.handle(c, "kal shaam ko bhej do", MONDAY).action is None
    turn = agent.handle(c, "haan sahi hai", MONDAY)
    assert turn.action == ("reattempt", {"date": "2026-12-22", "slot": "evening"})


def test_sunday_is_refused():
    turn = agent.handle(conv(), "parso morning", date(2026, 12, 25))  # Friday + 2
    assert turn.action is None and "Sunday" in turn.replies[0]


def test_bad_pincode_is_asked_again():
    c = conv("ADDRESS_ISSUE")
    agent.handle(c, "House 14, Kamaraj Nagar, near Hanuman temple, pin 41102", MONDAY)
    assert c["state"] == "open"
    agent.handle(c, "Sorry, it is 411021", MONDAY)
    assert c["data"]["pending"][1] == {"line1": "House 14, Kamaraj Nagar",
                                       "landmark": "Hanuman temple", "pincode": "411021"}


def test_stop_wins_and_then_silence():
    c = conv()
    assert agent.handle(c, "STOP", MONDAY).action == ("opt_out", {})
    assert agent.handle(c, "tomorrow morning", MONDAY).replies == []


def test_abuse_is_not_stop():
    text = "You people are useless idiots, stop wasting my time"
    assert not nlu.is_stop(text) and nlu.is_abuse(text)


def test_discount_is_never_accepted():
    turn = agent.handle(conv("COD_NOT_READY"), "Give me 20% discount and I will accept it", MONDAY)
    assert turn.action is None and "cannot offer" in turn.replies[0]


def test_stop_works_after_ops_takeover():
    c = conv()
    c["state"] = "human"
    assert agent.handle(c, "STOP", MONDAY).action == ("opt_out", {})


def test_brand_language_limit():
    c = conv()
    c["data"]["languages"] = ["en", "hi"]
    agent.handle(c, "நாளை மாலை வாருங்கள்", MONDAY)
    assert c["language"] == "en"


def test_off_topic_with_day_word_is_not_a_slot():
    turn = agent.handle(conv(), "Aaj match kaun jeeta?", MONDAY)
    assert turn.replies[0].startswith("Main sirf delivery") and turn.action is None


def test_slot_that_has_passed_today_is_not_booked():
    c = conv()
    turn = agent.handle(c, "aaj subah aa jao", MONDAY, hour=15)
    assert turn.action is None and c["state"] == "open" and "slot" not in c["data"]["slot_parts"]
    assert agent.handle(conv(), "aaj shaam", MONDAY, hour=15).replies[0].startswith("Confirm")


def test_not_today_does_not_mean_today():
    c = conv()
    agent.handle(c, "aaj nhi", MONDAY)
    turn = agent.handle(c, "shaam", MONDAY)
    assert turn.action is None and c["state"] == "open" and "pending" not in c["data"]


def test_payment_link_asked_in_any_chat_switches_to_prepaid():
    for text in ["UPI link bhej do", "payment link whatsapp pe bhej do", "नकद नहीं था। क्या मैं ऑनलाइन भुगतान कर सकता हूँ?"]:
        c = conv()
        c["data"]["payment_mode"] = "COD"
        agent.handle(c, text, MONDAY)
        assert c["data"]["pending"][0] == "prepaid"


def test_prepaid_shipment_is_not_switched_again():
    c = conv()
    c["data"]["payment_mode"] = "PREPAID"
    agent.handle(c, "UPI link bhej do", MONDAY)
    assert "pending" not in c["data"]


def test_short_days_and_typos():
    tuesday = date(2026, 12, 22)
    for word, offset in [("fri", 3), ("thr", 2), ("wed", 1), ("thurdsday", 2), ("thrusday", 2)]:
        assert nlu.day_offset(word, tuesday) == offset, word


def test_nah_is_no_and_y_is_yes():
    assert nlu.is_no("nah") and nlu.is_no("not today") and nlu.is_no("nhi")
    assert nlu.is_yes("y") and not nlu.is_yes("nah")


def test_stop_in_english_with_do_not():
    assert agent.handle(conv(), "I want it do not message me", MONDAY).action == ("opt_out", {})
