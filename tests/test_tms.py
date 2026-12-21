import asyncio

import httpx
import pytest

from app.tms import RateLimiter, TMSClient, TMSError, TMSUnavailable


async def no_sleep(_):
    pass


class FakeTMS:
    """Behaves like the real one, but we choose what goes wrong."""
    def __init__(self, faults=()):
        self.faults = list(faults)
        self.bookings = {}          # idempotency key -> booking
        self.seen_keys = []

    def handle(self, request):
        fault = self.faults.pop(0) if self.faults else None
        if fault == "500":
            return httpx.Response(500)
        if fault == "429":
            return httpx.Response(429, headers={"Retry-After": "2"})
        if fault == "reject":
            return httpx.Response(422, text="pincode not serviceable")
        key = request.headers.get("Idempotency-Key")
        if key:
            self.seen_keys.append(key)
            self.bookings.setdefault(key, request.content)
        if fault == "lost":         # saved, but the reply never arrives
            raise httpx.ReadTimeout("lost", request=request)
        return httpx.Response(200, json={"ok": True})


def client(fake, sleep=no_sleep):
    return TMSClient("http://tms", "k", transport=httpx.MockTransport(fake.handle), sleep=sleep)


def book(c):
    return c.reattempt("AWB1", "NDR1", "2026-12-23", "morning")


def test_lost_response_books_only_once():
    fake = FakeTMS(["lost"])
    asyncio.run(book(client(fake)))
    assert len(fake.seen_keys) == 2 and len(fake.bookings) == 1


def test_500_is_retried():
    fake = FakeTMS(["500", "500"])
    assert asyncio.run(book(client(fake))) == {"ok": True}


def test_429_waits_as_told():
    waits = []
    async def record(s):
        waits.append(s)
    asyncio.run(book(client(FakeTMS(["429"]), record)))
    assert waits == [2.0]


def test_rejection_is_not_retried():
    fake = FakeTMS(["reject", None])
    with pytest.raises(TMSError):
        asyncio.run(book(client(fake)))
    assert fake.faults == [None]


def test_gives_up_after_max_tries():
    with pytest.raises(TMSUnavailable):
        asyncio.run(book(client(FakeTMS(["500"] * 5))))


def test_limiter_never_exceeds_window():
    now = [0.0]
    async def advance(s):
        now[0] += s
    limiter = RateLimiter(clock=lambda: now[0], sleep=advance)
    async def run():
        times = []
        for _ in range(65):
            await limiter.acquire()
            times.append(now[0])
        return times
    t = asyncio.run(run())
    assert all(t[i + 30] - t[i] >= 60 for i in range(35))
