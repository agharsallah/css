"""Step 5 helpers: which words to highlight, and what to read back before going on.

Two cheap safeguards on top of the transcript, both rule-based so they never invent content:

1. Word confidence. Whisper gives each word a probability. Words below LOW are marked "low"
   (strong highlight), below CHECK "check" (light highlight). Calibrated on the 10 test clips:
   p < 0.5 flags 5% of words and about half of them are real errors, including the words around
   the "nicht" whisper dropped in Basel clip 01.

2. Read-back. The facts that change the answer are repeated to the user: every amount (with the
   term it belongs to, e.g. "Franchise 300 Franken") and every negation, quoted in its clause.
   A wrong number or a lost "nicht" flips the answer, so the user confirms exactly those.
   Limit: a negation whisper dropped completely cannot be read back; the low-confidence
   highlight is the only signal for that.
"""
from __future__ import annotations

import re

LOW, CHECK = 0.5, 0.7

PUNCT = ".,;:!?¿¡\"'«»„“”()[]…"
NUMBER = re.compile(r"^\d[\d'’]*(?:[.,]\d+)?%?$")
UNITS = {
    "franken": "CHF", "fr": "CHF", "chf": "CHF", "francs": "CHF", "franc": "CHF", "franchi": "CHF", "franks": "CHF",
    "prozent": "%", "%": "%", "percento": "%", "percent": "%", "pourcent": "%",
}
# Words that say what an amount is; matched as a prefix or suffix ("Arztrechnung", "Jahresfranchise").
TERMS = {
    "de": ["franchise", "selbstbehalt", "prämie", "rechnung", "kosten", "betrag", "spitalbeitrag", "leistung"],
    "fr": ["franchise", "quote-part", "prime", "facture", "montant", "frais", "contribution"],
    "it": ["franchigia", "aliquota", "premio", "fattura", "importo", "costi"],
    "en": ["deductible", "franchise", "premium", "bill", "invoice", "amount", "cost"],
}
NEGATIONS = {
    "de": {"nicht", "kein", "keine", "keinen", "keinem", "keiner", "keines", "nie", "niemals", "nichts"},
    "fr": {"pas", "jamais", "rien", "aucun", "aucune", "non"},
    "it": {"non", "mai", "niente", "nessun", "nessuno", "nessuna"},
    "en": {"not", "no", "never", "nothing", "n't"},
}
PROMPTS = {
    "de": ("Zur Kontrolle: {facts}.", "Sie sagten: «{quote}».", "Stimmt das so?"),
    "fr": ("Pour vérifier : {facts}.", "Vous avez dit : « {quote} ».", "C'est bien cela ?"),
    "it": ("Per verifica: {facts}.", "Ha detto: «{quote}».", "È corretto?"),
    "en": ("To check: {facts}.", "You said: “{quote}”.", "Is that right?"),
}
CLAUSE_END = re.compile(r"[.,;:!?]$")
# A coordinating conjunction ends a clause going forward. Going back it only does when a new subject
# follows ("... et je ne sais pas"), so "Franchise und Selbstbehalt nicht" stays one clause.
CONJUNCTIONS = {"de": {"und", "oder", "aber", "sondern"}, "fr": {"et", "ou", "mais"},
                "it": {"e", "o", "ma"}, "en": {"and", "or", "but"}}
PRONOUNS = {"ich", "du", "er", "sie", "es", "wir", "ihr", "man", "je", "j", "tu", "il", "elle", "on", "nous", "vous",
            "ils", "elles", "io", "lui", "lei", "noi", "voi", "loro", "i", "we", "you", "he", "she", "they"}
LINKS = {"de", "d", "der", "des", "di", "del", "della", "of", "an", "als"}  # "10% de quote-part", "300 Franken Franchise"


def bare(word: str) -> str:
    return word.strip(PUNCT + "-").lower()


def flag_words(words: list[dict]) -> list[dict]:
    """Add "flag": "low" | "check" | None to each word."""
    return [{**w, "flag": "low" if w["p"] < LOW else "check" if w["p"] < CHECK else None} for w in words]


def parse_amount(token: str) -> float | None:
    t = token.rstrip("%").replace("'", "").replace("’", "")
    if re.fullmatch(r"\d+,\d{1,2}", t):
        t = t.replace(",", ".")
    t = t.replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


