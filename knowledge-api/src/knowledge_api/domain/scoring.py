"""Scoring: weighted reciprocal-rank fusion, the insurance domain prior, language preference and recency.

RRF needs no calibration between engines: an item at rank ``r`` of a list with weight ``w`` adds ``w / (k + r)``.
The domain prior then multiplies that score by the factors of the rules that match the passage's page.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime

from .models import Candidate
from .text import fold

LIST_ATTR = {"semantic": "semantic_rank", "keyword": "keyword_rank", "page_keyword": "page_keyword_rank",
             "exact": "exact_rank"}


def rrf_fuse(lists: dict[str, Sequence[Candidate]], weights: dict[str, float], *, k: int = 60,
             limit: int | None = None) -> list[Candidate]:
    """Merge ranked candidate lists by ``key``. Each list name must be one of ``semantic``, ``keyword``,
    ``page_keyword``, ``exact``; its rank (1-based) is stored on the candidate. The first list that brings a key
    provides the candidate object; later lists only fill in fields that are still empty (text, title, …)."""
    fused: dict[str, Candidate] = {}
    for name, items in lists.items():
        w = weights.get(name, 1.0)
        attr = LIST_ATTR[name]
        for rank, cand in enumerate(items, 1):
            cur = fused.get(cand.key)
            if cur is None:
                cur = cand
                fused[cand.key] = cur
            else:
                _fill(cur, cand)
            if getattr(cur, attr) is None:
                setattr(cur, attr, rank)
                cur.fused += w / (k + rank)
            if name == "semantic" and cand.semantic_score is not None:
                cur.semantic_score = cand.semantic_score
    out = sorted(fused.values(), key=lambda c: (-c.fused, c.key))
    return out[:limit] if limit else out


def _fill(dst: Candidate, src: Candidate) -> None:
    for attr in ("text", "title", "url", "kind", "content_type", "translation_group", "description"):
        if not getattr(dst, attr) and getattr(src, attr):
            setattr(dst, attr, getattr(src, attr))
    if not dst.heading_path and src.heading_path:
        dst.heading_path = src.heading_path
    if dst.ordinal is None and src.ordinal is not None:
        dst.ordinal = src.ordinal


def ideal_fused(weights: dict[str, float], k: int, lists: Iterable[str]) -> float:
    """The fused score of a passage ranked first by every list that ran (normalises scores to 0..1)."""
    return sum(weights.get(n, 1.0) / (k + 1) for n in lists) or 1.0


def page_haystack(c: Candidate) -> str:
    """What the domain rules' keywords are matched against: url, title and breadcrumb, folded."""
    return fold(" ".join([c.url or "", c.title or "", " ".join(c.breadcrumb or [])]))


def domain_boost(c: Candidate, rules: Sequence, query_folded: str, *, lo: float = 0.2, hi: float = 2.0) -> float:
    """Product of the factors of every matching rule, clamped to ``[lo, hi]``. A rule matches when all its given
    conditions hold (sites, kinds, content_types, keywords any-of, not_keywords none-of) and the query does not
    contain one of its ``unless_query`` words."""
    hay = page_haystack(c)
    factor = 1.0
    for r in rules:
        if r.sites and c.site not in r.sites:
            continue
        if r.kinds and (c.kind or "") not in r.kinds:
            continue
        if r.content_types and (c.content_type or "") not in r.content_types:
            continue
        if r.keywords and not any(fold(k) in hay for k in r.keywords):
            continue
        if r.not_keywords and any(fold(k) in hay for k in r.not_keywords):
            continue
        if r.unless_query and any(fold(k) in query_folded for k in r.unless_query):
            continue
        factor *= r.factor
    return max(lo, min(hi, factor))


def is_insurance_relevant(c: Candidate, keywords: Sequence[str]) -> bool:
    """Insurance-relevant content (eval "domain precision"): css.ch insurance/service sections, or a page whose url,
    title or breadcrumb carries a health-insurance keyword."""
    if c.site == "css.ch" and c.content_type in ("insurance", "service"):
        return True
    hay = page_haystack(c)
    return any(fold(k) in hay for k in keywords)


def recency(c: Candidate, *, half_life_days: int, now: datetime | None = None) -> float:
    """1.0 for content updated today, 0.5 after one half-life, 0 when the date is unknown."""
    ts = c.updated_at or c.published_at
    if ts is None:
        return 0.0
    now = now or datetime.now(UTC)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    age = max((now - ts).days, 0)
    return math.pow(0.5, age / max(half_life_days, 1))


def apply_prior(cands: Sequence[Candidate], *, rules: Sequence, query: str, lang: str | None, insurance_focus: bool,
                lang_match_boost: float, recency_weight: float, half_life_days: int, lo: float, hi: float,
                ideal: float) -> None:
    """Set ``domain_boost``, ``lang_match``, ``recency`` and ``final`` (0..1-ish) on every candidate."""
    q = fold(query)
    for c in cands:
        c.domain_boost = domain_boost(c, rules, q, lo=lo, hi=hi) if insurance_focus else 1.0
        c.lang_match = bool(lang) and c.lang == lang
        c.recency = recency(c, half_life_days=half_life_days)
        base = c.fused / ideal
        c.final = (base * c.domain_boost * (lang_match_boost if c.lang_match else 1.0)
                   * (1.0 + recency_weight * c.recency))


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))
