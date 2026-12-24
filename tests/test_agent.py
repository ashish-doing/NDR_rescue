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


TUESDAY = date(2026, 12, 22)


def say_all(c, *texts, today=TUESDAY, hour=10):
    return [agent.handle(c, t, today, pincode_ok=lambda p: p != "411020", hour=hour) for t in texts]


def test_remembers_day_when_time_is_missing():
    c = conv()
    first, second = say_all(c, "wed", "hmm")
    assert "Wed 23 Dec" in first.replies[0] and "Wed 23 Dec" in second.replies[0]     # asks time, not day again


def test_after_bad_pincode_next_prompt_asks_pincode_not_day():
    c = conv()
    bad, ok, fixed = say_all(c, "Flat 12, Sai Residency, Hanuman mandir ke paas, pincode 411020", "ok", "411021")
    assert "411020" in bad.replies[0] and "pincode" in ok.replies[0].lower()
    assert fixed.replies[0].startswith("Please confirm the address") or "confirm" in fixed.replies[0].lower()


def test_address_without_pincode_in_a_not_reachable_chat_asks_for_pincode():
    c = conv()
    turn, = say_all(c, "Flat 12, Sai Residency, Hanuman mandir ke paas")
    assert "pincode" in turn.replies[0].lower() and c["data"]["address"]["line1"]


def test_date_inputs():
    for text, offset in [("25 ko bhejna", 3), ("24 ko", 2), ("25/12", 3), ("25-12-2026", 3), ("on 24th", 2)]:
        assert nlu.day_offset(text, TUESDAY) == offset, text
    assert nlu.day_offset("20/12", TUESDAY) > 3                   # a date that has passed is never booked
    assert nlu.day_offset("Flat 12/3, Green Park 110016", TUESDAY) is None   # house number is not a date


def test_range_is_spelled_out_and_sunday_is_named():
    c = conv()
    out, sunday = say_all(c, "30 tarikh ko shaam", "ravivar ko aana")
    assert "22 Dec" in out.replies[0] and "25 Dec" in out.replies[0]
    assert "Sunday" in sunday.replies[0]


def test_nothing_left_today_after_last_slot():
    c = conv()
    turn, = say_all(c, "today morning please", hour=21)
    assert "No delivery slots" in turn.replies[0] and "Wed 23 Dec" in turn.replies[0]


def test_slot_typo_and_hours_question():
    assert nlu.slot("even") == "evening" and nlu.slot("mornin") == "morning"
    turn, = say_all(conv(), "till when services are opened give me time duration")
    assert "morning, afternoon and evening" in turn.replies[0]


def test_confirm_shows_friendly_date_and_local_slot():
    c = conv()
    turn, = say_all(c, "kal shaam ko bhej do")
    assert "Wed 23 Dec" in turn.replies[0] and "shaam" in turn.replies[0] and "2026-" not in turn.replies[0]


def test_short_english_reply_does_not_flip_language_while_confirming():
    c = conv()
    say_all(c, "UPI link bhej do")
    say_all(c, "you got it")
    assert c["language"] == "hinglish"


def test_followup_continues_where_chat_stopped():
    c = conv()
    say_all(c, "wed")
    assert "Wed 23 Dec" in agent.followup(c, TUESDAY) and agent.followup(c, TUESDAY).startswith("Quick reminder")
    fresh = conv()
    assert agent.followup(fresh, TUESDAY) is None          # nothing said yet: use the opening message
    say_all(fresh, "kal shaam ko bhej do")
    assert "Yes or no" in agent.followup(fresh, TUESDAY) or "Haan ya nahi" in agent.followup(fresh, TUESDAY)


def test_wrong_address_asks_for_address_again_not_the_day():
    c = conv()
    agent.handle(c, "Flat 12, Sai Residency, Hanuman mandir ke paas", MONDAY)
    agent.handle(c, "411021", MONDAY)
    assert c["state"] == "confirming"
    t = agent.handle(c, "n", MONDAY)
    assert "pincode" in t.replies[0].lower() or "landmark" in t.replies[0].lower()
    t = agent.handle(c, "back to address", MONDAY)
    assert "landmark" in t.replies[0].lower()
    t = agent.handle(c, "Flat 14, Green Park, near temple, 110016", MONDAY)
    assert c["state"] == "confirming" and c["data"]["pending"][0] == "address"


def test_bare_number_is_the_day_of_month_when_we_asked_for_a_day():
    c = conv()
    agent.handle(c, "26", date(2026, 12, 24))
    assert c["data"]["slot_parts"]["date"] == "2026-12-26"