def _clause(words: list[dict], i: int, lang: str, back: int = 9, ahead: int = 8) -> tuple[int, int]:
    """Indices [a, b) of the clause around word i: cut at punctuation, conjunctions and a word limit."""
    a = i
    while a > 0 and i - a < back and not CLAUSE_END.search(words[a - 1]["word"]):
        if bare(words[a - 1]["word"]) in CONJUNCTIONS[lang] and bare(words[a]["word"]) in PRONOUNS:
            break
        a -= 1
    b = i + 1
    while (b < len(words) and b - i <= ahead and not CLAUSE_END.search(words[b - 1]["word"])
           and bare(words[b]["word"]) not in CONJUNCTIONS[lang]):
        b += 1
    return a, b


def _is_term(word: str, terms: list[str]) -> bool:
    b = bare(word)
    return any(b.startswith(t) or b.endswith(t) for t in terms)


def read_back(words: list[dict], lang: str) -> dict | None:
    """Amounts and negations to confirm, plus one question to ask. None if there is nothing to read back."""
    lang = lang if lang in PROMPTS else "de"
    terms, negs = TERMS[lang], NEGATIONS[lang]
    items: list[dict] = []

    for i, w in enumerate(words):
        token = w["word"].strip(PUNCT.replace("%", "").replace("'", "").replace("’", ""))
        if not NUMBER.match(token):
            continue
        nxt = bare(words[i + 1]["word"]) if i + 1 < len(words) else ""
        nxt2 = bare(words[i + 2]["word"]) if i + 2 < len(words) else ""
        prev = bare(words[i - 1]["word"]) if i else ""
        if token.endswith("%"):
            unit, unit_words = "%", []
        elif nxt in UNITS:
            unit, unit_words = UNITS[nxt], [i + 1]
        elif nxt == "pour" and nxt2 == "cent":
            unit, unit_words = "%", [i + 1, i + 2]
        elif prev in ("chf", "fr"):
            unit, unit_words = "CHF", [i - 1]
        else:
            continue  # bare numbers (dates, counts) are not read back
        label = None
        end = max([i, *unit_words])
        after = [k for k in (end + 1, end + 2) if k < len(words)]
        if after and bare(words[after[0]]["word"]) in LINKS and len(after) > 1 and _is_term(words[after[1]]["word"], terms):
            label = words[after[1]]["word"].strip(PUNCT)  # "10% de quote-part"
        for j in range(i - 1, max(-1, i - 9), -1):  # else the nearest term before it, same sentence
            if label or (j < i - 1 and re.search(r"[.!?]$", words[j]["word"])):
                break
            if _is_term(words[j]["word"], terms):
                label = words[j]["word"].strip(PUNCT)
        span = sorted({i, *unit_words})
        said = " ".join(words[k]["word"].strip(PUNCT.replace("%", "")) for k in span)
        items.append({
            "type": "amount", "label": label, "text": said, "value": parse_amount(token), "unit": unit,
            "confidence": round(min(words[k]["p"] for k in span), 3),
        })

    # The same amount said twice ("200 francs ... ces 200 francs") is read back once, with its label.
    merged: list[dict] = []
    for it in items:
        same = next((m for m in merged if (m["value"], m["unit"]) == (it["value"], it["unit"])), None)
        if same is None:
            merged.append(it)
        else:
            same["label"] = same["label"] or it["label"]
            same["confidence"] = min(same["confidence"], it["confidence"])
    items = merged

    for i, w in enumerate(words):
        b = bare(w["word"])
        if b in negs or (lang == "en" and b.endswith("n't")):
            a, z = _clause(words, i, lang)
            quote = " ".join(x["word"] for x in words[a:z]).strip(PUNCT + " ")
            items.append({"type": "negation", "text": quote, "word": b, "confidence": round(w["p"], 3)})

    if not items:
        return None
    facts_tpl, quote_tpl, ask = PROMPTS[lang]
    facts = [f"{it['label']} {it['text']}" if it["label"] else it["text"] for it in items if it["type"] == "amount"]
    quotes = [it["text"] for it in items if it["type"] == "negation"]
    parts = []
    if facts:
        parts.append(facts_tpl.format(facts=", ".join(facts)))
    parts += [quote_tpl.format(quote=q) for q in quotes]
    parts.append(ask)
    return {"prompt": " ".join(parts), "items": items,
            "uncertain": any(it["confidence"] < LOW for it in items)}
