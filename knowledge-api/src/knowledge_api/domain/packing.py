"""Choosing and fitting the final passages: de-duplication, diversity (MMR-lite) and the character budget."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from .models import Candidate
from .text import jaccard, shingles, trim


def diversify(cands: Sequence[Candidate], *, top_k: int, max_per_page: int, max_per_group: int,
              same_page_penalty: float, near_duplicate: float, exclude: set[str] | None = None) -> list[Candidate]:
    """Greedy selection, best ``final`` score first:

    * skip ids in ``exclude`` (already given to the model) and passages almost identical to one already chosen
      (word 3-shingle Jaccard >= ``near_duplicate``: the same paragraph on two pages or in two languages),
    * at most ``max_per_page`` passages of one page and ``max_per_group`` of one translation group,
    * each passage already chosen from a page multiplies the next one's score by ``same_page_penalty`` (MMR-lite),
      so a second page gets a chance before a third passage of the first.
    """
    exclude = exclude or set()
    pool = [c for c in cands if c.id not in exclude and c.key not in exclude]
    chosen: list[Candidate] = []
    per_page: Counter[str] = Counter()
    per_group: Counter[str] = Counter()
    sigs: list[set] = []
    while pool and len(chosen) < top_k:
        best_i, best_s = -1, float("-inf")
        for i, c in enumerate(pool):
            s = c.final * (same_page_penalty ** per_page[c.content_id])
            if s > best_s:
                best_i, best_s = i, s
        c = pool.pop(best_i)
        if per_page[c.content_id] >= max_per_page:
            continue
        group = c.translation_group or c.content_id
        if per_group[group] >= max_per_group:
            continue
        sig = shingles(c.text)
        if any(jaccard(sig, s) >= near_duplicate for s in sigs):
            continue
        chosen.append(c)
        sigs.append(sig)
        per_page[c.content_id] += 1
        per_group[group] += 1
    return chosen


def allocate(lengths: Sequence[int], budget: int) -> list[int]:
    """Water-filling: split ``budget`` characters over passages of the given lengths. Short passages keep their full
    length; what they leave over goes to the longer ones."""
    n = len(lengths)
    alloc = [0] * n
    remaining = budget
    open_ = sorted(range(n), key=lambda i: lengths[i])
    while open_:
        share = remaining // len(open_)
        i = open_[0]
        if lengths[i] <= share:
            alloc[i] = lengths[i]
            remaining -= lengths[i]
            open_.pop(0)
        else:
            for j in open_:
                alloc[j] = share
            remaining -= share * len(open_)
            break
    return alloc


def pack(cands: Sequence[Candidate], *, max_chars: int, min_passage_chars: int) -> list[Candidate]:
    """Fit the passages into ``max_chars`` (sum of ``text`` lengths). Passages are trimmed at a sentence or paragraph
    boundary; when the fair share would be shorter than ``min_passage_chars`` the lowest-ranked passages are dropped
    instead, so every passage returned is still worth reading. Order is kept."""
    items = [c for c in cands if c.text.strip()]
    while items:
        alloc = allocate([len(c.text) for c in items], max_chars)
        if len(items) == 1 or all(a >= min(min_passage_chars, len(c.text)) for c, a in zip(items, alloc, strict=True)):
            break
        items = items[:-1]
    if not items:
        return []
    alloc = allocate([len(c.text) for c in items], max_chars)
    for c, a in zip(items, alloc, strict=True):
        if len(c.text) > a:
            c.text = trim(c.text, a)
    return items
