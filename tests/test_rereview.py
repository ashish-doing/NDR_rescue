"""Second outside review (commit 59e55f1): queued writes after STOP or a change of mind, over-eager opt-out, and the rest."""
import asyncio

import pytest
from dates import en_day
from test_judge import MONDAY, Fake, _model_says, asking, bot_texts, conv, setup  # noqa: F401

from app import agent, llm, nlu, service
from app.main import timeline


class Spy(Fake):
    """The judge's fake TMS, also remembering every path it was called on."""
    def __init__(self, tag):
        super().__init__(tag)
        self.paths, self.ok, self.timeline, self.fail_get = [], [], [], False

    async def __call__(self, request):
        self.paths.append(request.method + " " + request.url.path)
        if self.fail_get and request.method == "GET":
            import httpx
            return httpx.Response(503, json={})
        response = await super().__call__(request)
        if request.method == "POST" and response.status_code == 200:
            self.ok.append(request.url.path)
        if request.method == "GET" and "timeline" in (response.content.decode() or ""):
            import httpx
            return httpx.Response(200, json={"ok": True, "timeline": self.timeline})
        return response

    def calls(self_, *words):
        return [p for p in self_.ok if any(w in p for w in words)]       # only the writes the TMS accepted


def spy(tag):
    import httpx
    from app.security import digest
    from app.tms import TMSClient
    fake = Spy(tag)
    key = f"rr-{tag}"
    service.clients[digest(key)] = TMSClient("http://tms", key, transport=httpx.MockTransport(fake), sleep=_nosleep, max_tries=2)
    return fake, key


async def _nosleep(_):
    pass


def queued_booking(tag):
    """A chat whose booking is queued because the TMS is down."""
    fake, key = spy(tag)
    fake.down = True

    async def go():
        c, _ = await service.start(f"AW-{tag}", key)
        await service.receive(c, f"{en_day()} evening")
        await service.receive(c, "yes")
        assert service.load(c)["data"].get("queued")
        return c
    return fake, key, asyncio.run(go())


# 1
def test_stop_cancels_a_queued_booking_and_the_customer_hears_nothing_more():
    fake, key, c = queued_booking("stopq")

    async def go():
        await service.receive(c, "STOP")
        fake.down = False
        await service.tick()
        await service.tick()
    asyncio.run(go())
    assert not fake.calls("reattempt"), fake.paths                     # the booking was never sent
    assert fake.calls("opt"), fake.paths                               # the opt-out itself was retried and sent
    assert not any("booked" in t.lower() for t in bot_texts(c))
    assert service.load(c)["state"] == "opted_out"


# 2
@pytest.mark.parametrize("text", ["no, cancel it", "wrong, make it morning"])
def test_change_of_mind_cancels_a_queued_booking_and_goes_to_ops(text):
    fake, key, c = queued_booking("mind" + str(abs(hash(text)) % 1000))

    async def go():
        await service.receive(c, text)
        fake.down = False
        await service.tick()
    asyncio.run(go())
    assert not fake.calls("reattempt"), fake.paths
    now = service.load(c)
    assert now["state"] == "human" and not now["data"].get("queued")
    assert not any("booked" in t.lower() for t in bot_texts(c))


def test_ops_are_told_when_the_cancelled_write_may_already_be_in_the_tms():
    fake, key, c = queued_booking("lostreply")
    fake.timeline = [{"event": "REATTEMPT_SCHEDULED", "detail": "x"}]
    asyncio.run(service.receive(c, "no, cancel it"))
    notes = [e["text"] for e in timeline(c) if e["kind"] == "system"]
    assert any(n.startswith("CHECK:") and "REATTEMPT" not in n and "reattempt" in n for n in notes), notes
    assert "check it" in service.load(c)["data"]["handoff"]


def test_cancelling_when_the_tms_cannot_be_asked_still_flags_ops():
    fake, key, c = queued_booking("cannotcheck")
    fake.fail_get = True
    asyncio.run(service.receive(c, "no, cancel it"))                   # TMS is still down: cannot verify
    assert any("could not check" in e["text"] for e in timeline(c) if e["kind"] == "system")


# 3
@pytest.mark.parametrize("text", ["don't call me, just deliver tomorrow evening", "leave the parcel with the guard, don't call me",
                                  "don't disturb me in the morning, come evening"])
