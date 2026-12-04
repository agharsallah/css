"""German sentence from the glosses with Apertus. Falls back to the template composer on any error."""

from __future__ import annotations

import json
import logging

from ..models import RecognizedSign
from .base import Composer, words
from .template import TemplateComposer

log = logging.getLogger(__name__)

SYSTEM = """Du übersetzt erkannte Gebärden der Deutschschweizer Gebärdensprache (DSGS) in einen natürlichen,
kurzen deutschen Satz für eine Krankenversicherung.

Regeln:
- Verwende nur die Bedeutung der gegebenen Gebärden. Erfinde keine Inhalte, Beträge, Namen oder Daten.
- Gebärdensprache hat eine eigene Grammatik (z. B. Fragewort am Ende). Bilde daraus korrektes Deutsch.
- Gebärdensprache markiert Fragen oft nur mit dem Gesicht, das hier nicht erkannt wird. Die Person schreibt einer
  Krankenkasse: ergibt der Satz als Frage Sinn (Kosten, Bezahlen, Termine, Wechsel), formuliere eine Frage.
- Die Person ist versichert und fragt ihre Krankenkasse. Fehlt ein Subjekt bei Bezahlen, Zahlen, Übernehmen oder
  Zurückzahlen, ist die Krankenkasse gemeint, nicht die Person.
- Buchstabierte Wörter und Zahlen übernimmst du genau so.

Beispiele:
NOTFALL BEZAHLEN -> Bezahlt die Krankenkasse einen Notfall?
FRANCHISE WECHSELN WANN -> Wann kann ich meine Franchise wechseln?
ZAHNARZT KOSTEN ZURUECKZAHLEN -> Zahlt die Krankenkasse Zahnarztkosten zurück?
- "…" heisst: eine Gebärde wurde nicht erkannt. Lass sie weg, ausser der Satz wird dadurch falsch; dann schreibe "…".
- Antworte nur mit dem Satz, ohne Anführungszeichen und ohne Erklärung."""


class ApertusComposer(Composer):
    name = "apertus"

    def __init__(self, cfg, vocabulary):
        super().__init__(cfg, vocabulary)
        self._fallback = TemplateComposer(cfg, vocabulary)
        self._client = None

    def _get_client(self):
        if self._client is None:
            from apertus_client import ApertusClient

            self._client = ApertusClient(model=self.cfg.apertus_model, system=SYSTEM,
                                         temperature=self.cfg.apertus_temperature,
                                         max_tokens=self.cfg.apertus_max_tokens)
        return self._client

    def compose(self, signs: list[RecognizedSign], language: str = "de") -> tuple[str, list[str]]:
        gist, _ = self._fallback.compose(signs, language)
        if not signs:
            return gist, []
        tokens = [w for _, w in words(signs)]
        prompt = (f"Gebärden (in Reihenfolge): {json.dumps([s.gloss for s in signs], ensure_ascii=False)}\n"
                  f"Wörter: {json.dumps(tokens, ensure_ascii=False)}\n"
                  f"Wörtliche Reihung: {gist}\nSatz:")
        try:
            text = self._get_client().ask(prompt).strip().strip('"').strip()
        except Exception as exc:  # gateway down, no key, quota: the template sentence is still useful
            log.warning("apertus composer failed, using template: %s", exc)
            return gist, [f"apertus composer unavailable ({type(exc).__name__}); template sentence used"]
        return (text or gist), []
