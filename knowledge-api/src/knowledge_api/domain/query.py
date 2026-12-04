"""Query analysis: language, exact tokens (amounts, article numbers, quoted phrases) and lexicon expansion.

The result (``AnalyzedQuery``) says which keyword query to run in which language and which exact patterns to look
up; the retrieval adapters only execute it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .lexicon import Group, Lexicon
from .models import LANGS
from .text import content_words, detect_language

_LAWS = r"(?:KVG|KVV|KLV|UVG|VVG|ATSG|LAMal|OAMal|OPAS|LAA|LCA|LPGA|LAINF|OAMal)"
ARTICLE = re.compile(r"\b(?:Art(?:ikel|icle|icolo)?\.?)\s*(\d{1,4}[a-z]{0,6})\b"
                     r"(?:\s*(?:Abs\.|al\.|cpv\.|para\.)\s*\d+)?"
                     rf"(?:\s*{_LAWS})?", re.IGNORECASE)
AMOUNT = re.compile(r"(?:\b(?:CHF|SFr\.?|Fr\.)\s*(\d{1,3}(?:['’ ]?\d{3})*|\d+)(?:\.[-–]|\.\d{2})?"
                    r"|\b(\d{1,3}(?:['’ ]?\d{3})*|\d+)(?:\.[-–]|\.\d{2})?"
                    r"\s*(?:CHF|Franken|Stutz|francs?|franchi|franco)\b)",
                    re.IGNORECASE)
NUMBER = re.compile(r"(?<![\d.,'’])(\d{1,2}['’ ]?\d{3}|\d{3,})(?![\d'’])")
QUOTED = re.compile(r"[\"«“„]([^\"»”“]{3,80})[\"»”“]")
PERCENT = re.compile(r"\b(\d{1,3})\s*(?:%|Prozent|pour\s*cent|per\s*cento|percent)", re.IGNORECASE)


@dataclass
class ExactTerm:
    """An exact lookup: ``label`` is what the caller sees, ``pattern`` a Postgres case-insensitive regex."""

    label: str
    pattern: str
    kind: str  # article | amount | number | quoted
    py_pattern: str = ""  # the same, for Python's re (window selection)

    def py_regex(self) -> re.Pattern:
        return re.compile(self.py_pattern or self.pattern, re.IGNORECASE)


@dataclass
class AnalyzedQuery:
    text: str
    lang: str | None  # requested answer language
    query_lang: str  # language the query is written in (best guess, falls back to lang, then de)
    words: list[str] = field(default_factory=list)  # content words of the query
    groups: list[Group] = field(default_factory=list)
    exact: list[ExactTerm] = field(default_factory=list)
    keyword_terms: dict[str, list[str]] = field(default_factory=dict)  # lang -> OR-terms for full-text search
    term_groups: dict[str, list[list[str]]] = field(default_factory=dict)  # lang -> synonym groups of those terms
    chunk_langs: list[str] = field(default_factory=list)
    page_langs: list[str] = field(default_factory=list)

    @property
    def concepts(self) -> list[str]:
        return [g.id for g in self.groups]

    def expanded_queries(self) -> list[str]:
        """The query as given, then the keyword query of each language searched (what the contract calls
        ``expanded_queries``)."""
        out = [self.text]
        for lang in self.chunk_langs + [x for x in self.page_langs if x not in self.chunk_langs]:
            q = " ".join(self.keyword_terms.get(lang, []))
            if q and q not in out:
                out.append(q)
        return out

    def all_terms(self) -> list[str]:
        seen: dict[str, None] = {}
        for terms in self.keyword_terms.values():
            for t in terms:
                seen.setdefault(t, None)
        return list(seen)


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def _number_regex(digits: str) -> str:
    """``2500`` -> a regex for 2500 / 2'500 / 2’500 / 2 500 as a whole number."""
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        body = f"{head}['’ ]?{tail}"
    else:
        body = digits
    return rf"(^|[^0-9'’.]){body}([^0-9'’]|$)"


