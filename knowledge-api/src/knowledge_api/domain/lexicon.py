"""The multilingual insurance lexicon (``config/lexicon.yaml``): concept groups with their words per language.

Used for query expansion: a concept found in the query (in any language) adds its terms in every language the
keyword search runs in, so keyword retrieval works across languages like the vector search does.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .models import LANGS
from .text import fold, words

_MIN_AFFIX = 5  # a one-word term this long also matches as prefix / German compound tail


@dataclass(frozen=True)
class Group:
    id: str
    terms: dict[str, tuple[str, ...]]  # lang -> terms, canonical first

    def all_terms(self) -> list[tuple[str, str]]:
        return [(lang, t) for lang, ts in self.terms.items() for t in ts]


@dataclass
class Lexicon:
    groups: list[Group] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> Lexicon:
        groups = []
        seen: set[str] = set()
        for g in data.get("groups", []):
            gid = str(g["id"])
            if gid in seen:
                raise ValueError(f"lexicon: duplicate group id {gid!r}")
            seen.add(gid)
            terms = {lang: tuple(str(t) for t in g.get(lang, []) or []) for lang in LANGS}
            if not any(terms.values()):
                raise ValueError(f"lexicon: group {gid!r} has no terms")
            groups.append(Group(gid, terms))
        return cls(groups)

    @classmethod
    def from_file(cls, path: Path) -> Lexicon:
        return cls.from_dict(yaml.safe_load(path.read_text(encoding="utf-8")) or {})

    def match(self, query: str) -> list[Group]:
        """The concept groups the query mentions, in lexicon order."""
        folded = fold(query)
        tokens = [fold(w) for w in words(query)]
        # "l'assurance" -> also "assurance"
        tokens += [re.split("'", t)[-1] for t in tokens if "'" in t]
        hits = []
        for g in self.groups:
            if any(_term_matches(fold(term), folded, tokens) for _, term in g.all_terms()):
                hits.append(g)
        return hits

    def matches_word(self, group: Group, word: str) -> bool:
        """Whether one query word names this concept (``Franchisen`` -> deductible)."""
        w = fold(word)
        return any(_term_matches(fold(t), w, [w]) for _, t in group.all_terms() if len(words(t)) == 1)

    def expansion(self, groups: list[Group], lang: str) -> list[str]:
        """Every term of the given groups in ``lang`` (canonical first), de-duplicated."""
        out: dict[str, None] = {}
        for g in groups:
            for t in g.terms.get(lang, ()):
                out.setdefault(t, None)
        return list(out)


def _term_matches(term: str, folded_query: str, tokens: list[str]) -> bool:
    parts = [fold(w) for w in words(term)]
    if not parts:
        return False
    if len(parts) > 1 or "-" in term:
        phrase = r"\b" + r"[\s-]+".join(re.escape(p) for p in parts) + r"\b"
        return re.search(phrase, folded_query) is not None
    t = parts[0]
    for tok in tokens:
        if tok == t:
            return True
        if len(t) >= _MIN_AFFIX and (tok.startswith(t) or tok.endswith(t)):
            return True
    return False
