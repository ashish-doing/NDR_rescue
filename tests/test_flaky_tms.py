"""Whole system against a TMS that fails at random and loses replies to writes that succeeded."""
import asyncio
import random
from datetime import datetime, timedelta, timezone

import fake_tms
import httpx

from app import service
from app.security import digest
from app.tms import RateLimiter, TMSClient

IST = timezone(timedelta(hours=5, minutes=30))


async def no_sleep(_):
    pass


def test_random_failures_and_lost_replies_never_double_book(monkeypatch):
    random.seed(7)
    key = "flaky-key"
    fake_tms.tenants[key] = {"shipments": {}, "ndrs": []}
    service.clients[digest(key)] = TMSClient(
        "http://tms", key, transport=httpx.ASGITransport(app=fake_tms.app), sleep=no_sleep, limiter=RateLimiter(limit=10**6))
    today = datetime.now(IST).date()
    ahead = next(n for n in (1, 2, 3) if (today + timedelta(days=n)).weekday() != 6)   # never a Sunday

    async def run():
        monkeypatch.setattr(fake_tms, "FLAKY", False)
        awbs = []
        for _ in range(10):
            awbs.append((await fake_tms.new_ndr(_Request(key, {"reason_code": "CUSTOMER_NOT_REACHABLE"})))["awb"])
        monkeypatch.setattr(fake_tms, "FLAKY", True)
        for awb in awbs:
            conv, _ = await service.start(awb, key)
            await service.receive(conv, f"{ahead} din baad shaam ko")
            await service.receive(conv, "haan")
        for _ in range(20):                       # the worker resends anything still pending
            await service.tick()
        return awbs

    awbs = asyncio.run(run())
    booked = [sum(e["event"] == "REATTEMPT_SCHEDULED" for e in fake_tms.tenants[key]["shipments"][a]["timeline"]) for a in awbs]
    assert booked == [1] * 10                     # every shipment booked exactly once
    assert fake_tms.stats["replies_lost"] > 0     # and the nasty case really happened


class _Request:
    """Just enough of a request for the fake's helper functions."""
    def __init__(self, key, body):
        self.headers, self._body = {"authorization": f"Bearer {key}"}, body

    async def json(self):
        return self._body
