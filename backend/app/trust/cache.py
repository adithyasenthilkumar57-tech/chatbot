"""PostgreSQL-backed verification cache and Redis-compatible cache interface."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any, Protocol

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.trust import VerificationCacheEntry


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def build_cache_key(namespace: str, raw_key: str) -> str:
    """Create a deterministic fixed-length cache key safe for SQL PKs and Redis."""
    digest = hashlib.sha256(raw_key.strip().lower().encode("utf-8")).hexdigest()[:32]
    clean_ns = namespace.strip().lower()[:32]
    return f"trust:{clean_ns}:{digest}"


class TrustCacheBackend(Protocol):
    """Redis-compatible async JSON cache interface."""

    async def get_json(self, namespace: str, raw_key: str) -> dict[str, Any] | None: ...

    async def set_json(
        self,
        namespace: str,
        raw_key: str,
        payload: dict[str, Any],
        ttl_seconds: int = 3600,
    ) -> None: ...

    async def delete_key(self, namespace: str, raw_key: str) -> None: ...


class PostgresTrustCache:
    """Relational DB cache backed by `verification_cache` (Postgres or SQLite)."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get_json(self, namespace: str, raw_key: str) -> dict[str, Any] | None:
        key = build_cache_key(namespace, raw_key)
        row = (
            await self._db.execute(
                select(VerificationCacheEntry).where(VerificationCacheEntry.cache_key == key)
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        now = datetime.now(timezone.utc)
        if _ensure_utc(row.expires_at) <= now:
            await self._db.delete(row)
            await self._db.commit()
            return None
        row.hit_count += 1
        await self._db.commit()
        return dict(row.payload_json)

    async def set_json(
        self,
        namespace: str,
        raw_key: str,
        payload: dict[str, Any],
        ttl_seconds: int = 3600,
    ) -> None:
        key = build_cache_key(namespace, raw_key)
        now = datetime.now(timezone.utc)
        expires = now + timedelta(seconds=max(30, ttl_seconds))
        row = (
            await self._db.execute(
                select(VerificationCacheEntry).where(VerificationCacheEntry.cache_key == key)
            )
        ).scalar_one_or_none()
        if row is None:
            row = VerificationCacheEntry(
                cache_key=key,
                namespace=namespace.strip().lower()[:64],
                payload_json=payload,
                expires_at=expires,
                hit_count=0,
            )
            self._db.add(row)
        else:
            row.payload_json = payload
            row.expires_at = expires
        await self._db.commit()

    async def delete_key(self, namespace: str, raw_key: str) -> None:
        key = build_cache_key(namespace, raw_key)
        await self._db.execute(
            delete(VerificationCacheEntry).where(VerificationCacheEntry.cache_key == key)
        )
        await self._db.commit()

    async def purge_expired(self) -> int:
        now = datetime.now(timezone.utc)
        res = await self._db.execute(
            delete(VerificationCacheEntry).where(VerificationCacheEntry.expires_at <= now)
        )
        await self._db.commit()
        return int(res.rowcount or 0)

    async def check_external_quota(
        self,
        namespace: str,
        scope_id: str,
        *,
        limit: int = 20,
        window_seconds: int = 60,
    ) -> tuple[bool, int]:
        """Postgres-backed fixed-window external request throttle preventing upstream bursts."""
        now = datetime.now(timezone.utc)
        bucket_epoch = int(now.timestamp() // max(10, window_seconds))
        raw_key = f"rl:{scope_id}:{bucket_epoch}"
        key = build_cache_key(namespace, raw_key)
        row = (
            await self._db.execute(
                select(VerificationCacheEntry).where(VerificationCacheEntry.cache_key == key)
            )
        ).scalar_one_or_none()
        if row is None or _ensure_utc(row.expires_at) <= now:
            count = 1
            expires = now + timedelta(seconds=max(10, window_seconds) + 5)
            if row is None:
                self._db.add(
                    VerificationCacheEntry(
                        cache_key=key,
                        namespace=namespace[:64],
                        payload_json={"count": count},
                        expires_at=expires,
                        hit_count=0,
                    )
                )
            else:
                row.payload_json = {"count": count}
                row.expires_at = expires
            await self._db.commit()
            return True, max(0, limit - count)

        current = int((row.payload_json or {}).get("count", 0)) + 1
        row.payload_json = {"count": current}
        await self._db.commit()
        allowed = current <= limit
        return allowed, max(0, limit - current)


class RedisTrustCache:
    """Optional Redis/Upstash cache implementing identical JSON/TTL semantics."""

    def __init__(self, redis_url: str, fallback: PostgresTrustCache) -> None:
        self._redis_url = redis_url
        self._fallback = fallback

    def _client(self):
        import redis.asyncio as aioredis

        return aioredis.from_url(
            self._redis_url,
            decode_responses=True,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
        )

    async def get_json(self, namespace: str, raw_key: str) -> dict[str, Any] | None:
        key = build_cache_key(namespace, raw_key)
        client = None
        try:
            client = self._client()
            raw = await client.get(key)
            if raw:
                parsed = json.loads(raw)
                return parsed if isinstance(parsed, dict) else None
        except Exception:
            return await self._fallback.get_json(namespace, raw_key)
        finally:
            if client is not None:
                await client.aclose()
        return None

    async def set_json(
        self,
        namespace: str,
        raw_key: str,
        payload: dict[str, Any],
        ttl_seconds: int = 3600,
    ) -> None:
        key = build_cache_key(namespace, raw_key)
        client = None
        try:
            client = self._client()
            await client.set(key, json.dumps(payload), ex=max(30, ttl_seconds))
            return
        except Exception:
            await self._fallback.set_json(namespace, raw_key, payload, ttl_seconds)
        finally:
            if client is not None:
                await client.aclose()

    async def delete_key(self, namespace: str, raw_key: str) -> None:
        key = build_cache_key(namespace, raw_key)
        client = None
        try:
            client = self._client()
            await client.delete(key)
        except Exception:
            pass
        finally:
            if client is not None:
                await client.aclose()
        await self._fallback.delete_key(namespace, raw_key)


def get_trust_cache(db: AsyncSession) -> TrustCacheBackend:
    """Return Redis-backed cache when REDIS_URL is configured, else PostgresTrustCache."""
    pg_cache = PostgresTrustCache(db)
    settings = get_settings()
    if settings.redis_url:
        return RedisTrustCache(settings.redis_url, pg_cache)
    return pg_cache
