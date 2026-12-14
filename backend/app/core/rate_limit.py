"""Sliding-window rate limiter with optional Redis backing and thread-safe in-memory fallback."""

import hashlib
import time
from collections import defaultdict, deque
from threading import Lock
from uuid import uuid4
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
                client = redis.from_url(
                    settings.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=1.5,
                    socket_timeout=1.5,
                )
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
                member = f"{now}:{uuid4().hex[:6]}"
                pipe.zremrangebyscore(redis_key, 0, window_start)
                pipe.zadd(redis_key, {member: now})
                pipe.zcard(redis_key)
                pipe.expire(redis_key, 65)
                _, _, count, _ = pipe.execute()
                remaining = max(0, limit - int(count))
                return int(count) <= limit, remaining
            except Exception:
                pass

        with self._lock:
            if len(self._buckets) > 2048:
                stale = [k for k, v in self._buckets.items() if not v or v[-1] < window_start]
                for k in stale:
                    del self._buckets[k]
            q = self._buckets[key]
            while q and q[0] < window_start:
                q.popleft()
            if len(q) >= limit:
                return False, 0
            q.append(now)
            return True, max(0, limit - len(q))


rate_limiter = RateLimiter()


async def enforce_rate_limit(
    request: Request,
    scope: str = "api",
    limit: int | None = None,
    *,
    user_id: str | None = None,
) -> None:
    if user_id:
        key = f"{scope}:user:{user_id}"
    else:
        client_host = request.client.host if request.client else "unknown"
        auth = request.headers.get("authorization", "") or request.cookies.get("echo_token", "")
        auth_digest = hashlib.sha256(auth.encode("utf-8")).hexdigest()[:16] if auth else "anon"
        key = f"{scope}:{client_host}:{auth_digest}"
    allowed, _ = rate_limiter.check(key, limit_per_minute=limit)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait briefly before retrying.",
        )
