import time
from collections import defaultdict, deque


class RateLimiter:
    """Rolling-window limiter: at most `limit` allowed requests per key in any `window_seconds`.

    A request allowed at time t counts against the key until exactly t + window_seconds.
    Refused requests are not recorded.
    """

    def __init__(self, limit, window_seconds, clock=time.monotonic):
        self.limit = limit
        self.window = window_seconds
        self.clock = clock
        self._allowed = defaultdict(deque)

    def allow(self, key):
        now = self.clock()
        q = self._allowed[key]
        while q and q[0] + self.window <= now:
            q.popleft()
        if len(q) < self.limit:
            q.append(now)
            return True
        return False