def test_wanting_delivery_is_not_an_opt_out(text):
    assert not nlu.is_stop(text)
    c = conv()
    turn = agent.handle(c, text, MONDAY)
    assert turn.action is None and c["state"] != "opted_out"


def test_dont_disturb_in_the_morning_means_evening():
    c = conv()
    agent.handle(c, "don't disturb me in the morning, come evening", MONDAY)
    assert c["data"]["slot_parts"] == {"slot": "evening"}


# 4
def test_the_model_can_never_opt_a_customer_out(monkeypatch):
    fake, key = setup("llmstop")
    _model_says(monkeypatch, "stop")

    async def go():
        c, _ = await service.start("AW-llmstop", key)
        await service.receive(c, "hmm whatever dude")
        return c
    try:
        c = asyncio.run(go())
    finally:
        llm.transport = None
    assert service.load(c)["state"] != "opted_out"
    assert not any("opt" in p for p in fake.__dict__.get("paths", []))


# 5
def test_a_second_yes_after_booking_is_not_a_hand_off():
    c = conv()
    agent.handle(c, "kal shaam ko bhej do", MONDAY)
    assert agent.handle(c, "yes", MONDAY).action
    for _ in range(2):
        turn = agent.handle(c, "yes", MONDAY)
        assert turn.action is None and c["state"] == "resolved"


# 6
def test_second_chat_on_a_queued_shipment_hears_when_it_lands():
    fake, key, first = queued_booking("second")

    async def go():
        second, _ = await service.start("AW-second", key)
        await service.receive(second, f"{en_day()} evening")
        await service.receive(second, "yes")
        assert service.load(second)["data"].get("queued")
        fake.down = False
        await service.tick()
        return second
    second = asyncio.run(go())
    now = service.load(second)
    assert now["data"].get("booked") and not now["data"].get("queued")
    assert any("booked" in t.lower() for t in bot_texts(second))
    assert fake.calls("reattempt") and len(fake.calls("reattempt")) == 1


# 7
@pytest.mark.parametrize("text", ["ha ha ha", "ok 👎", "ok 😡", "yes 🙄", "haha"])
def test_a_laugh_or_a_thumbs_down_is_not_a_yes(text):
    c = asking()
    assert agent.handle(c, text, MONDAY).action is None, text


# 8
@pytest.mark.parametrize("text", ["dont msg me", "dont send me messages", "no more messages", "remove my number", "stop spamming me",
                                  "quit messaging", "எனக்கு மெசேஜ் அனுப்ப வேண்டாம்", "don't message me again"])
def test_missed_opt_out_wordings(text):
    assert agent.handle(conv(), text, MONDAY).action == ("opt_out", {}), text


# 9
def test_a_slot_that_is_not_ok_is_not_proposed():
    c = conv()
    agent.handle(c, "morning is not ok, come evening tomorrow", MONDAY)
    assert c["data"]["pending"] == ["reattempt", {"date": "2026-12-22", "slot": "evening"}]


# 10
@pytest.mark.parametrize("text", ["ஆமாங்க", "yes sir thank you", "yes, that works for me", "yes thanks", "haan ji thanks"])
def test_more_ways_to_say_yes(text):
    assert agent.handle(asking(), text, MONDAY).action, text


@pytest.mark.parametrize("text", ["yes, no problem", "why not", "no problem"])
def test_idioms_keep_the_pending_slot_and_ask_again(text):
    c = asking()
    turn = agent.handle(c, text, MONDAY)
    assert turn.action is None and c["state"] == "confirming" and c["data"]["pending"][0] == "reattempt", text


def test_refusals_are_still_refusals():
    for text in ["no", "no no no", "yes but no", "no thanks", "not now"]:
        c = asking()
        assert agent.handle(c, text, MONDAY).action is None and c["state"] != "resolved", text