def detect_exact(text: str) -> list[ExactTerm]:
    """Amounts (``CHF 300``, ``2'500 Franken``), article references (``Art. 64a KVG``), quoted phrases and
    standalone numbers of 3+ digits (not years)."""
    out: list[ExactTerm] = []
    seen: set[str] = set()

    def add(term: ExactTerm) -> None:
        if term.pattern not in seen:
            seen.add(term.pattern)
            out.append(term)

    for m in ARTICLE.finditer(text):
        num = m.group(1)
        add(ExactTerm(m.group(0).strip(), rf"\mart(\.|ikel|icle|icolo)?\s*{re.escape(num)}\M", "article",
                      rf"\bart(\.|ikel|icle|icolo)?\s*{re.escape(num)}\b"))
    amount_spans = []
    for m in AMOUNT.finditer(text):
        digits = _digits(m.group(1) or m.group(2) or "")
        if digits:
            amount_spans.append(m.span())
            add(ExactTerm(f"CHF {digits}", _number_regex(digits), "amount"))
    for m in QUOTED.finditer(text):
        add(ExactTerm(m.group(1), re.escape(m.group(1)), "quoted"))
    for m in NUMBER.finditer(text):
        if any(a <= m.start() < b for a, b in amount_spans):
            continue
        if any(t.kind == "article" and _digits(m.group(1)) in t.label for t in out):
            continue
        digits = _digits(m.group(1))
        if re.fullmatch(r"(19|20)\d\d", digits):  # a year
            continue
        add(ExactTerm(digits, _number_regex(digits), "number"))
    return out


def analyze(text: str, *, lang: str | None, lexicon: Lexicon | None, expansion: bool = True,
            chunk_langs_always: list[str] | None = None, max_terms: int = 24, min_token_len: int = 2,
            exact_detection: bool = True) -> AnalyzedQuery:
    """Analyse a query for retrieval.

    * ``query_lang``: detected from the text when confident, else the requested ``lang``, else German.
    * ``term_groups[L]``: the keyword query for language ``L`` as synonym groups (one per lexicon concept, one per
      other query word); the store weights each group by its rarity (IDF). ``keyword_terms[L]`` is the flat list.
      ``keyword_terms[L]``: OR-terms for language ``L``. In the query's own language: its content words plus the
      lexicon terms of the concepts it mentions; in other languages: only the lexicon terms (plus exact tokens), so
      a French question still finds German chunks by keyword.
    * chunks are searched in the query language, the answer language and ``chunk_langs_always`` (German: most
      chunks are German); whole pages (not chunked) in the query and answer languages.
    """
    detected, confidence = detect_language(text)
    query_lang = detected if detected and confidence >= 0.2 else (lang or detected or "de")
    if query_lang not in LANGS:
        query_lang = "de"
    cw = content_words(text, min_len=min_token_len)
    groups = lexicon.match(text) if (lexicon and expansion) else []
    exact = detect_exact(text) if exact_detection else []

    chunk_langs: list[str] = []
    for x in [query_lang, lang, *(chunk_langs_always or [])]:
        if x and x in LANGS and x not in chunk_langs:
            chunk_langs.append(x)
    page_langs = [x for x in dict.fromkeys([query_lang, lang]) if x]

    exact_words = [w for t in exact for w in content_words(t.label) if any(c.isdigit() for c in w)]
    word_concept = {w: next((g.id for g in groups if lexicon and lexicon.matches_word(g, w)), None) for w in cw}
    terms: dict[str, list[str]] = {}
    term_groups: dict[str, list[list[str]]] = {}
    for x in dict.fromkeys(chunk_langs + page_langs):
        own = cw if x == query_lang else exact_words
        tg: list[list[str]] = []
        for g in groups:  # one group per concept: its words in x, plus the query words that named it
            members = (lexicon.expansion([g], x) if lexicon else []) + \
                [w for w in own if word_concept.get(w) == g.id]
            if members:
                tg.append(_dedupe(members))
        tg += [[w] for w in own if not word_concept.get(w)]  # every other query word is its own group
        budget = max_terms
        kept: list[list[str]] = []
        for group in tg:
            if budget <= 0:
                break
            kept.append(group[:budget])
            budget -= len(kept[-1])
        term_groups[x] = kept
        terms[x] = _dedupe([t for group in kept for t in group])
    return AnalyzedQuery(text=text, lang=lang, query_lang=query_lang, words=cw, groups=groups, exact=exact,
                         keyword_terms=terms, term_groups=term_groups, chunk_langs=chunk_langs, page_langs=page_langs)


def _dedupe(items: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for t in items:
        seen.setdefault(t.lower(), t)
    return list(seen.values())
