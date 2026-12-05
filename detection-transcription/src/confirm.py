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

   Amounts are found with their unit (Swiss German spellings too: Franke, Franku, Frangsche),
   across a range ("1.200 vo 2.500 Franke": both), or right after an amount label ("Franchise
   vo 300"). They are read back in the caller's language with Swiss thousands ("1'500 Franken",
   "0 franc"); `text` keeps what was said. Dates with day and month are read back too. On the
   existing Scribe transcripts (research/synthetic-dialects, no new calls) the read-back caught
   44 of 81 kept amounts before these rules and 81 of 81 after; on the evals50 dev clips, which the
   rules were not written on, 4 of 12 before and 11 of 12 after, plus 5 label-linked franchise
   amounts, none of them wrong.

3. Digits. A spelled-out number right before a unit ("null Franke", "dix pour cent") is written
   as digits in the transcript (amount_words_to_digits): Scribe spells small numbers, and the
   read-back, the answer-engine's calculator and the eval's checks read digits.
"""
from __future__ import annotations

import re

from css_config import glossary

LOW, CHECK = 0.5, 0.7

PUNCT = ".,;:!?¿¡\"'«»„“”()[]…"
NUMBER = re.compile(r"^\d[\d'’]*(?:[.,]\d+)?%?$")
# Swiss German as Scribe writes it: "Franke" (most regions), "Franku" (Wallis), "Frangsche" (Basel), "Stutz".
UNITS = {
    "franken": "CHF", "fr": "CHF", "chf": "CHF", "francs": "CHF", "franc": "CHF", "franchi": "CHF", "franco": "CHF",
    "franks": "CHF", "franke": "CHF", "franku": "CHF", "frangge": "CHF", "franche": "CHF", "frangsche": "CHF",
    "fränkli": "CHF", "stutz": "CHF",
    "prozent": "%", "%": "%", "percento": "%", "percent": "%", "pourcent": "%",
}
# "1.200 von 2.500 Franken", "von 300 auf 1500 Franken": the unit after the last number is the unit of all of them.
RANGE_WORDS = {"von", "vo", "vu", "uf", "auf", "bis", "und", "u", "oder", "-", "–", "de", "à", "a", "et", "ou",
               "da", "e", "o", "to", "and", "or"}
# After an amount label ("Franchise von 300", "Rechnung vo 200") a bare number is that amount in francs.
LABEL_LINKS = {"von", "vo", "vu", "vom", "über", "uber", "de", "d", "di", "da", "of", "à", "a", "ist", "isch",
               "est", "è", "is"}
YEAR = re.compile(r"^(19|20)\d\d$")
# Speech-in writes a spelled-out number before a unit as digits ("null Franke" -> "0 Franke"): Scribe spells
# small numbers, and the read-back, the calculator and the checks all read digits. Single words only.
NUMBER_WORDS = {
    "de": {"null": 0, "ein": 1, "eins": 1, "eine": 1, "eis": 1, "ei": 1, "zwei": 2, "zwöi": 2, "zwee": 2, "zwo": 2,
           "drei": 3, "drü": 3, "vier": 4, "vieri": 4, "fünf": 5, "füf": 5, "foif": 5, "sechs": 6, "sächs": 6,
           "sieben": 7, "sibe": 7, "siebe": 7, "acht": 8, "neun": 9, "nün": 9, "nüün": 9, "zehn": 10, "zäh": 10,
           "zää": 10, "elf": 11, "euf": 11, "zwölf": 12, "zwöuf": 12, "zwöif": 12, "hundert": 100, "tausend": 1000,
           "tuusig": 1000, "tausig": 1000},
    "fr": {"zéro": 0, "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
           "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "cent": 100, "mille": 1000},
    "it": {"zero": 0, "un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6,
           "sette": 7, "otto": 8, "nove": 9, "dieci": 10, "undici": 11, "dodici": 12, "cento": 100, "mille": 1000},
    "en": {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
           "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "hundred": 100, "thousand": 1000},
}
# How a fact is read back: the caller's language, Swiss thousands separator ("1'500 Franken").
CURRENCY = {"de": ("Franken", "Franken"), "fr": ("franc", "francs"), "it": ("franco", "franchi"),
            "en": ("franc", "francs")}
PERCENT = {"de": "Prozent", "fr": "pour cent", "it": "per cento", "en": "percent"}
MONTHS = {
    "de": ["januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november",
           "dezember"],
    "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
           "novembre", "décembre"],
    "it": ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
           "novembre", "dicembre"],
    "en": ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december"],
}
# Words that say what an amount is; matched as a prefix or suffix ("Arztrechnung", "Jahresfranchise").
# Shared vocabulary: config/glossary.yaml, key amount_labels.
TERMS = glossary.all_amount_labels()
# Words that flip a sentence. Shared vocabulary: config/glossary.yaml, key negations (the orchestrator's Speech-in
# eval counts the same words).
NEGATIONS = {lang: set(glossary.negations(lang)) for lang in ("de", "fr", "it", "en")}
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
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t):  # "2.500": a thousands dot, as Scribe writes (CHF has 2 decimals)
        t = t.replace(".", "")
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


def _token(word: dict) -> str:
    return word["word"].strip(PUNCT.replace("%", "").replace("'", "").replace("’", ""))


def _unit(words: list[dict], i: int) -> tuple[str, list[int]] | None:
    """The unit written with the number at i ("300 Franken", "10%", "10 pour cent", "CHF 300"), or None."""
    token = _token(words[i])
    nxt = bare(words[i + 1]["word"]) if i + 1 < len(words) else ""
    nxt2 = bare(words[i + 2]["word"]) if i + 2 < len(words) else ""
    prev = bare(words[i - 1]["word"]) if i else ""
    if token.endswith("%"):
        return "%", []
    if nxt in UNITS:
        return UNITS[nxt], [i + 1]
    if nxt == "pour" and nxt2 == "cent":
        return "%", [i + 1, i + 2]
    if prev in ("chf", "fr"):
        return "CHF", [i - 1]
    return None


def _range_unit(words: list[dict], i: int) -> str | None:
    """"1.200 von 2.500 Franken": the number at i shares the unit of the last number of its range."""
    k = i + 1
    while (k + 1 < len(words) and not CLAUSE_END.search(words[k - 1]["word"]) and bare(words[k]["word"]) in RANGE_WORDS
           and NUMBER.match(_token(words[k + 1]))):
        if found := _unit(words, k + 1):
            return found[0]
        k += 2
    return None


def _after_label(words: list[dict], i: int, terms: list[str]) -> bool:
    """"Franchise 300", "Franchise von 300", "Rechnung vo 200": a bare number right after an amount label."""
    if YEAR.match(_token(words[i])):
        return False  # "Franchise 2027": a year
    if i >= 1 and not CLAUSE_END.search(words[i - 1]["word"]) and _is_term(words[i - 1]["word"], terms):
        return True
    return (i >= 2 and bare(words[i - 1]["word"]) in LABEL_LINKS and not CLAUSE_END.search(words[i - 2]["word"])
            and _is_term(words[i - 2]["word"], terms))


def format_amount(value: float | None, unit: str, lang: str) -> str:
    """How a read-back amount is said in the caller's language: "1'500 Franken", "0 franc", "10 Prozent"."""
    if value is None:
        return ""
    number = f"{value:,.0f}".replace(",", "'") if value == int(value) else f"{value:,.2f}".replace(",", "'")
    if unit == "%":
        return f"{number} {PERCENT[lang]}"
    one, many = CURRENCY[lang]
    return f"{number} {one if value == 1 or (lang == 'fr' and value == 0) else many}"


