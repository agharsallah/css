"""Per-sentence support: how far each sentence of an answer is backed, for the screen (✓ / ⚠).

Answers must not imply unwarranted certainty (challenge brief, ethics). The checks already make every number come
from a source, the calculator or the user; this module says, sentence by sentence, what backs it:

- "sourced": the sentence carries a [n] marker, or most of its content words are in a cited passage. The best
  matching excerpt of that passage is attached, so the user can click and read it.
- "calculated": its amounts come from the calculator (the arithmetic is code, not the model).
- "general": neither. A general statement, a simplification or a transition: shown with ⚠.

Deterministic and cheap (no model call): lexical overlap, not entailment. It can call a paraphrase "general"
(a false ⚠, the safe side); a "sourced" sentence shares most of its words with the passage shown next to it.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from .evidence import Evidence
from .models import SentenceSupport
from .textutil import citation_markers, numbers, sentences, strip_citations, values_in

_TRAILING_MARK = re.compile(r"([.!?])\s*((?:\[\d+(?:\s*[,;]\s*\d+)*\]\s*)+)")
_WORD = re.compile(r"[a-zà-ÿäöüß]{4,}", re.I)
# function words that carry no claim, in the bot's four languages
_STOP_WORDS = """
aber alle allem allen aller alles also auch auf aus bei beim bereits bevor bis dann daran darauf dass dein
deine dem den denen der des dessen dies diese diesem diesen dieser dieses doch durch eine einem einen einer
eines erst etwa etwas euch euer für gegen haben hat hatte hier ihnen ihre ihrem ihren ihrer ihres immer jede
jedem jeden jeder jedes jetzt kann kein keine können machen mehr mein meine mich mit muss müssen nach nicht
noch nur oder ohne sehr sein seine sich sie sind so soll sollte über um und uns unter viel vom von vor wann
war waren was weil wenn werden wie wieder wird wird wo wurde zum zur zwischen ihr ihnen avec aussi avant cela
celle celui ces cette dans des donc dont elle elles encore entre est être leur leurs mais même moins nous plus
pour quand que quel quelle qui sans selon ses son sont sous sur tous tout toute toutes très une vous votre vos
alla alle allo anche come con cosa dalla dalle degli della delle dello dopo essere fino loro molto nella nelle
nello ogni oppure perché più quale quando quello questa questo sono sulla sulle tutti tutto una uno vostra
vostro about after also before been being does each from have into just more most only other over same some
such than that their them then there these they this those through very what when where which while will with
would your
"""
_STOP = frozenset(_STOP_WORDS.split())


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text.lower())


def content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall(_fold(strip_citations(text))) if w not in _STOP}


def best_excerpt(sentence_words: set[str], passage_text: str, width: int = 2) -> tuple[str, float]:
    """The window of `width` consecutive passage sentences that shares most words with the sentence."""
    parts = sentences(passage_text) or [passage_text]
    best, score = parts[0], 0.0
    for i in range(len(parts)):
        window = " ".join(parts[i:i + width])
        if not sentence_words:
            break
        s = len(sentence_words & content_words(window)) / len(sentence_words)
        if s > score:
            best, score = window, s
    return best[:400], score


def annotate(display_text: str, evidence: Evidence, calculations: list[dict[str, Any]] | None = None,
             cited: list[int] | None = None, min_overlap: float = 0.5) -> list[SentenceSupport]:
    """One entry per displayed sentence, in order."""
    calc_values = values_in(calculations or [])
    pool = sorted(set(cited or []) | set(citation_markers(display_text)))
    out = []
    # "… CHF 300. [1] Next …": the marker belongs to the sentence before it
    display_text = _TRAILING_MARK.sub(lambda m: f" {m.group(2).strip()}{m.group(1)} ", display_text)
    for raw in sentences(display_text):
        text = strip_citations(raw).strip()
        if not text:
            continue
        marks = [n for n in citation_markers(raw) if evidence.get(n)]
        words = content_words(text)
        amounts = {n.value for n in numbers(text) if n.kind == "amount"}
        # the best source among the marked ones, else among all cited sources of the answer
        best_n, best_passage, best_score = None, None, 0.0
        for n in marks or pool:
            p = evidence.get(n)
            if p is None:
                continue
            excerpt, score = best_excerpt(words, p.text)
            if best_n is None or score > best_score:
                best_n, best_passage, best_score = n, excerpt, score
        if marks or (best_n is not None and len(words) >= 3 and best_score >= min_overlap):
            out.append(SentenceSupport(text=text, status="sourced", sources=marks or [best_n], passage=best_passage,
                                       overlap=round(best_score, 2)))
        elif amounts and amounts <= calc_values:
            out.append(SentenceSupport(text=text, status="calculated"))
        else:
            out.append(SentenceSupport(text=text, status="general", overlap=round(best_score, 2)))
    return out
