"""Small text utilities: folding, tokens, stopwords, language guess, Markdown sections, windows, trimming.

Pure functions, no I/O, so the ranking steps that use them are testable offline.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

_WORD = re.compile(r"[^\W_]+(?:[-'’][^\W_]+)*", re.UNICODE)
_FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})

def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


# Enough function words to tell de / fr / it / en apart on one sentence, and to drop them from keyword queries.
STOPWORDS: dict[str, frozenset[str]] = {
    "de": _words("""
        der die das den dem des ein eine einen einem einer eines und oder aber ist sind war bin bist wird
        werden wurde ich du er sie es wir ihr mein meine meinen meiner mir mich dir dich sich was wie wo
        wann warum wer welche welcher welches mit von zu zum zur im in an am auf aus bei für fuer über ueber
        unter nach vor nicht kein keine auch noch nur schon so dann wenn dass ob als habe hat haben hast
        muss müssen kann können soll sollte darf gibt man mal bitte danke hallo grüezi guten tag eigentlich
        genau jetzt da hier dort sehr viel viele mehr wieviel zahle zahlt bezahlen bezahle hoi grüessech
        grüss sali salü servus morgen abend frage fragen also ja nein okay ok gern gerne möchte möchten
        würde würden weiss weiß wissen sagen erklären einfach wirklich überhaupt etwas jemand"""),
    "fr": _words("""
        le la les un une des du de d l et ou mais est sont suis es être avoir ai as a avons je tu il elle
        nous vous ils elles mon ma mes ton ta tes son sa ses notre votre leur qui que quoi quel quelle quels
        quelles comment où quand pourquoi combien avec pour par sur sous dans en au aux ce cet cette ces ne
        pas plus moins si se y est-ce bonjour merci svp s'il plaît très aussi déjà dois doit peux peut faut
        bonsoir salut question savoir voudrais aimerais dire expliquer oui non bien alors vraiment"""),
    "it": _words("""
        il lo la i gli le un uno una di del della dei delle da dal dalla in nel nella con su per tra fra e o
        ma è sono sei siamo ho hai ha abbiamo io tu lui lei noi voi loro mio mia miei mie che chi cosa come
        dove quando perché quanto quanta quanti quale quali non più meno se si anche già ciao buongiorno
        grazie molto devo deve posso può buonasera salve domanda sapere vorrei dire spiegare sì no allora
        davvero"""),
    "en": _words("""
        the a an and or but is are was were be been am i you he she it we they my your our their me us them
        what which who whom how where when why with for from to of in on at by about as into not no do does
        did have has had can could should would will shall may might must this that these those there here
        hello hi thanks please very also much many more hey question know like tell explain yes okay really"""),
}
ALL_STOPWORDS = frozenset().union(*STOPWORDS.values())
_LANG_HINTS = {"fr": re.compile(r"[éèêàçùœ]|qu'|l'|d'"), "it": re.compile(r"[àèìòù]\b|\bè\b|perché|più"),
               "de": re.compile(r"[äöüß]")}


def fold(text: str) -> str:
    """Lower-case, umlauts written out (``prämie`` -> ``praemie``), other accents kept (French needs them)."""
    return unicodedata.normalize("NFC", text).lower().translate(_FOLD).replace("’", "'")


def words(text: str) -> list[str]:
    """Word tokens, original case, hyphen/apostrophe compounds kept together (``quote-part``, ``d'assurance``)."""
    return _WORD.findall(unicodedata.normalize("NFC", text))


def content_words(text: str, *, min_len: int = 2) -> list[str]:
    """Words that are not stopwords in any language, de-duplicated in order."""
    seen: dict[str, None] = {}
    for w in words(text):
        low = w.lower()
        # "l'assurance" -> "assurance"
        if "'" in low or "’" in low:
            low = re.split(r"['’]", low)[-1]
            w = re.split(r"['’]", w)[-1]
        if len(low) < min_len or low in ALL_STOPWORDS:
            continue
        seen.setdefault(w, None)
    return list(seen)


def detect_language(text: str) -> tuple[str | None, float]:
    """Best guess among de/fr/it/en from stopwords and accents. Returns (lang, confidence 0..1); ``None`` when no
    signal (e.g. ``"Art. 64a KVG"``)."""
    tokens = [w.lower() for w in words(text)]
    if not tokens:
        return None, 0.0
    scores: Counter[str] = Counter()
    for lang, stop in STOPWORDS.items():
        scores[lang] = sum(1.0 for t in tokens if t in stop)
    low = text.lower()
    for lang, rx in _LANG_HINTS.items():
        scores[lang] += 0.5 * len(rx.findall(low))
    (best, s1), *rest = scores.most_common()
    s2 = rest[0][1] if rest else 0.0
    if s1 <= 0:
        return None, 0.0
    return best, round((s1 - s2) / (s1 + 1.0), 3)


def stem_key(word: str) -> str:
    """A crude cross-language stem for window scoring: folded, at most 6 letters (``Franchisen`` -> ``franch``)."""
    w = fold(word)
    return w[:6] if len(w) > 6 else w


# ---------------------------------------------------------------- Markdown sections and windows

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


@dataclass
class Section:
    path: list[str]
    text: str


@dataclass
class Window:
    index: int
    path: list[str]
    text: str
    score: float = 0.0
    neighbours: list[int] = field(default_factory=list)


def split_sections(markdown: str) -> list[Section]:
    """Split a Markdown page at its headings. Each section keeps its heading path (``["Kosten", "Franchise"]``) and
    its body including the heading line."""
    sections: list[Section] = []
    path: list[tuple[int, str]] = []
    buf: list[str] = []

    def flush() -> None:
        body = "\n".join(buf).strip()
        if body:
            sections.append(Section([t for _, t in path], body))

    for line in markdown.splitlines():
        m = _HEADING.match(line)
        if m:
            flush()
            buf = []
            level, title = len(m.group(1)), m.group(2).strip()
            path = [(lv, t) for lv, t in path if lv < level] + [(level, title)]
        buf.append(line)
    flush()
    return sections


def heading_paths(markdown: str) -> list[str]:
    """Every heading path of a page, joined with `` > `` (what ``read_document`` lists as ``sections``)."""
    return [" > ".join(s.path) for s in split_sections(markdown) if s.path]


def windows(markdown: str, *, target_chars: int = 1400) -> list[Window]:
    """Cut a page into passages of about ``target_chars``: one per section, long sections split at paragraph
    boundaries, very short consecutive sections of the same parent merged."""
    out: list[Window] = []
    for sec in split_sections(markdown):
        paras = [p for p in re.split(r"\n\s*\n", sec.text) if p.strip()]
        cur: list[str] = []
        size = 0
        for p in paras:
            if cur and size + len(p) > target_chars:
                out.append(Window(len(out), sec.path, "\n\n".join(cur)))
                cur, size = [], 0
            if len(p) > target_chars * 1.5:  # one huge paragraph (a table): cut it
                for start in range(0, len(p), target_chars):
                    out.append(Window(len(out), sec.path, p[start:start + target_chars]))
                continue
            cur.append(p)
            size += len(p) + 2
        if cur:
            out.append(Window(len(out), sec.path, "\n\n".join(cur)))
    merged: list[Window] = []
    for w in out:
        prev = merged[-1] if merged else None
        if (prev and len(prev.text) + len(w.text) < target_chars * 0.6
                and prev.path[:1] == w.path[:1]):
            prev.text = prev.text + "\n\n" + w.text
            continue
        merged.append(Window(len(merged), w.path, w.text))
    return merged


def score_window(window: Window, terms: dict[str, float], title_terms: set[str] | None = None) -> float:
    """Weighted term overlap of a window with the query terms (stem keys -> weight). A term counts with
    ``1 + log(tf)``-like saturation; terms in the section heading count double. Long windows are not favoured."""
    import math

    tokens = [stem_key(t) for t in words(window.text)]
    tf = Counter(tokens)
    heading = {stem_key(t) for t in words(" ".join(window.path))}
    score = 0.0
    for term, weight in terms.items():
        n = tf.get(term, 0)
        if n:
            score += weight * (1.0 + math.log(n))
        if term in heading:
            score += weight
    if title_terms:
        score += 0.1 * len(title_terms & heading)
    return score / (1.0 + math.log(1 + len(tokens) / 200))


def trim(text: str, limit: int) -> str:
    """Cut ``text`` to at most ``limit`` characters at a paragraph, sentence or word boundary, marking the cut with
    `` …``."""
    if len(text) <= limit:
        return text
    if limit <= 1:
        return text[:limit]
    cut = text[: max(limit - 2, 1)]
    for sep in ("\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " "):
        pos = cut.rfind(sep)
        if pos >= limit * 0.6:
            return cut[: pos + (1 if sep.strip() in {".", "!", "?"} else 0)].rstrip() + " …"
    return cut.rstrip() + " …"


def shingles(text: str, n: int = 3) -> set[tuple[str, ...]]:
    toks = [fold(w) for w in words(text)]
    return {tuple(toks[i:i + n]) for i in range(max(len(toks) - n + 1, 1))}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