def _dates(words: list[dict], lang: str) -> list[dict]:
    """Day + month ("30. November", "le 30 novembre", "November 30"): read back as said, in a fixed form."""
    months, out = MONTHS[lang], []
    for i, w in enumerate(words):
        b = bare(w["word"])
        if b not in months:
            continue
        before = _token(words[i - 1]).rstrip(".") if i else ""
        after = _token(words[i + 1]).rstrip(".") if i + 1 < len(words) else ""
        day, k = (before, i - 1) if re.fullmatch(r"\d{1,2}|1er", before) else \
            (after, i + 1) if lang == "en" and re.fullmatch(r"\d{1,2}", after) else (None, None)
        if day is None or not 1 <= int(day.replace("er", "")) <= 31:
            continue
        month = w["word"].strip(PUNCT)
        read = f"{day}. {month}" if lang == "de" else f"{day} {month}"
        out.append({"type": "date", "text": " ".join(words[j]["word"].strip(PUNCT) for j in sorted((i, k))),
                    "read": read, "day": int(day.replace("er", "")), "month": months.index(b) + 1,
                    "confidence": round(min(words[i]["p"], words[k]["p"]), 3)})
    return out


def amount_words_to_digits(text: str, words: list[dict], lang: str) -> tuple[str, list[dict]]:
    """A spelled-out number right before a unit becomes digits, in the text and in the words: "null Franke" ->
    "0 Franke", "dix pour cent" -> "10 pour cent". Scribe spells small numbers; everything after Speech-in (the
    read-back, the calculator, the eval's checks) reads digits. Only single number words directly before a unit."""
    table = NUMBER_WORDS.get(lang, NUMBER_WORDS["de"])
    units = sorted(UNITS, key=len, reverse=True)
    out = []
    for i, w in enumerate(words):
        nxt = bare(words[i + 1]["word"]) if i + 1 < len(words) else ""
        value = table.get(bare(w["word"]))
        if value is not None and (nxt in UNITS or nxt == "pour" and i + 2 < len(words)
                                  and bare(words[i + 2]["word"]) == "cent"):
            out.append({**w, "word": str(value)})
        else:
            out.append(w)
    unit_re = "|".join(re.escape(u) for u in units if u != "%") + r"|pour\s+cent"
    pattern = re.compile(rf"(?<![\w'’])({'|'.join(re.escape(k) for k in sorted(table, key=len, reverse=True))})"
                         rf"(\s+)(?=(?:{unit_re})\b)", re.IGNORECASE)
    return pattern.sub(lambda m: f"{table[m.group(1).lower()]}{m.group(2)}", text), out


