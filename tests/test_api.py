import httpx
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
        web.post(url, json={"text": "tomorrow evening works"})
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
        assert await service.receive(second, "tomorrow evening") == []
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
        web.post(url, json={"text": "tomorrow evening works"})
        web.post(url, json={"text": "yes"})
        info = web.post(url, json={"text": "when will it come?"}).json()["messages"][0]["text"]
        assert "booked" in info
        assert calls.count(("POST", "/v1/shipments/A1/reattempt")) >= 1
