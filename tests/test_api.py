import httpx
from dates import en_day, te_day
from fastapi.testclient import TestClient

from app import service
from app.main import app
from app.security import digest
from app.tms import TMSClient

calls = []


def fake(request):
    calls.append((request.method, request.url.path))
    if request.url.path == "/v1/ndr":
        return httpx.Response(200, json={"data": [{
            "ndr_id": "N1", "awb": "A1", "brand": "Plum", "reason_code": "CUSTOMER_NOT_REACHABLE",
            "customer": {"name": "Test User", "phone": "9000000000"}, "address": {"city": "Pune"}}]})
    return httpx.Response(200, json={"ok": True})


def test_full_conversation_writes_once():
    service.clients[digest("k")] = TMSClient("http://tms", "k", transport=httpx.MockTransport(fake))
    with TestClient(app) as web:
        conv = web.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).json()
        url = f"/api/eval/conversations/{conv['conversation_id']}/messages"
        web.post(url, json={"text": f"{en_day()} evening works"})
        done = web.post(url, json={"text": "Yes, correct"}).json()
        web.post(url, json={"text": "Yes, correct"})
        assert "booked" in done["messages"][0]["text"]
        assert calls.count(("POST", "/v1/shipments/A1/reattempt")) == 1
        assert web.get("/api/ops/metrics", auth=("ops", "test")).json()["rescued"] == 1
        assert web.get("/api/ops/metrics", auth=("ops", "bad")).status_code == 401


def test_health_accepts_head():
    with TestClient(app) as web:
        assert web.head("/health").status_code == 200


def test_one_reminder_then_ops_and_stop_covers_other_chats(monkeypatch):
    import asyncio

    from app import config
    monkeypatch.setattr(config, "REMIND_AFTER_MIN", 0)
    service.clients[digest("r")] = TMSClient("http://tms", "r", transport=httpx.MockTransport(fake))

    async def run():
        quiet, _ = await service.start("A1", "r")
        await service.tick()
        await service.tick()
        await service.tick()
        bot = [e for e in timeline(quiet) if e["kind"] == "bot"]
        assert len(bot) == 2 and service.load(quiet)["state"] == "human"
        first, _ = await service.start("A1", "r")
        second, _ = await service.start("A1", "r")
        await service.receive(first, "STOP")
        assert await service.receive(second, f"{en_day()} evening") == []
    from app.main import timeline
    asyncio.run(run())


def test_chat_page_info_is_branded_and_color_is_safe():
    service.clients[digest("k")] = TMSClient("http://tms", "k", transport=httpx.MockTransport(fake))
    with TestClient(app) as web:
        conv = web.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "k"}).json()["conversation_id"]
        info = web.get(f"/api/chat/{conv}/info").json()
        assert info["name"] == "Plum" and info["color"] == "#7c3aed"
        assert web.get("/api/chat/nope/info").status_code == 404
    from app import brands
    assert brands.safe_color("red;background:url(x)") == "#0f766e"


def test_waiting_customer_gets_a_time_then_quiet_and_ops_takeover_stays_silent():
    service.clients[digest("h")] = TMSClient("http://tms", "h", transport=httpx.MockTransport(fake))
    with TestClient(app) as web:
        conv = web.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "h"}).json()
        cid = conv["conversation_id"]
        url = f"/api/eval/conversations/{cid}/messages"
        first = web.post(url, json={"text": "I want to talk to a human"}).json()["messages"]
        assert "within" in first[0]["text"]                      # handoff says when to expect a reply
        second = web.post(url, json={"text": "hello?"}).json()["messages"]
        assert "within" in second[0]["text"]                     # one holding reply, with the time
        third = web.post(url, json={"text": "hello??"}).json()["messages"]
        assert third == []                                       # then quiet, not repeated every message
        web.post(f"/api/ops/conversations/{cid}/takeover", auth=("ops", "test"))
        assert web.post(url, json={"text": "anyone?"}).json()["messages"] == []


def test_repeat_says_the_last_message_again():
    service.clients[digest("p")] = TMSClient("http://tms", "p", transport=httpx.MockTransport(fake))
    with TestClient(app) as web:
        conv = web.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "p"}).json()
        url = f"/api/eval/conversations/{conv['conversation_id']}/messages"
        again = web.post(url, json={"text": "repeat"}).json()["messages"]
        assert again[0]["text"] == conv["messages"][0]["text"]
        assert web.post(url, json={"text": "dobara bolo"}).json()["messages"][0]["text"] == conv["messages"][0]["text"]


def test_when_is_my_delivery_after_booking_gets_the_booking_not_a_handoff():
    service.clients[digest("s")] = TMSClient("http://tms", "s", transport=httpx.MockTransport(fake))
    with TestClient(app) as web:
        conv = web.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": "s"}).json()
        url = f"/api/eval/conversations/{conv['conversation_id']}/messages"
        web.post(url, json={"text": f"{en_day()} evening works"})
        web.post(url, json={"text": "yes"})
        info = web.post(url, json={"text": "when will it come?"}).json()["messages"][0]["text"]
        assert "booked" in info
        assert calls.count(("POST", "/v1/shipments/A1/reattempt")) >= 1


