import time

_DEFAULT = object()  # sentinel: "no ttl passed to set()", so the cache default applies


class Cache:
    def __init__(self, ttl=None, clock=time.monotonic):
        self._ttl = ttl
        self._clock = clock
        self._d = {}  # key -> (value, expires_at); expires_at is None for "never"

    def set(self, key, value, ttl=_DEFAULT):
        if ttl is _DEFAULT:
            ttl = self._ttl
        expires_at = None if ttl is None else self._clock() + ttl
        self._d[key] = (value, expires_at)

    def _alive(self, entry, now):
        _, expires_at = entry
        return expires_at is None or now <= expires_at

    def get(self, key, default=None):
        entry = self._d.get(key)
        if entry is None:
            return default
        if not self._alive(entry, self._clock()):
            del self._d[key]
            return default
        return entry[0]

    def __len__(self):
        now = self._clock()
        return sum(1 for entry in self._d.values() if self._alive(entry, now))