# 11, 12, 13
def test_ops_text_is_masked_the_eval_message_is_capped_and_outcomes_add_up():
    from fastapi.testclient import TestClient

    from app.main import app
    fake, key = setup("ops11")

    async def go():
        c, _ = await service.start("AW-ops11", key)
        return c
    c = asyncio.run(go())
    with TestClient(app) as web:
        auth = ("ops", "test")
        assert web.post(f"/api/ops/conversations/{c}/takeover", auth=auth).status_code == 200
        web.post(f"/api/ops/conversations/{c}/messages", json={"text": "call me on 9876543210 or a@b.com"}, auth=auth)
        stored = " ".join(e["text"] for e in timeline(c) if e["kind"] == "ops")
        assert "9876543210" not in stored and "a@b.com" not in stored
        d, _ = asyncio.run(service.start("AW-ops11", key))
        r = web.post(f"/api/eval/conversations/{d}/messages", json={"text": "x" * 200000})
        assert r.status_code in (200, 404)
        assert all(len(e["text"]) <= 1000 for e in timeline(d) if e["kind"] == "customer")
        rep = web.get("/api/ops/report", auth=auth).json()
        assert sum(rep["outcomes"].values()) == rep["contacted"], rep["outcomes"]


# ---- final review of f34179e ----
NOT_OPT_OUTS = ["please stop sending it in the morning, send evening", "stop sending the parcel to my old address",
                "stop calling this number, call my wife", "don't call, I'm in a meeting", "don't message, call me instead",
                "do not contact me on this number, contact 9876543210", "don't call the landline", "dont text me, just send it",
                "my bus stop", "please stop the delivery"]


@pytest.mark.parametrize("text", NOT_OPT_OUTS)
def test_these_are_not_opt_outs(text):
    assert not nlu.is_stop(text), text
    c = conv()
    turn = agent.handle(c, text, MONDAY)
    assert turn.action is None and c["state"] != "opted_out", text


def test_stop_sending_it_in_the_morning_books_the_evening():
    c = conv()
    agent.handle(c, "please stop sending it in the morning, send evening", MONDAY)
    assert c["data"]["slot_parts"] == {"slot": "evening"}


@pytest.mark.parametrize("text", ["STOP", "stop", "Please stop.", "STOP delivery messages", "do not call me ever again", "no more messages",
                                  "dont text me", "remove my number", "stop messaging me", "I want it do not message me"])
def test_clear_opt_outs_still_opt_out(text):
    assert agent.handle(conv(), text, MONDAY).action == ("opt_out", {}), text


@pytest.mark.parametrize("text", ["ok thanks", "ok thank you", "fine thanks", "thanks"])
def test_polite_thanks_at_the_confirm_question_is_asked_again(text):
    c = asking()
    turn = agent.handle(c, text, MONDAY)
    assert turn.action is None and c["state"] == "confirming" and c["data"]["pending"][0] == "reattempt", text


def test_cancel_it_in_a_second_chat_stops_the_queued_booking():
    fake, key, first = queued_booking("secondcancel")

    async def go():
        second, _ = await service.start("AW-secondcancel", key)
        await service.receive(second, "cancel it")
        fake.down = False
        await service.tick()
        await service.tick()
        return second
    second = asyncio.run(go())
    assert not fake.calls("reattempt"), fake.ok                      # the booking from chat one was never sent
    assert service.load(second)["state"] == "human"


def test_when_the_first_chat_cancels_the_second_queued_chat_is_told():
    fake, key, first = queued_booking("firstcancels")

    async def go():
        second, _ = await service.start("AW-firstcancels", key)
        await service.receive(second, f"{en_day()} evening")
        await service.receive(second, "yes")
        assert service.load(second)["data"].get("queued")
        await service.receive(first, "no, cancel it")
        fake.down = False
        await service.tick()
        return second
    second = asyncio.run(go())
    now = service.load(second)
    assert not now["data"].get("queued") and now["state"] == "human", now["state"]
    assert not fake.calls("reattempt")
    assert any("team" in t.lower() or "contact" in t.lower() for t in bot_texts(second))


# ---- last wordings from the final review ----
@pytest.mark.parametrize("text", ["please stop messaging me, thank you", "STOP!!! I said stop", "I want to unsubscribe",
                                  "please do not send any more messages to me", "stop messaging me today", "बंद करो मैसेज",
                                  "மெசேஜ் அனுப்பாதீர்"])
def test_last_clear_opt_out_wordings(text):
    assert nlu.is_stop(text), text
    assert agent.handle(conv(), text, MONDAY).action == ("opt_out", {}), text


