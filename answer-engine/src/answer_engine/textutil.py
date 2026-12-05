"""Reading numbers out of text, and making speech text TTS-friendly. Deterministic, no model."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

CITATION = re.compile(r"\s?\[(\d+(?:\s*[,;]\s*\d+)*)\]")
# A number: grouped thousands (1'000, 1’000, 1 000, 1.000, 1,000) or plain, with an optional decimal part.
_NUM = re.compile(
    r"(?<![\w.,'’])(\d{1,3}(?:(?:['’\u202f\u00a0]|[.,](?=\d{3}(?!\d)))\d{3})+|\d+)(?:[.,](\d{1,2})(?![\d]))?"
)
_PERCENT_AFTER = re.compile(r"^\s?(%|prozent|pour\s?cent|per\s?cento|percent|prozänt)", re.I)
_CURRENCY_AFTER = re.compile(r"^\s?(chf|fr\.|franken|franke|franku|franka|francs?|franchi|franco)\b", re.I)
_CURRENCY_BEFORE = re.compile(r"(chf|fr\.)\s?$", re.I)


@dataclass(frozen=True)
class Number:
    value: float
    kind: str  # amount | percent | number
    text: str


def strip_citations(text: str) -> str:
    return CITATION.sub("", text)


def citation_markers(text: str) -> list[int]:
    out: list[int] = []
    for m in CITATION.finditer(text):
        out += [int(n) for n in re.split(r"\s*[,;]\s*", m.group(1))]
    return out


def remap_citations(text: str, mapping: dict[int, int]) -> str:
    """Rewrite [n] markers through mapping (duplicate sources -> the first number), merging repeats: [1, 6] -> [1]."""
    def repl(m: re.Match) -> str:
        nums: list[int] = []
        for n in re.split(r"\s*[,;]\s*", m.group(1)):
            k = mapping.get(int(n), int(n))
            if k not in nums:
                nums.append(k)
        return " [" + ", ".join(map(str, nums)) + "]"
    s = CITATION.sub(repl, text)
    return re.sub(r"(\[\d+(?:, \d+)*\])(\s?\1)+", r"\1", s)


def numbers(text: str) -> list[Number]:
    """Every number in the text (citation markers excluded), with its kind."""
    text = strip_citations(text)
    out = []
    for m in _NUM.finditer(text):
        whole = re.sub(r"\D", "", m.group(1))
        value = float(whole + ("." + m.group(2) if m.group(2) else ""))
        after, before = text[m.end():m.end() + 14], text[max(0, m.start() - 5):m.start()]
        if _PERCENT_AFTER.match(after):
            kind = "percent"
        elif _CURRENCY_AFTER.match(after) or _CURRENCY_BEFORE.search(before):
            kind = "amount"
        else:
            kind = "number"
        out.append(Number(round(value, 2), kind, m.group(0)))
    return out


def number_values(text: str) -> set[float]:
    return {n.value for n in numbers(text)}


# ---------- amounts said in words ----------
# Speech-to-text writes what was said: "tuusigzwöihundert", "zweitausendvierhundert", "deux mille six cents".
# Standard German, the usual Swiss German spellings and French; Italian and English speakers are written as digits.
_UNITS = {
    1: "ein eins eis ei un une", 2: "zwei zwöi zwoi zwee zwo deux", 3: "drei drü drüü trois",
    4: "vier quatre", 5: "fünf füf föif cinq", 6: "sechs sächs six", 7: "sieben siebe sibe sept",
    8: "acht huit", 9: "neun nün nüün neuf", 10: "zehn zäh zää dix", 11: "elf öuf onze",
    12: "zwölf zwöuf douze", 13: "dreizehn drizäh dryzäh treize", 14: "vierzehn vierzäh quatorze",
    15: "fünfzehn füfzäh föifzäh quinze", 16: "sechzehn sächzäh seize", 17: "siebzehn sibezäh",
    18: "achtzehn achtzäh", 19: "neunzehn nünzäh",
    20: "zwanzig zwänzg zwänzig zwanzg vingt vingts", 30: "dreissig dreißig drissg drissig trente",
    40: "vierzig vierzg quarante", 50: "fünfzig füfzg föifzg cinquante", 60: "sechzig sächzg soixante",
    70: "siebzig sibezg septante", 80: "achtzig achtzg huitante octante", 90: "neunzig nünzg nonante",
}
_SCALES = {100: "hundert hunnert hundat cent cents", 1000: "tausend tuusig tusig tuusend tausig tausänd mille"}
_FILLERS = ("und", "e", "a", "ä", "u", "i")  # "fünfundzwanzig", "füfezwänzg", "drüüezwänzg"
_ARTICLES = {"ein", "eins", "eis", "ei", "un", "une"}  # alone they are usually "a"/"one": not an amount
_MORPHEMES = {w: v for v, ws in (_UNITS | _SCALES).items() for w in ws.split()}
_BY_LENGTH = sorted(_MORPHEMES, key=len, reverse=True)
_WORD = re.compile(r"[a-zäöüàâçéèêëîïôûß]+|\d+", re.I)


def _morphemes(word: str, i: int = 0) -> list[int] | None:
    """Split one written word into number parts ("tuusigzwöihundert" -> 1000, 2, 100), or None if it is not one.
    Backtracks, so "einundzwanzig" is ein + und + zwanzig, not ein + un + ..."""
    if i == len(word):
        return []
    for m in _BY_LENGTH:
        if word.startswith(m, i) and (rest := _morphemes(word, i + len(m))) is not None:
            return [_MORPHEMES[m], *rest]
    if i:  # a filler only joins two number parts
        for f in _FILLERS:
            if word.startswith(f, i) and i + len(f) < len(word) and (rest := _morphemes(word, i + len(f))):
                return rest
    return None


def _value(parts: list[int]) -> int:
    total, current = 0, 0
    for i, p in enumerate(parts):
        if p == 1000:
            total, current = total + (current or 1) * 1000, 0
        elif p == 100:
            current = (current or 1) * 100
        elif p == 20 and i and parts[i - 1] == 4:  # quatre-vingt(s) = 80
            current += 76
        else:
            current += p
    return total + current


def spoken_number_values(text: str) -> set[float]:
    """Numbers written as words, in one word or several ("zwei tausend", "mille deux cents", "2 Tuusig")."""
    out: set[float] = set()
    run: list[int] = []
    words_in_run: list[str] = []

    def close() -> None:
        if run and not (len(words_in_run) == 1 and words_in_run[0] in _ARTICLES):
            out.add(float(_value(run)))
        run.clear()
        words_in_run.clear()

    tokens = _WORD.findall(text.lower())
    for i, token in enumerate(tokens):
        if token.isdigit():
            nxt = _morphemes(tokens[i + 1]) if i + 1 < len(tokens) else None
            close()
            if nxt and nxt[0] in _SCALES:  # "2 Tuusig" = 2000
                run.append(int(token))
                words_in_run.append(token)
            continue
        parts = _morphemes(token) if len(token) < 40 else None
        if parts:
            run.extend(parts)
            words_in_run.append(token)
        elif not (run and token in ("und", "et")):  # "vingt et un", "hundert und zwanzig"
            close()
    close()
    return out


def values_in(obj: Any) -> set[float]:
    """Every number inside a JSON-like value (calculator results, slots). A rate 0.1 also yields 10."""
    out: set[float] = set()
    if isinstance(obj, bool) or obj is None:
        return out
    if isinstance(obj, int | float):
        out.add(round(float(obj), 2))
        if 0 < obj < 1:
            out.add(round(float(obj) * 100, 2))
    elif isinstance(obj, dict):
        for v in obj.values():
            out |= values_in(v)
    elif isinstance(obj, list | tuple | set):
        for v in obj:
            out |= values_in(v)
    elif isinstance(obj, str):
        out |= number_values(obj)
    return out


def words(text: str) -> int:
    return len(re.findall(r"\S+", text))


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜÀ-Ý\d])", text.strip())
    return [p for p in parts if p]


_SOURCE_WORD = r"(?:Quellen?|Sources?|Fonte|Fonti)"
_SOURCE_LINE = re.compile(
    rf"\s*\b{_SOURCE_WORD}\s*:?\s*(?:(?:BAG|OFSP|UFSP|FOPH|CSS)\b[^\[\n]*)?((?:\[\d+(?:\s*,\s*\d+)*\][\s,]*)+)\.?\s*$",
    re.I)
_SOURCE_NAME = re.compile(rf"\s*\b{_SOURCE_WORD}\s*:\s*(?:BAG|OFSP|UFSP|FOPH|CSS)\b[^\n\[]*$", re.I)


def clean_display(text: str) -> str:
    """Screen text: plain prose (no bold, headings or one-item lists; a list of 2+ steps stays), no trailing
    "Quelle: [1]" line (the markers stay)."""
    s = re.sub(r"(\*\*|__)(.+?)\1", r"\2", text)
    s = re.sub(r"^\s*#+\s*", "", s, flags=re.M)  # headings
    bullets = re.findall(r"^\s*(?:[-•*]|\d+[.)])\s+", s, flags=re.M)
    if len(bullets) < 2:  # a "list" of one item is just a sentence
        s = re.sub(r"^\s*(?:[-•*]|\d+[.)])\s+", "", s, flags=re.M)
        s = re.sub(r"\s*\n\s*", " ", s)
    s = _SOURCE_LINE.sub(lambda m: " " + "".join(re.findall(r"\[[^\]]+\]", m.group(1))), s)
    s = _SOURCE_NAME.sub("", s)
    return s.strip()


# ---------- speech ----------


@lru_cache(maxsize=4)
def load_speech_rules(path: Path) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _ungrouped(m: re.Match) -> str:
    """A _NUM match without its thousands separators; the decimals stay as written."""
    return re.sub(r"\D", "", m.group(1)) + m.group(0)[len(m.group(1)):]


def to_speech(text: str, language: str, rules: dict[str, Any]) -> str:
    """Make a text TTS-friendly: no citations/Markdown/URLs/brackets/abbreviations, '370 Franken', '10 Prozent',
    digits without thousands separators. Numbers keep their value."""
    r = rules.get(language) or rules.get("de") or {}
    s = strip_citations(text)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)  # Markdown links
    s = re.sub(r"[*_#`>|]+", "", s)
    s = re.sub(r"^\s*[-•]\s+", "", s, flags=re.M)
    for url, spoken in sorted((r.get("urls") or {}).items(), key=lambda kv: -len(kv[0])):
        s = re.sub(rf"(https?://)?{re.escape(url)}(?:/[^\s,;]*[^\s,;.])?/?", spoken, s, flags=re.I)
    s = re.sub(r"https?://\S+", "", s)
    for abbr, full in sorted((r.get("abbreviations") or {}).items(), key=lambda kv: -len(kv[0])):
        s = re.sub(rf"(?<!\w){re.escape(abbr)}(?!\w)", full, s)
    s = re.sub(r"\s*\(([^)]*)\)", r", \1,", s)  # parentheses -> commas
    s = s.replace("(", "").replace(")", "")
    currency, percent = r.get("currency", "Franken"), r.get("percent", "Prozent")
    s = _NUM.sub(_ungrouped, s)  # 1'000, 1’000, 1 000, 1,000, 1.000 -> 1000: read exactly as numbers() reads them
    s = re.sub(r"\b(?:CHF|Fr\.)\s?(\d+(?:[.,]\d{1,2})?)(?:\.[–-]{1,2})?(?!\d)", rf"\1 {currency}", s)
    s = re.sub(r"(\d)\s?CHF\b", rf"\1 {currency}", s)
    s = re.sub(r"(\d)\s?%", rf"\1 {percent}", s)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r",\s*,", ",", s)
    s = re.sub(r",([.!?])", r"\1", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def trim_speech(text: str, max_words: int, max_sentences: int, keep: set[float] | None = None) -> str:
    """Keep whole sentences within the limits. The first sentence always stays, and sentences that say a number in
    `keep` (e.g. what the customer pays) are kept before any other."""
    parts = sentences(text)
    keep = keep or set()
    required = [i for i, p in enumerate(parts) if number_values(p) & keep]
    chosen = sorted(set(required[:max_sentences]) | ({0} if parts else set()))
    for i in range(len(parts)):
        if i in chosen:
            continue
        candidate = sorted([*chosen, i])
        if len(candidate) > max_sentences or words(" ".join(parts[j] for j in candidate)) > max_words:
            continue
        chosen = candidate
    return " ".join(parts[i] for i in chosen)


def drop_sentences_with(text: str, values: set[float]) -> str:
    """Remove the sentences that state any of these numbers (claims that failed the number check)."""
    return " ".join(p for p in sentences(text) if not number_values(p) & values)


def drop_sentences_where(text: str, bad) -> str:
    """Remove the sentences for which bad(sentence) is true."""
    return " ".join(p for p in sentences(text) if not bad(p))


def drop_restatements(text: str, totals: set[float]) -> str:
    """Remove sentences that only restate the result totals (the model repeating the result sentence), e.g.
    "Ihr Anteil beträgt also CHF 370, die Kasse übernimmt CHF 630." or "Zusammen zahlen Sie also CHF 370."
    A sentence with other numbers too (a calculation step) is kept. Paragraph breaks are kept."""
    out = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        kept = [p for p in sentences(paragraph) if not (values := number_values(p)) or not values <= totals]
        if kept:
            out.append(" ".join(kept))
    return "\n\n".join(out)


def money(value: float, language: str) -> str:
    """CHF amount for display: 1'200 (de/fr/it), 1,200 (en); decimals kept."""
    value = round(float(value), 2)
    whole = f"{int(value):,}".replace(",", "," if language == "en" else "'")
    return whole if value == int(value) else f"{whole}.{round(value * 100) % 100:02d}"
