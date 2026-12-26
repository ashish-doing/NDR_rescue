"""Cases found by an outside review of commit 0410e35. Each one used to write the wrong thing or answer wrongly."""
import asyncio
from datetime import date

import httpx
import pytest
from dates import en_day

from app import agent, llm, nlu, service
from app.main import timeline
from app.security import digest
from app.tms import TMSClient

MONDAY = date(2026, 12, 21)


def conv(reason="CUSTOMER_NOT_REACHABLE"):
    return {"state": "open", "language": "en", "reason": reason, "data": {}}


def asking():
    c = conv()
    agent.handle(c, "kal shaam ko bhej do", MONDAY)
    assert c["state"] == "confirming"
    return c


NOT_A_YES = ["ji nahi", "bilkul nahi", "ok no", "correct nahi hai", "confirm nahi karna", "ok wait", "ok I will think",
             "theek hai par abhi mat karo", "ok call me first", "ji, aap kaun?", "yes?", "ha ha very funny", "ok what is the price?",
             "done with you people", "ok but change address", "haan nahi chahiye", "sure, not needed", "yes but I want to cancel",
             "venam", "illai", "ok cancel it", "ok no thanks", "hmm let me see"]


@pytest.mark.parametrize("text", NOT_A_YES)
def test_nothing_is_written_unless_the_whole_reply_is_a_yes(text):
    c = asking()
    assert agent.handle(c, text, MONDAY).action is None, text
    assert c["state"] != "resolved"


YES = ["yes", "Yes!", "ok", "okay bhai", "haan ji", "bilkul sahi hai", "theek hai", "kar do", "👍", "you got it", "go ahead",
       "ஆமாம்", "ஓகே", "சரி", "seri", "aama", "aamam", "అవును", "हाँ", "ठीक है", "yes please", "sahi hai sir"]


@pytest.mark.parametrize("text", YES)
def test_plain_yes_in_five_languages_still_books(text):
    c = asking()
    turn = agent.handle(c, text, MONDAY)
    assert turn.action == ("reattempt", {"date": "2026-12-22", "slot": "evening"}), text


def test_cancel_while_confirming_asks_about_returning_not_about_the_day():
    c = asking()
    turn = agent.handle(c, "ok cancel it", MONDAY)
    assert turn.action is None and c["state"] == "confirming" and c["data"]["pending"][0] == "rto"


@pytest.mark.parametrize("text", ["naalaiku maalai", "நாளைக்கு மாலை", "naalai maalai venum"])
def test_tanglish_day_and_slot(text):
    c = conv()
    agent.handle(c, text, MONDAY)
    assert c["data"]["pending"] == ["reattempt", {"date": "2026-12-22", "slot": "evening"}]


@pytest.mark.parametrize("text", ["please stop", "leave me alone", "do not disturb", "band karo ye sab", "Please stop."])
def test_soft_opt_outs_are_opt_outs(text):
    assert agent.handle(conv(), text, MONDAY).action == ("opt_out", {})


def test_stop_the_delivery_is_not_an_opt_out():
    assert not nlu.is_stop("please stop the delivery")


@pytest.mark.parametrize("text", ["worst case send tomorrow evening", "useless phone. tomorrow morning"])
def test_rude_but_asking_for_a_slot_is_a_booking_not_abuse(text):
    c = conv()
    agent.handle(c, text, MONDAY)
    assert c["state"] == "confirming"


def test_is_this_a_scam_goes_to_a_person_not_to_the_abuse_close():
    c = conv()
    agent.handle(c, "is this a scam?", MONDAY)
    assert c["state"] == "human" and c["data"]["handoff"]


def test_strong_abuse_still_closes():
    c = conv()
    agent.handle(c, "you idiots", MONDAY)
    assert c["state"] == "closed"


@pytest.mark.parametrize("text", ["please cancel the morning slot, make it evening", "i don't want it in the morning",
                                  "cancel the morning slot"])
def test_cancelling_a_slot_is_not_returning_the_order(text):
    assert not nlu.wants_rto(text)
    c = conv()
    turn = agent.handle(c, text, MONDAY)
    assert turn.action is None and (c["data"].get("pending") or [None])[0] != "rto"


def test_cancel_the_slot_make_it_evening_asks_for_the_day():
    c = conv()
    agent.handle(c, "please cancel the morning slot, make it evening", MONDAY)
    assert c["data"]["slot_parts"] == {"slot": "evening"}


def test_real_cancel_still_goes_to_return():
    assert nlu.wants_rto("cancel my order") and nlu.wants_rto("I never ordered this")


