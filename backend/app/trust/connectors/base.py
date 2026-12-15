"""Connector base protocol, canonical ConnectorResult structure, and cache orchestration."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.trust.cache import TrustCacheBackend
from app.trust.taxonomy import SourceCategory, VerificationStatus


@dataclass
class ConnectorResult:
    """Normalized verifiable output from any technical, web, or registry connector."""

    connector_id: str
    source_name: str
    source_category: SourceCategory
    is_official: bool
    status: VerificationStatus
    url: str | None = None
    published_at: str | None = None
    retrieved_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    freshness_note: str = "Live query result"
    verification_method: str = "automated"
    reliability_limitations: str = ""
    facts: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    cache_hit: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "connector_id": self.connector_id,
            "source_name": self.source_name,
            "source_category": self.source_category.value,
            "is_official": self.is_official,
            "status": self.status.value,
            "url": self.url,
            "published_at": self.published_at,
            "retrieved_at": self.retrieved_at,
            "freshness_note": self.freshness_note,
            "verification_method": self.verification_method,
            "reliability_limitations": self.reliability_limitations,
            "facts": self.facts,
            "warnings": self.warnings,
            "cache_hit": self.cache_hit,
        }


class BaseConnector(ABC):
    """Pluggable connector contract supporting TTL caching and clean failure degradation."""

    connector_id: str
    default_ttl_seconds: int = 3600

    async def execute_cached(
        self,
        cache: TrustCacheBackend | None,
        cache_key: str,
        **kwargs: Any,
    ) -> ConnectorResult:
        if cache is not None:
            cached = await cache.get_json(self.connector_id, cache_key)
            if cached:
                return ConnectorResult(
                    connector_id=str(cached.get("connector_id", self.connector_id)),
                    source_name=str(cached.get("source_name", self.connector_id)),
                    source_category=SourceCategory(cached["source_category"]),
                    is_official=bool(cached.get("is_official", False)),
                    status=VerificationStatus(cached["status"]),
                    url=cached.get("url"),
                    published_at=cached.get("published_at"),
                    retrieved_at=str(cached.get("retrieved_at", "")),
                    freshness_note=str(cached.get("freshness_note", "Cached connector result")),
                    verification_method=str(cached.get("verification_method", "cached")),
                    reliability_limitations=str(cached.get("reliability_limitations", "")),
                    facts=dict(cached.get("facts") or {}),
                    warnings=list(cached.get("warnings") or []),
                    cache_hit=True,
                )

        result = await self.run(**kwargs)
        if cache is not None:
            await cache.set_json(
                self.connector_id,
                cache_key,
                result.to_dict(),
                ttl_seconds=self.default_ttl_seconds,
            )
        return result

    @abstractmethod
    async def run(self, **kwargs: Any) -> ConnectorResult:
        ...
