"""Client for the Dellivery TMS. Every call to the TMS goes through here."""
import asyncio
import hashlib
import random
import time
from collections import deque

import httpx


class TMSError(Exception):
    """The TMS said no (4xx). Retrying will not help."""
    def __init__(self, status: int, body: str):
        super().__init__(f"TMS {status}: {body[:200]}")
        self.status = status


class TMSUnavailable(Exception):
    """Still failing after all retries. A write may or may not have happened."""


class RateLimiter:
    """Sliding window: at most `limit` calls in any `window` seconds."""
    def __init__(self, limit=30, window=60.0, clock=time.monotonic, sleep=asyncio.sleep):
        self.limit, self.window = limit, window
        self.clock, self.sleep = clock, sleep
        self.calls: deque[float] = deque()

    async def acquire(self, background=False):
        # Background polling may use only 2/3 of the budget, so a customer
        # who is waiting always finds some room.
        cap = self.limit * 2 // 3 if background else self.limit
        while True:
            now = self.clock()
            while self.calls and now - self.calls[0] >= self.window:
                self.calls.popleft()
            if len(self.calls) < cap:
                self.calls.append(now)
                return
            oldest_blocking = self.calls[len(self.calls) - cap]
            await self.sleep(self.window - (now - oldest_blocking))


def idempotency_key(ndr_id: str, action: str) -> str:
    """Same NDR + same action = same key, even after a restart.
    The payload is left out on purpose: one NDR gets one booking."""
    return hashlib.sha256(f"{ndr_id}:{action}".encode()).hexdigest()


class TMSClient:
    def __init__(self, base_url, api_key, limiter=None, transport=None,
                 max_tries=5, sleep=asyncio.sleep):
        self.http = httpx.AsyncClient(
            base_url=base_url, transport=transport, timeout=10.0,
            headers={"Authorization": f"Bearer {api_key}"})
        self.limiter = limiter or RateLimiter()
        self.max_tries, self.sleep = max_tries, sleep

    async def _request(self, method, path, background=False, **kwargs):
        last = "no attempt"
        for attempt in range(self.max_tries):
            await self.limiter.acquire(background)
            wait = min(0.5 * 2 ** attempt, 8) + random.random() * 0.3
            try:
                r = await self.http.request(method, path, **kwargs)
            except httpx.TransportError as e:       # timeout, dropped connection
                last = type(e).__name__
            else:
                if r.status_code == 429:
                    wait = float(r.headers.get("Retry-After", wait))
                    last = "429"
                elif r.status_code >= 500:
                    last = str(r.status_code)
                elif r.status_code >= 400:
                    raise TMSError(r.status_code, r.text)
                else:
                    return r.json()
            if attempt < self.max_tries - 1:
                await self.sleep(wait)
        raise TMSUnavailable(f"{method} {path} failed {self.max_tries} times ({last})")

    # ---- reads ----
    async def shipment(self, awb):
        return await self._request("GET", f"/v1/shipments/{awb}")

    async def ndr_for(self, awb):
        return await self._request("GET", "/v1/ndr", params={"awb": awb})

    async def open_ndrs(self):
        page = 1
        while page:
            body = await self._request("GET", "/v1/ndr", background=True,
                                       params={"status": "open", "page": page, "per_page": 50})
            # TODO: name the list field once probe.py shows the real response
            for item in next((v for v in body.values() if isinstance(v, list)), []):
                yield item
            page = body.get("next_page")

    async def pincode(self, pincode):
        return await self._request("GET", f"/v1/pincodes/{pincode}")

    # ---- writes: every one carries an Idempotency-Key ----
    async def _write(self, awb, action, ndr_id, body):
        return await self._request(
            "POST", f"/v1/shipments/{awb}/{action}", json=body,
            headers={"Idempotency-Key": idempotency_key(ndr_id, action)})

    async def reattempt(self, awb, ndr_id, date, slot, note=""):
        return await self._write(awb, "reattempt", ndr_id,
                                 {"date": date, "slot": slot, "note": note})

    async def update_address(self, awb, ndr_id, line1, landmark, city, pincode):
        return await self._write(awb, "address", ndr_id, {
            "line1": line1, "landmark": landmark, "city": city, "pincode": pincode})

    async def switch_to_prepaid(self, awb, ndr_id):
        return await self._write(awb, "payment-mode", ndr_id, {"mode": "prepaid"})

    async def rto(self, awb, ndr_id, reason):
        return await self._write(awb, "rto", ndr_id, {"reason": reason})

    async def opt_out(self, awb, ndr_id):
        return await self._write(awb, "opt-out", ndr_id, {})

    async def close(self):
        await self.http.aclose()