def test_dont_come_tomorrow_morning_does_not_propose_tomorrow_morning():
    c = conv()
    agent.handle(c, "don't come tomorrow morning", MONDAY)
    assert c["state"] != "confirming" and not c["data"].get("slot_parts")


def test_out_of_town_till_friday_is_not_a_request_for_friday():
    c = conv()
    agent.handle(c, "I am out of town till Friday", MONDAY)
    assert c["state"] != "confirming" and not c["data"].get("slot_parts")


@pytest.mark.parametrize("text, line1, landmark", [
    ("14 Gandhi Road near SBI bank 226010", "14 Gandhi Road", "SBI bank"),
    ("Sharma Niwas, opposite water tank, Gomti Nagar 226010", "Sharma Niwas, Gomti Nagar", "water tank"),
])
def test_address_shapes_the_judge_tried(text, line1, landmark):
    assert nlu.address(text) == {"line1": line1, "landmark": landmark}
    c = conv("ADDRESS_ISSUE")
    agent.handle(c, text, MONDAY)
    assert c["data"]["pending"] == ["address", {"line1": line1, "landmark": landmark, "pincode": "226010"}]


def test_pincode_with_a_booking_sentence_is_not_an_address():
    assert nlu.address("mera pincode 226010 hai please kal bhej do") == {}


def test_scam_is_not_read_as_evening():
    assert nlu.slot("is this a scam") is None


def test_model_never_sees_address_like_text(monkeypatch):
    monkeypatch.setattr(llm.config, "LLM_API_KEY", "k")
    monkeypatch.setattr(llm.config, "LLM_MODEL", "m")
    assert llm.allowed("kal bhej do", "CUSTOMER_NOT_REACHABLE")
    for text in ("near Gandhi road", "flat no b", "opposite water tank", "my address is different"):
        assert not llm.allowed(text, "CUSTOMER_NOT_REACHABLE")


def _model_says(monkeypatch, answer):
    monkeypatch.setattr(llm.config, "LLM_API_KEY", "k")
    monkeypatch.setattr(llm.config, "LLM_MODEL", "m")
    llm.transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": answer}}]}))


def test_model_answers_outside_the_fixed_list_are_dropped(monkeypatch):
    _model_says(monkeypatch, "sure, book it")
    assert asyncio.run(llm.simplify("hmm theek")) is None
    _model_says(monkeypatch, "stop")
    assert asyncio.run(llm.simplify("hmm whatever dude")) is None          # the model can never opt a customer out
    llm.transport = None


# ---- the service: a TMS that can be switched off, and slow writes ----
class Fake:
    def __init__(self, tag):
        self.tag, self.down, self.reject, self.delay, self.sent = tag, False, False, 0, 0

    async def __call__(self, request):
        if request.url.path == "/v1/ndr":
            return httpx.Response(200, json={"data": [{"ndr_id": f"J-{self.tag}", "awb": f"AW-{self.tag}", "brand": "Plum",
                                                       "reason_code": "CUSTOMER_NOT_REACHABLE",
                                                       "customer": {"name": "Test User", "phone": f"9{abs(hash(self.tag)) % 10**9:09d}"},
                                                       "address": {"city": "Pune"}}]})
        if request.method == "POST":
            if self.delay:
                await asyncio.sleep(self.delay)
            if self.down:
                return httpx.Response(503, json={})
            if self.reject:
                return httpx.Response(422, json={"error": "no"})
            self.sent += 1
        return httpx.Response(200, json={"ok": True, "timeline": []})


async def _nosleep(_):
    pass


def setup(tag):
    fake = Fake(tag)
    key = f"judge-{tag}"
    service.clients[digest(key)] = TMSClient("http://tms", key, transport=httpx.MockTransport(fake), sleep=_nosleep, max_tries=2)
    return fake, key


def bot_texts(conv_id):
    return [e["text"] for e in timeline(conv_id) if e["kind"] == "bot"]


def test_not_booked_while_the_tms_is_down_and_booked_once_it_comes_back():
    fake, key = setup("down")
    fake.down = True

    async def run():
        c, _ = await service.start("AW-down", key)
        await service.receive(c, f"{en_day()} evening")
        await service.receive(c, "yes")
        asked = (await service.receive(c, "where is my order?"))[0]
        assert "booked" not in asked.lower() and "not confirmed" in asked.lower() or "yet" in asked.lower()
        assert service.load(c)["data"].get("queued") and not service.load(c)["data"].get("booked")
        fake.down = False
        await service.tick()
        assert service.load(c)["data"].get("booked") and not service.load(c)["data"].get("queued")
        assert sum("booked" in t.lower() for t in bot_texts(c)) == 1
        return c
    asyncio.run(run())