# ---- ops desk: see the order, cancel a waiting booking, serve a request ----
def _ops_web():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app), ("ops", "test")


def test_ops_can_see_the_order_and_cancel_a_waiting_booking():
    fake, key, c = queued_booking("opscancel")
    web, auth = _ops_web()
    with web:
        info = web.get(f"/api/ops/conversations/{c}/shipment", auth=auth).json()
        assert info["queued"] and info["writes"][0]["status"] == "pending"
        assert web.post(f"/api/ops/conversations/{c}/takeover", auth=auth).status_code == 200
        r = web.post(f"/api/ops/conversations/{c}/actions", json={"action": "cancel_queued"}, auth=auth)
        assert r.status_code == 200 and r.json()["cancelled"] == ["reattempt"]
        assert web.post(f"/api/ops/conversations/{c}/actions", json={"action": "cancel_queued"}, auth=auth).status_code == 409
        assert not web.get(f"/api/ops/conversations/{c}/shipment", auth=auth).json()["queued"]
    fake.down = False
    asyncio.run(service.tick())
    assert not fake.calls("reattempt")                                  # never sent after the desk cancelled it


def test_ops_can_book_a_reattempt_and_the_customer_is_told():
    from datetime import datetime, timedelta, timezone
    fake, key = spy("opsbook")

    async def go():
        c, _ = await service.start("AW-opsbook", key)
        return c
    c = asyncio.run(go())
    web, auth = _ops_web()
    day = datetime.now(timezone(timedelta(hours=5, minutes=30))).date() + timedelta(days=1)
    while day.weekday() == 6:
        day += timedelta(days=1)
    with web:
        body = {"action": "reattempt", "date": day.isoformat(), "slot": "evening"}
        assert web.post(f"/api/ops/conversations/{c}/actions", json=body, auth=auth).status_code == 409   # take over first
        web.post(f"/api/ops/conversations/{c}/takeover", auth=auth)
        assert web.post(f"/api/ops/conversations/{c}/actions", json={**body, "slot": "midnight"}, auth=auth).status_code == 422
        assert web.post(f"/api/ops/conversations/{c}/actions", json=body, auth=auth).json()["status"] == "done"
    assert len(fake.calls("reattempt")) == 1
    assert any("booked" in t.lower() for t in bot_texts(c))


def test_ops_return_cancels_a_waiting_booking_first():
    fake, key, c = queued_booking("opsrto")
    web, auth = _ops_web()
    with web:
        web.post(f"/api/ops/conversations/{c}/takeover", auth=auth)
        fake.down = False
        r = web.post(f"/api/ops/conversations/{c}/actions", json={"action": "rto"}, auth=auth)
        assert r.json()["status"] == "done"
    assert fake.calls("rto") and not fake.calls("reattempt")


def test_ops_actions_refuse_an_opted_out_customer():
    fake, key = spy("opsout")

    async def go():
        c, _ = await service.start("AW-opsout", key)
        await service.receive(c, "STOP")
        return c
    c = asyncio.run(go())
    web, auth = _ops_web()
    with web:
        assert web.post(f"/api/ops/conversations/{c}/actions", json={"action": "rto"}, auth=auth).status_code == 409


def test_ops_cancel_tells_the_customer():
    fake, key, c = queued_booking("opstell")
    web, auth = _ops_web()
    with web:
        before = len(bot_texts(c))
        assert web.post(f"/api/ops/conversations/{c}/actions", json={"action": "cancel_queued"}, auth=auth).status_code == 200
    assert len(bot_texts(c)) == before + 1


def test_ops_cannot_book_after_stop_in_another_chat():
    fake, key = spy("opsother")

    async def go():
        a, _ = await service.start("AW-opsother", key)
        b, _ = await service.start("AW-opsother", key)       # second chat, same customer
        await service.receive(a, "STOP")
        return b
    b = asyncio.run(go())
    web, auth = _ops_web()
    with web:
        web.post(f"/api/ops/conversations/{b}/takeover", auth=auth)
        r = web.post(f"/api/ops/conversations/{b}/actions", json={"action": "rto"}, auth=auth)
        assert r.status_code == 409
    assert not fake.calls("rto")