def _chat(web, key):
    service.clients[digest(key)] = TMSClient("http://tms", key, transport=httpx.MockTransport(fake))
    conv = web.post("/api/eval/conversations", json={"awb": "A1", "tms_api_key": key}).json()
    url = f"/api/eval/conversations/{conv['conversation_id']}/messages"
    return conv, url, lambda t: web.post(url, json={"text": t}).json()["messages"]


def test_thanks_and_bye_after_booking_do_not_go_to_a_human():
    with TestClient(app) as web:
        conv, url, say_ = _chat(web, "n1")
        say_(f"{en_day()} evening works"); say_("yes")
        for text in ("ok bye", "thanks", "ok got it", "धन्यवाद"):
            reply = say_(text)[0]["text"]
            assert "team" not in reply.lower() and "टीम" not in reply, text
        assert service.load(conv["conversation_id"])["state"] == "resolved"


def test_status_after_booking_in_hindi_script_and_live_status_text():
    with TestClient(app) as web:
        conv, url, say_ = _chat(web, "n2")
        say_(f"{en_day()} evening works"); say_("yes")
        assert "Current status" in say_("is my order picked up?")[0]["text"]
        assert "अभी की स्थिति" in say_("मेरा ऑर्डर हुआ कि नहीं")[0]["text"]


def test_status_before_booking_says_not_confirmed_then_asks_again():
    with TestClient(app) as web:
        conv, url, say_ = _chat(web, "n3")
        text = say_("hello mera order ka status kya hai")[0]["text"]
        assert text.startswith("Abhi aapki delivery confirm nahi hui hai") or text.startswith("Your delivery is not confirmed yet")
        assert "Sunday" in text or "din" in text


def test_hello_three_times_is_not_three_misses():
    with TestClient(app) as web:
        conv, url, say_ = _chat(web, "n4")
        for _ in range(4):
            say_("hello")
        assert service.load(conv["conversation_id"])["state"] == "open"


def test_chat_info_has_strip_text():
    with TestClient(app) as web:
        conv, url, say_ = _chat(web, "n5")
        assert "delivery day" in web.get(f"/api/chat/{conv['conversation_id']}/info").json()["strip"]
        say_(f"{en_day()} evening works"); say_("yes")
        assert web.get(f"/api/chat/{conv['conversation_id']}/info").json()["strip"].startswith("Done: Delivery ")


def fake_boat(request):
    """Same as fake, but for a brand that offers every language (Plum does not offer Telugu)."""
    if request.url.path == "/v1/ndr":
        return httpx.Response(200, json={"data": [{
            "ndr_id": "N9", "awb": "A9", "brand": "boAt", "reason_code": "CUSTOMER_NOT_REACHABLE",
            "customer": {"name": "Test User", "phone": "9000000001"}, "address": {"city": "Pune"}}]})
    return httpx.Response(200, json={"ok": True})


def test_telugu_conversation_books_and_speaks_telugu():
    service.clients[digest("te1")] = TMSClient("http://tms", "te1", transport=httpx.MockTransport(fake_boat))
    with TestClient(app) as web:
        conv = web.post("/api/eval/conversations", json={"awb": "A9", "tms_api_key": "te1"}).json()
        murl = f"/api/eval/conversations/{conv['conversation_id']}/messages"
        say_ = lambda t: web.post(murl, json={"text": t}).json()["messages"]
        first = say_(f"{te_day()} సాయంత్రం")[0]["text"]
        assert "నిర్ధారించండి" in first
        assert "అంకెలు" not in first
        done = say_("అవును")[0]["text"]
        assert "బుక్ అయింది" in done
        history = web.get(f"/api/chat/{conv['conversation_id']}").json()
        last = [e for e in history if e["kind"] == "bot"][-1]
        assert last["vlang"] == "te-IN" and last["speech"]


def test_hinglish_is_spoken_with_hindi_wording_and_hindi_voice():
    with TestClient(app) as web:
        conv, url, say_ = _chat(web, "hg1")
        say_(f"{en_day()} shaam")
        history = web.get(f"/api/chat/{conv['conversation_id']}").json()
        last = [e for e in history if e["kind"] == "bot"][-1]
        assert last["text"].startswith("Confirm karein") and last["vlang"] == "hi-IN"
        assert "पुष्टि करें" in last["speech"] and "Sat" not in last["speech"] and "Mon" not in last["speech"]


def test_old_database_gets_the_new_event_columns():
    from sqlalchemy import create_engine, inspect, text
    e = create_engine("sqlite:///:memory:")
    with e.begin() as db:
        db.execute(text("create table events (id integer primary key, conversation_id text, at text, kind text, text text)"))
    from app import db as appdb
    old, appdb.engine = appdb.engine, e
    try:
        appdb._add_missing_columns()
        assert {"speech", "vlang"} <= {c["name"] for c in inspect(e).get_columns("events")}
    finally:
        appdb.engine = old
