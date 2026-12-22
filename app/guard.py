"""Small in-memory limits. They reset when the app restarts, which is fine for one instance."""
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


def client_ip(request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")      # Render puts the real address first
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "?")
