"""Supplementary official sources beyond the BAG / css.ch corpus: cantonal premium reductions and how cost sharing
works in neighbouring countries (challenge brief: "explain differences of health insurance systems of different
countries or cantons").

The pages live as Markdown in ``corpus/supplements/`` (front matter: id, title, url, publisher, lang, kind, region,
fetched), the text as published by the authority. They are few (tens of pages), so they are searched in process:
BM25 over heading-sized chunks, using the same stems and stopwords as the rest of the service, plus a region match:
a question that names a canton or a country gets that region's passages first. Pure: no I/O but ``load``.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .text import content_words, fold, split_sections, stem_key, trim

# region code -> names that point to it in a question (compared folded: lower case, umlauts written out).
# Cantons have 2 letters, countries ISO alpha-3 (FR is Fribourg, so France is FRA).
CANTONS: dict[str, tuple[str, ...]] = {
    "AG": ("aargau", "argovie", "argovia"), "AI": ("appenzell innerrhoden", "appenzell rhodes-interieures"),
    "AR": ("appenzell ausserrhoden", "appenzell rhodes-exterieures"), "BE": ("bern", "berne", "berna"),
    "BL": ("basel-landschaft", "baselland", "bale-campagne", "basilea campagna"),
    "BS": ("basel-stadt", "basel", "bale", "bâle", "basilea"), "FR": ("freiburg", "fribourg", "friburgo"),
    "GE": ("genf", "geneve", "genève", "ginevra", "geneva"), "GL": ("glarus", "glaris", "glarona"),
    "GR": ("graubuenden", "grisons", "grigioni"), "JU": ("jura", "giura"),
    "LU": ("luzern", "lucerne", "lucerna", "innerschweiz"), "NE": ("neuenburg", "neuchatel", "neuchâtel"),
    "NW": ("nidwalden", "nidwald", "nidvaldo"), "OW": ("obwalden", "obwald", "obvaldo"),
    "SG": ("st. gallen", "sankt gallen", "st-gall", "san gallo", "ostschweiz"),
    "SH": ("schaffhausen", "schaffhouse", "sciaffusa"), "SO": ("solothurn", "soleure", "soletta"),
    "SZ": ("schwyz", "svitto"), "TG": ("thurgau", "thurgovie", "turgovia"), "TI": ("tessin", "ticino"),
    "UR": ("uri",), "VD": ("waadt", "vaud", "lausanne"), "VS": ("wallis", "valais", "vallese", "sitten", "sion"),
    "ZG": ("zug", "zoug", "zugo"), "ZH": ("zuerich", "zurich", "zürich", "zurigo"),
}
COUNTRIES: dict[str, tuple[str, ...]] = {
    "DEU": ("deutschland", "allemagne", "germania", "germany"),
    "FRA": ("frankreich", "france", "francia"),
    "ITA": ("italien", "italie", "italia", "italy"),
    "EU": ("eu", "efta", "grenzgaenger", "grenzgänger", "grenzgaengerin", "frontalier", "frontaliere", "frontaliero",
           "frontalieri", "cross-border", "ausland", "etranger", "étranger", "estero", "abroad"),
}
REGION_NAMES = {**CANTONS, **COUNTRIES}
_CANTON_HEADING = re.compile(r"^#{1,6}\s*([A-Z]{2})\s+-\s+", re.M)


def regions_in(query: str) -> set[str]:
    """Region codes a question names: "Prämienverbilligung im Kanton Zürich" -> {"ZH"}."""
    q = " " + re.sub(r"[^\w\s.-]", " ", fold(query)) + " "
    found = {code for code, names in REGION_NAMES.items()
             if any(f" {fold(n)} " in q or f" {fold(n)}s " in q for n in names)}
    # a canton abbreviation after the word canton ("im Kanton ZH"); never alone ("AI" is also artificial intelligence)
    found |= {m.upper() for m in re.findall(r"\b(?:Kanton|Kt\.?|canton|cantone)\s+([A-Z]{2})\b", query, re.I)
              if m.upper() in CANTONS}
    return found


@dataclass
class SupplementChunk:
    id: str
    doc_id: str
    title: str
    section: str
    url: str
    publisher: str
    lang: str
    kind: str  # federal | cantonal | international
    region: str  # CH, ALL, a canton code, DEU / FRA / ITA / EU
    fetched: str
    text: str
    tf: Counter = field(default_factory=Counter)
    length: int = 0


@dataclass
class SupplementHit:
    chunk: SupplementChunk
    score: float
    region_match: bool


def _front_matter(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---"):
        return {}, raw
    head, _, body = raw[3:].partition("\n---")
    meta = {}
    for line in head.strip().splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip().strip('"')
    return meta, body.lstrip("\n")


def _stems(text: str) -> list[str]:
    return [stem_key(w) for w in content_words(text, min_len=3)]


class SupplementIndex:
    """BM25 over the supplement chunks, plus the region match."""

    def __init__(self, chunks: list[SupplementChunk], *, k1: float = 1.2, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.avg_len = (sum(c.length for c in chunks) / len(chunks)) if chunks else 1.0
        df: Counter = Counter()
        for c in chunks:
            df.update(set(c.tf))
        n = max(len(chunks), 1)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    @classmethod
    def load(cls, folder: Path, *, max_chunk_chars: int = 1600) -> SupplementIndex:
        chunks: list[SupplementChunk] = []
        for path in sorted(Path(folder).glob("*.md")):
            if path.name.lower() == "readme.md":
                continue
            meta, body = _front_matter(path.read_text(encoding="utf-8"))
            if not meta.get("url"):
                continue
            for i, sec in enumerate(split_sections(body)):
                text = sec.text.strip()
                if len(text) < 80:
                    continue
                region = meta.get("region", "CH")
                m = _CANTON_HEADING.search(text)
                if region == "ALL" and m and m.group(1) in CANTONS:  # one canton's entry of a national list
                    region = m.group(1)
                chunk = SupplementChunk(
                    id=f"supp:{meta.get('id', path.stem)}#{i}", doc_id=f"supp:{meta.get('id', path.stem)}",
                    title=meta.get("title", path.stem), section=" > ".join(sec.path), url=meta["url"],
                    publisher=meta.get("publisher", ""), lang=meta.get("lang", "de"), kind=meta.get("kind", ""),
                    region=region, fetched=meta.get("fetched", ""), text=trim(text, max_chunk_chars))
                stems = _stems(f"{chunk.title} {chunk.section} {chunk.text}")
                chunk.tf, chunk.length = Counter(stems), len(stems)
                chunks.append(chunk)
        return cls(chunks)

    def _bm25(self, terms: list[str], c: SupplementChunk) -> float:
        s = 0.0
        for t in set(terms):
            f = c.tf.get(t, 0)
            if f:
                s += self.idf.get(t, 0.0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * c.length
                                                                                 / self.avg_len))
        return s

    def search(self, query: str, *, lang: str | None = None, extra_terms: list[str] | None = None, limit: int = 2,
               min_score: float = 4.0, exclude: set[str] | None = None) -> list[SupplementHit]:
        """Best chunks for the question. A chunk of a region the question names is kept from a lower score on;
        a chunk of another canton or country is dropped (it would answer a question nobody asked)."""
        terms = _stems(query) + [stem_key(t) for t in extra_terms or []]
        named = regions_in(query)
        hits = []
        for c in self.chunks:
            if exclude and c.id in exclude:
                continue
            specific = c.region not in ("CH", "ALL")
            match = c.region in named
            if specific and not match:
                continue
            s = self._bm25(terms, c)
            if s <= 0:
                continue
            if match:
                s = s * 1.5 + 3.0
            if lang and c.lang == lang:
                s *= 1.1
            if s >= min_score or (match and s >= min_score / 2):
                hits.append(SupplementHit(c, round(s, 3), match))
        hits.sort(key=lambda h: (-h.score, h.chunk.id))
        out, seen_docs = [], set()
        for h in hits:  # one passage per page
            if h.chunk.doc_id in seen_docs:
                continue
            seen_docs.add(h.chunk.doc_id)
            out.append(h)
            if len(out) >= limit:
                break
        return out
