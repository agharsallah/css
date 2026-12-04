"""Hybrid retrieval: keyword (Postgres full text) and semantic (Qdrant) results merged by reciprocal-rank fusion.

Both stores use the same chunk ids, so a passage found by both is one result. RRF needs no score calibration
between the two engines: each list contributes 1 / (k + rank) per item (k = 60, the usual constant).
"""

from __future__ import annotations

from collections.abc import Sequence

RRF_K = 60


def rrf_fuse(keyword: Sequence[dict], semantic: Sequence[dict], *, limit: int = 20, k: int = RRF_K) -> list[dict]:
    """Each hit needs an ``id``. Results carry ``keyword_rank`` / ``semantic_rank`` (1-based, None when absent),
    ``semantic_score`` (cosine) and ``fused`` (the RRF score). The keyword hit's highlighted text wins."""
    fused: dict[str, dict] = {}
    for rank, hit in enumerate(semantic, 1):
        fused[hit["id"]] = {**hit, "semantic_rank": rank, "semantic_score": hit.get("score"),
                            "keyword_rank": None, "fused": 1 / (k + rank)}
    for rank, hit in enumerate(keyword, 1):
        entry = fused.get(hit["id"])
        if entry:
            entry.update({k_: v for k_, v in hit.items() if k_ in ("text", "rank")})
            entry["keyword_rank"] = rank
            entry["fused"] += 1 / (k + rank)
        else:
            fused[hit["id"]] = {**hit, "keyword_rank": rank, "semantic_rank": None, "semantic_score": None,
                                "fused": 1 / (k + rank)}
    return sorted(fused.values(), key=lambda h: h["fused"], reverse=True)[:limit]
