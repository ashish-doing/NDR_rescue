from datetime import datetime, timedelta, timezone

import httpx
from dates import en_day
from fastapi.testclient import TestClient
from sqlalchemy import update

from app import config, guard, service
from app.db import conversations, engine
from app.main import app, chat_limit, login_fails
from app.security import digest
from app.tms import TMSClient


def fake(request):
    if request.url.path == "/v1/ndr":
        return httpx.Response(200, json={"data": [{
            "ndr_id": "G1", "awb": "G1", "brand": "Plum", "reason_code": "CUSTOMER_NOT_REACHABLE",
            "customer": {"name": "Test User", "phone": "9000000001"}, "address": {"city": "Pune"}}]})
    return httpx.Response(200, json={"ok": True})


def start(web, key):
    service.clients[digest(key)] = TMSClient("http://tms", key, transport=httpx.MockTransport(fake))
    return web.post("/api/eval/conversations", json={"awb": "G1", "tms_api_key": key}).json()["conversation_id"]


def test_window_blocks_after_limit():
    w = guard.Window(2, 60)
    assert w.check("a") and w.check("a") and not w.check("a") and w.check("b")


def test_chat_flood_is_limited():
    chat_limit.hits.clear()
    with TestClient(app) as web:
        cid = start(web, "g1")
        codes = [web.post(f"/api/chat/{cid}", json={"text": "hello"}).status_code for _ in range(25)]
        assert codes[:20] == [200] * 20 and 429 in codes[20:]


def test_old_chat_link_expires():
    with TestClient(app) as web:
        cid = start(web, "g2")
        assert web.get(f"/api/chat/{cid}").status_code == 200
        old = datetime.now(timezone.utc) - timedelta(hours=config.CHAT_TTL_HOURS + 1)
        with engine.begin() as db:
            db.execute(update(conversations).where(conversations.c.id == cid).values(created_at=old))
        assert web.get(f"/api/chat/{cid}").status_code == 410
        assert web.post(f"/api/chat/{cid}", json={"text": "hi"}).status_code == 410


def test_wrong_passwords_lock_out_then_right_one_is_refused_too():
    login_fails.hits.clear()
    with TestClient(app) as web:
        for _ in range(8):
            assert web.get("/api/ops/metrics", auth=("ops", "nope")).status_code == 401
        assert web.get("/api/ops/metrics", auth=("ops", "test")).status_code == 429
    login_fails.hits.clear()


def test_two_ops_users_and_takeover_is_signed(monkeypatch):
    login_fails.hits.clear()
    monkeypatch.setattr(config, "OPS_USERS", "asha:pw1,ravi:pw2")
    with TestClient(app) as web:
        cid = start(web, "g3")
        assert web.get("/api/ops/metrics", auth=("asha", "pw1")).status_code == 200
        assert web.get("/api/ops/metrics", auth=("asha", "pw2")).status_code == 401
        web.post(f"/api/ops/conversations/{cid}/takeover", auth=("ravi", "pw2"))
        texts = [e["text"] for e in web.get(f"/api/ops/conversations/{cid}", auth=("ops", "test")).json()]
        assert "Ops took over (ravi)" in texts
    login_fails.hits.clear()


def test_voice_webhook_talks_to_the_agent_and_signature_is_checked(monkeypatch):
    with TestClient(app) as web:
        cid = start(web, "g4")
        ring = web.post(f"/api/voice/{cid}", content="")
        assert "<Gather" in ring.text and "could not reach you" in ring.text
        said = web.post(f"/api/voice/{cid}", content=f"SpeechResult={en_day()}+shaam+ko+bhej+do")
        assert 'language="hi-IN"' in said.text and "<Gather" in said.text
        done = web.post(f"/api/voice/{cid}", content="SpeechResult=haan")
        assert "<Hangup/>" in done.text and "<Gather" not in done.text
        monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", "secret")
        monkeypatch.setattr(config, "PUBLIC_URL", "https://x.test")
        assert web.post(f"/api/voice/{cid}", content="").status_code == 403
        from app import voice
        good = voice.signature(f"https://x.test/api/voice/{cid}", {})
        assert web.post(f"/api/voice/{cid}", content="", headers={"X-Twilio-Signature": good}).status_code == 200


def test_call_button_is_off_without_twilio_settings():
    with TestClient(app) as web:
        cid = start(web, "g5")
        assert web.post(f"/api/ops/conversations/{cid}/call", json={"to": "+910000000000"},
                        auth=("ops", "test")).status_code == 501


def test_report_counts_rescues_by_reason_and_language():
    with TestClient(app) as web:
        cid = start(web, "g6")
        url = f"/api/eval/conversations/{cid}/messages"
        web.post(url, json={"text": f"{en_day()} shaam ko bhej do"})
        web.post(url, json={"text": "haan"})
        r = web.get("/api/ops/report", auth=("ops", "test")).json()
        assert r["rescued"] >= 1 and r["by_reason"][0]["key"] == "CUSTOMER_NOT_REACHABLE"
        assert any(i["key"] == "hinglish" for i in r["by_language"])
        assert r["outcomes"]["rescued"] == r["rescued"]
        assert web.get("/report", auth=("ops", "test"), follow_redirects=False).status_code == 303      # pages need the login cookie
        assert web.get("/report", follow_redirects=False).headers["location"].startswith("/login")