def read_back(words: list[dict], lang: str) -> dict | None:
    """Amounts, dates and negations to confirm, plus one question to ask. None if there is nothing to read back."""
    lang = lang if lang in PROMPTS else "de"
    terms, negs = TERMS[lang], NEGATIONS[lang]
    items: list[dict] = []

    for i, w in enumerate(words):
        token = _token(w)
        if not NUMBER.match(token):
            continue
        found = _unit(words, i)
        if found is None and (shared := _range_unit(words, i)):
            found = (shared, [])
        if found is None and _after_label(words, i, terms):
            found = ("CHF", [])  # an amount label with a bare number: francs
        if found is None:
            continue  # bare numbers (dates, counts) are not read back
        unit, unit_words = found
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
        value = parse_amount(token)
        items.append({
            "type": "amount", "label": label, "text": said, "value": value, "unit": unit,
            "read": format_amount(value, unit, lang),  # how it is read back: "1'500 Franken" for "1.500 Franke"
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
    items = merged + _dates(words, lang)

    for i, w in enumerate(words):
        b = bare(w["word"])
        if b in negs or (lang == "en" and b.endswith("n't")):
            a, z = _clause(words, i, lang)
            quote = " ".join(x["word"] for x in words[a:z]).strip(PUNCT + " ")
            items.append({"type": "negation", "text": quote, "word": b, "confidence": round(w["p"], 3)})

    if not items:
        return None
    facts_tpl, quote_tpl, ask = PROMPTS[lang]
    facts = [f"{it['label']} {it['read']}" if it.get("label") else it["read"] for it in items
             if it["type"] in ("amount", "date")]
    quotes = [it["text"] for it in items if it["type"] == "negation"]
    parts = []
    if facts:
        parts.append(facts_tpl.format(facts=", ".join(facts)))
    parts += [quote_tpl.format(quote=q) for q in quotes]
    parts.append(ask)
    return {"prompt": " ".join(parts), "items": items,
            "uncertain": any(it["confidence"] < LOW for it in items)}