def test_ops_booking_cancels_a_waiting_booking_first():
    from datetime import datetime, timedelta, timezone
    fake, key, c = queued_booking("opsfirst")
    web, auth = _ops_web()
    day = datetime.now(timezone(timedelta(hours=5, minutes=30))).date() + timedelta(days=2)
    while day.weekday() == 6:
        day += timedelta(days=1)
    with web:
        web.post(f"/api/ops/conversations/{c}/takeover", auth=auth)
        fake.down = False
        body = {"action": "reattempt", "date": day.isoformat(), "slot": "morning"}
        assert web.post(f"/api/ops/conversations/{c}/actions", json=body, auth=auth).status_code in (200, 409)
    asyncio.run(service.tick())
    assert len(fake.calls("reattempt")) <= 1


@pytest.mark.parametrize("word", ["mangalvaar", "mangalwar", "guruwar", "guruvaar", "somwar", "budhwar", "shukrawar", "shaniwar"])
def test_hinglish_weekday_spellings(word):
    assert any(__import__("re").search(p, word) for p in nlu.WEEKDAYS), word


def test_window_never_ends_or_starts_on_sunday():
    from datetime import date, timedelta
    for n in range(14):
        d = date(2026, 12, 21) + timedelta(days=n)
        for hour in (0, 23):
            w = agent.window(d, hour)
            assert date.fromisoformat(w["first"]).weekday() != 6 and date.fromisoformat(w["last"]).weekday() != 6


@pytest.mark.parametrize("text", ["मेरा ऑर्डर कहां पर है", "मेरा ऑर्डर कहाँ है", "कहां है मेरा ऑर्डर", "mera order kaha h", "mera order kaha hai", "order kaha pe hai", "mera order kahan hai"])
def test_where_is_my_order_spellings(text):
    assert nlu.asks_status(text), text


def test_kaha_meaning_said_is_not_a_status_question():
    assert not nlu.asks_status("maine kaha tha kal bhej do")


def test_odd_tms_key_is_a_clean_error_not_a_500():
    web, _ = _ops_web()
    with web:
        for key in ["कुंजी-ключ", "key\nwith newline", "x" * 500, "   "]:
            r = web.post("/api/eval/conversations", json={"awb": "AW-1", "tms_api_key": key})
            assert r.status_code == 422, (key, r.status_code)


def test_blank_messages_are_kept_apart_from_misunderstood_ones():
    fake, key = spy("blank1")

    async def go():
        c, _ = await service.start("AW-blank1", key)
        first = await service.receive(c, "   ")
        mid = service.load(c)
        await service.receive(c, "tomorrow")            # a real message in between resets the count
        await service.receive(c, "")
        still = service.load(c)["state"]
        await service.receive(c, "")
        return c, first, mid, still
    c, first, mid, still = asyncio.run(go())
    assert first and mid["state"] == "open" and mid["data"].get("misses", 0) == 0
    assert still != "human"
    conv = service.load(c)
    assert conv["state"] == "human" and "empty messages" in conv["data"]["handoff"]


@pytest.mark.parametrize("text", ["in 8 days", "8 din baad", "after 9 days", "in 0 days"])
def test_far_day_counts_do_not_crash(text):
    from datetime import date
    assert nlu.day_offset(text, date(2026, 12, 28)) is not None


def test_garbage_session_cookie_is_401_not_500():
    web, _ = _ops_web()
    with web:
        web.cookies.clear()
        r = web.get("/api/ops/conversations", headers={"Cookie": "ndr_session=é|99999999999|2|é".encode("latin-1")})
        assert r.status_code in (401, 303, 307, 403)


def test_cancel_waiting_booking_puts_the_chat_in_the_team_queue():
    fake, key, c = queued_booking("opsq")
    web, auth = _ops_web()
    with web:
        assert web.post(f"/api/ops/conversations/{c}/actions", json={"action": "cancel_queued"}, auth=auth).status_code == 200
    conv = service.load(c)
    assert conv["state"] == "human" and "cancelled the waiting booking" in conv["data"]["handoff"]


def test_eight_days_away_gets_a_reply_not_a_crash():
    fake, key = spy("far8")

    async def go():
        c, _ = await service.start("AW-far8", key)
        return await service.receive(c, "in 8 days")
    assert asyncio.run(go())