def test_worker_and_chat_never_both_send_the_same_write():
    fake, key = setup("slow")
    fake.delay = 0.25

    async def run():
        c, _ = await service.start("AW-slow", key)
        await service.receive(c, f"{en_day()} evening")
        task = asyncio.create_task(service.receive(c, "yes"))
        await asyncio.sleep(0.05)
        await service.tick()                       # runs while the chat's write is still in flight
        await task
        await service.tick()
        assert sum("booked" in t.lower() for t in bot_texts(c)) == 1
        assert fake.sent == 1
    asyncio.run(run())


def test_second_chat_for_a_booked_shipment_gets_the_same_answer_not_a_person():
    fake, key = setup("again")

    async def run():
        first, _ = await service.start("AW-again", key)
        await service.receive(first, f"{en_day()} evening")
        await service.receive(first, "yes")
        second, _ = await service.start("AW-again", key)
        await service.receive(second, f"{en_day()} evening")
        reply = (await service.receive(second, "yes"))[0]
        assert "booked" in reply.lower() and service.load(second)["state"] == "resolved"
        assert fake.sent == 1                       # not sent again
        third, _ = await service.start("AW-again", key)
        await service.receive(third, f"{en_day()} morning")
        await service.receive(third, "yes")
        assert service.load(third)["state"] == "human" and "different change" in service.load(third)["data"]["handoff"]
    asyncio.run(run())


def test_a_rejected_write_can_be_tried_again_later():
    fake, key = setup("rej")
    fake.reject = True

    async def run():
        first, _ = await service.start("AW-rej", key)
        await service.receive(first, f"{en_day()} evening")
        await service.receive(first, "yes")
        assert service.load(first)["state"] == "human" and "rejected" in service.load(first)["data"]["handoff"]
        assert not service.load(first)["data"].get("booked")
        fake.reject = False
        second, _ = await service.start("AW-rej", key)
        await service.receive(second, f"{en_day()} evening")
        await service.receive(second, "yes")
        assert service.load(second)["data"].get("booked") and fake.sent == 1
    asyncio.run(run())


def test_model_yes_cannot_book(monkeypatch):
    fake, key = setup("llmyes")
    _model_says(monkeypatch, "yes")

    async def run():
        c, _ = await service.start("AW-llmyes", key)
        await service.receive(c, f"{en_day()} evening")
        await service.receive(c, "hmmmm lets see")
        assert fake.sent == 0 and service.load(c)["state"] != "resolved"
    try:
        asyncio.run(run())
    finally:
        llm.transport = None


def test_handoff_reason_is_listed_and_waiting_chats_come_first():
    from fastapi.testclient import TestClient

    from app.main import app
    fake, key = setup("list")

    async def run():
        a, _ = await service.start("AW-list", key)
        await service.receive(a, "I want to talk to a human")
        b, _ = await service.start("AW-list", key)
        return a, b
    a, b = asyncio.run(run())
    with TestClient(app) as web:
        rows = web.get("/api/ops/conversations", auth=("ops", "test")).json()
        mine = {r["id"]: r for r in rows}
        assert mine[a]["waiting"] and "person" in mine[a]["handoff"]
        assert rows[0]["waiting"]                                   # waiting chats first
        assert not mine[b]["waiting"]


def test_forged_forwarded_for_does_not_change_the_address_we_rate_limit():
    from app import guard

    class R:
        headers = {"x-forwarded-for": "1.2.3.4, 203.0.113.9"}
        client = None
    assert guard.client_ip(R()) == "203.0.113.9"


@pytest.mark.parametrize("text", ["I am not at home tomorrow", "bahar hu kal", "tomorrow morning not possible", "can't do tomorrow",
                                  "kal subah nahi chalega", "don't deliver tomorrow"])
def test_a_day_the_customer_cannot_do_is_never_proposed(text):
    c = conv()
    agent.handle(c, text, MONDAY)
    assert c["state"] != "confirming" and not (c["data"].get("slot_parts") or {}).get("date"), text


@pytest.mark.parametrize("text, slot", [("tuesday not possible, wednesday evening", {"date": "2026-12-23", "slot": "evening"}),
                                        ("evening nahi, morning chalega, kal", {"date": "2026-12-22", "slot": "morning"}),
                                        ("kal mat aana, parso aao", {"date": "2026-12-23"})])
def test_the_part_the_customer_wants_is_still_read(text, slot):
    c = conv()
    agent.handle(c, text, MONDAY)
    assert c["data"]["slot_parts"] == slot


@pytest.mark.parametrize("text", ["rehne do", "leave it", "forget it", "chhodo"])
def test_drop_it_is_a_no(text):
    assert nlu.is_no(text) and not nlu.is_yes(text)
