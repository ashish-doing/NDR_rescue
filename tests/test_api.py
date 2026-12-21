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