def test_language_toggle_changes_reply_language_and_is_limited_to_brand_languages():
    with TestClient(app) as web:
        cid = start(web, "g7")
        assert web.post(f"/api/chat/{cid}/language", json={"lang": "hi"}).status_code == 200
        assert web.get(f"/api/chat/{cid}/info").json()["language"] == "hi"
        assert web.post(f"/api/chat/{cid}/language", json={"lang": "ta"}).status_code == 400    # Plum has no Tamil
        assert web.post(f"/api/chat/{cid}/language", json={"lang": "fr"}).status_code == 400
        web.post(f"/api/chat/{cid}", json={"text": "ok"})          # no language signal: keeps Hindi
        last = web.get(f"/api/chat/{cid}").json()[-1]["text"]
        assert any("\u0900" <= ch <= "\u097F" for ch in last)


def test_console_config_says_whether_calls_are_on(monkeypatch):
    with TestClient(app) as web:
        assert web.get("/api/ops/config", auth=("ops", "test")).json()["calls"] is False


def test_landing_is_public_and_console_is_not():
    with TestClient(app) as web:
        assert web.get("/").status_code == 200 and "Redeliver" in web.get("/api/public").json()["product"]
        assert web.get("/ui.css").status_code == 200
        r = web.get("/console", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login")      # no browser popup
        assert web.get("/console", auth=("ops", "test"), follow_redirects=False).status_code == 303
        assert "password" not in web.get("/api/public").text.lower()


def test_poller_stops_at_the_total_limit_even_after_restart(monkeypatch):
    import asyncio
    from app import main
    key = "poll-key"
    ndrs = [{"ndr_id": f"P{i}", "awb": f"P{i}", "brand": "Plum", "reason_code": "CUSTOMER_NOT_REACHABLE",
             "customer": {"name": "T U", "phone": f"90000000{i:02d}"}, "address": {"city": "Pune"}} for i in range(6)]

    def tms(request):
        if request.url.path == "/v1/ndr":
            return httpx.Response(200, json={"data": ndrs, "page": 1, "per_page": 50, "total": 6, "next_page": None})
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(config, "TMS_API_KEY", key)
    monkeypatch.setattr(config, "POLL_LIMIT", 3)
    service.clients[digest(key)] = TMSClient("http://tms", key, transport=httpx.MockTransport(tms))
    with TestClient(app):
        asyncio.run(main.poll_once())
        asyncio.run(main.poll_once())               # a second run, like after a restart
        with engine.begin() as db:
            from sqlalchemy import func, select
            total = db.execute(select(func.count()).select_from(conversations)
                               .where(conversations.c.tenant == digest(key))).scalar()
    assert total == 3


def test_login_form_sets_a_cookie_and_logout_clears_it(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "OPS_USERS", "ashish:s3cret-pass")
    with TestClient(app) as web:
        assert web.post("/api/login", json={"username": "ashish", "password": "wrong"}).status_code == 401
        assert web.get("/api/ops/me").status_code == 401
        ok = web.post("/api/login", json={"username": "ashish", "password": "s3cret-pass"})
        assert ok.status_code == 200 and "httponly" in ok.headers["set-cookie"].lower()
        assert web.get("/api/ops/me").json() == {"user": "ashish", "name": "Ashish"}
        assert web.get("/console", follow_redirects=False).status_code == 200
        old = web.cookies.get("ndr_session")
        web.post("/api/logout")
        assert web.get("/api/ops/me").status_code == 401
        web.cookies.set("ndr_session", old)             # a copied cookie is dead after sign out
        assert web.get("/api/ops/me").status_code == 401
        web.cookies.clear()
        assert "WWW-Authenticate" not in web.get("/api/ops/me").headers
        web.cookies.set("ndr_session", "ashish|9999999999|forged")
        assert web.get("/api/ops/me").status_code == 401


def test_browser_remembered_password_does_not_open_pages_after_sign_out():
    with TestClient(app) as web:
        assert web.get("/console", auth=("ops", "test"), follow_redirects=False).status_code == 303
        assert web.get("/api/ops/metrics", auth=("ops", "test")).status_code == 200     # scripts can still use Basic on the API


def test_security_headers_and_cross_site_post_refused():
    with TestClient(app) as web:
        h = web.get("/login").headers
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
        assert "frame-ancestors 'none'" in h["content-security-policy"]
        assert h["cache-control"] == "no-store" and "noindex" in h["x-robots-tag"]
        assert "content-security-policy" not in web.get("/docs").headers      # Swagger needs its CDN
        bad = web.post("/api/login", json={"username": "ops", "password": "test"}, headers={"origin": "https://evil.example"})
        assert bad.status_code == 403
        ok = web.post("/api/login", json={"username": "ops", "password": "test"}, headers={"origin": "http://testserver"})
        assert ok.status_code == 200
