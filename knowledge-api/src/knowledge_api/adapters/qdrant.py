"""Qdrant adapter: semantic search over the chunk vectors of the ``bag_corpus`` collection.

Points carry their passage in the payload (``text``, ``title``, ``url``, ``heading_path``, ``owner_key``, ``lang``,
``content_type`` …), so a semantic hit is usable without a Postgres round trip; the pipeline still joins page
metadata (translations, breadcrumb) by ``owner_key``.
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from datetime import datetime
from urllib.parse import urlsplit

from ..domain.models import Candidate, site_of


def _dt(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


class QdrantSemantic:
    """``SemanticIndex`` over one Qdrant collection (cosine)."""

    def __init__(self, url: str, *, api_key: str | None, collection: str, timeout_s: float = 5.0) -> None:
        from qdrant_client import QdrantClient

        with warnings.catch_warnings():
            if urlsplit(url).hostname in ("127.0.0.1", "localhost", "::1"):  # loopback or an SSH tunnel
                warnings.filterwarnings("ignore", message="Api key is used with an insecure connection")
            self.client = QdrantClient(url=url, api_key=api_key, timeout=int(max(timeout_s, 1)),
                                       check_compatibility=False)
        self.collection = collection

    def healthy(self) -> bool:
        try:
            self.client.get_collection(self.collection)
            return True
        except Exception:  # noqa: BLE001 - health check
            return False

    def search(self, vector: list[float], *, limit: int, sites: list[str] | None = None,
               content_types: list[str] | None = None, exclude_ids: Sequence[str] = (),
               langs: Sequence[str] | None = None) -> list[Candidate]:
        from qdrant_client import models

        must: list = []
        must_not: list = []
        should: list = []
        is_css = [models.FieldCondition(key="owner_kind", match=models.MatchValue(value="css_page")),
                  models.FieldCondition(key="site", match=models.MatchValue(value="css.ch"))]
        if sites and set(sites) == {"css.ch"}:
            should = is_css
        elif sites and set(sites) == {"bag.admin.ch"}:
            must_not += is_css
        if content_types:
            must.append(models.FieldCondition(key="content_type", match=models.MatchAny(any=list(content_types))))
        if langs:
            must.append(models.FieldCondition(key="lang", match=models.MatchAny(any=list(langs))))
        ids = [i for i in exclude_ids if _is_uuid(i)]
        if ids:
            must_not.append(models.HasIdCondition(has_id=ids))
        flt = models.Filter(must=must or None, must_not=must_not or None, should=should or None) \
            if (must or must_not or should) else None
        hits = self.client.query_points(self.collection, query=vector, limit=limit, query_filter=flt,
                                        with_payload=True).points
        out = []
        for h in hits:
            p = h.payload or {}
            owner = p.get("owner_key", "")
            kind = p.get("owner_kind")
            hp = p.get("heading_path") or []
            out.append(Candidate(
                key=str(h.id), content_id=owner, source="chunk", lang=p.get("lang", "de"), title=p.get("title", ""),
                url=p.get("url", ""), kind=kind, site=p.get("site") or site_of(kind, owner),
                heading_path=list(hp) if isinstance(hp, list) else [str(hp)], ordinal=p.get("ordinal"),
                text=p.get("text", ""), content_type=p.get("content_type"), translation_group=p.get("group_id"),
                description=p.get("description"), published_at=_dt(p.get("published_at")),
                updated_at=_dt(p.get("source_updated_at")), semantic_score=float(h.score)))
        return out


def _is_uuid(value: str) -> bool:
    import uuid

    try:
        uuid.UUID(value)
        return True
    except ValueError:
        return False
