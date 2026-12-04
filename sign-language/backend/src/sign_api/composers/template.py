"""Rule-based sentence: the words in signing order, letters joined into names, digits into numbers.

Sign languages have their own grammar (DSGS often puts the verb last and the question word at the end), so this
is a readable gist, not a translation: "ICH FRANCHISE WECHSELN WANN" -> "Ich Franchise wechseln wann?".
Use the apertus composer for proper German.
"""

from __future__ import annotations

from ..models import RecognizedSign
from .base import Composer, words

QUESTION_GLOSSES = {"WAS", "WANN", "WARUM", "WER", "WO", "WIE"}


class TemplateComposer(Composer):
    name = "template"

    def compose(self, signs: list[RecognizedSign], language: str = "de") -> tuple[str, list[str]]:
        found = words(signs)
        if not any(kind != "unknown" for kind, _ in found):
            return "", []
        text = " ".join(w for _, w in found)
        text = text[0].upper() + text[1:]
        if found[-1][0] == "unknown":
            return text, []
        question = any(s.gloss in QUESTION_GLOSSES for s in signs)
        return text + ("?" if question else "."), []
