"""Sliding-window rate limiter with optional Redis backing and thread-safe in-memory fallback."""

import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class RateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()
        self._redis_client = None
        self._redis_checked = False

    def _get_redis(self):
        if self._redis_checked:
            return self._redis_client
        self._redis_checked = True
        settings = get_settings()
        if settings.redis_url:
            try:
                import redis
                client = redis.from_url(settings.redis_url, decode_responses=True)
                client.ping()
                self._redis_client = client
            except Exception:
                self._redis_client = None
        return self._redis_client

    def check(self, key: str, limit_per_minute: int | None = None) -> tuple[bool, int]:
        settings = get_settings()
        limit = limit_per_minute or settings.echo_rate_limit_per_minute
        now = time.time()
        window_start = now - 60.0

        r = self._get_redis()
        if r is not None:
            try:
                pipe = r.pipeline()
                redis_key = f"echo:rl:{key}"
                pipe.zremrangebyscore(redis_key, 0, window_start)
                pipe.zadd(redis_key, {str(now): now})
                pipe.zcard(redis_key)
                pipe.expire(redis_key, 65)
                _, _, count, _ = pipe.execute()
                remaining = max(0, limit - int(count))
                return int(count) <= limit, remaining
            except Exception:
                pass

        with self._lock:
            q = self._buckets[key]
            while q and q[0] < window_start:
                q.popleft()
            if len(q) >= limit:
                return False, 0
            q.append(now)
            return True, max(0, limit - len(q))


rate_limiter = RateLimiter()


async def enforce_rate_limit(request: Request, scope: str = "api", limit: int | None = None) -> None:
    client_host = request.client.host if request.client else "unknown"
    auth = request.headers.get("authorization", "")[:24]
    key = f"{scope}:{client_host}:{hash(auth)}"
    allowed, _ = rate_limiter.check(key, limit_per_minute=limit)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait briefly before retrying.",
        )
