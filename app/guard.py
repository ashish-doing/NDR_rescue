"""Small in-memory limits. They reset when the app restarts, which is fine for one instance."""
import os
import time
from collections import defaultdict, deque


class Window:
    """At most `limit` hits per `seconds` for each key."""

    def __init__(self, limit, seconds):
        self.limit, self.seconds, self.hits = limit, seconds, defaultdict(deque)

    def check(self, key) -> bool:
        """Record a hit. False means the key is over the limit."""
        now, q = time.monotonic(), self.hits[key]
        while q and now - q[0] > self.seconds:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True

    def blocked(self, key) -> bool:
        """Is the key over the limit, without recording a hit?"""
        now, q = time.monotonic(), self.hits[key]
        while q and now - q[0] > self.seconds:
            q.popleft()
        return len(q) >= self.limit


def client_ip(request, hops=None) -> str:
    """The address our own proxy saw. A caller can put anything at the START of X-Forwarded-For, so we count
    from the END: TRUSTED_PROXY_HOPS (default 1) is how many proxies of ours sit in front of the app."""
    hops = int(os.environ.get("TRUSTED_PROXY_HOPS", "1")) if hops is None else hops
    parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if parts:
        return parts[-hops] if len(parts) >= hops else parts[0]
    return request.client.host if request.client else "?"
