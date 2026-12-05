"""Typical speech-to-text noise, made by general rules: the "noisy transcript" variant of the Robustness layer.

    stt_noise("Was ist eigentlich die Franchise bei 300 Franken?", "de", seed=0)
    -> Noisy(text="was ist die franchise bei dreihundert franken", rules=[...])

Rules, applied in this order to every text (each one only where it applies):

1. one number becomes a number word ("300" -> "dreihundert"; for a Swiss German speaker "drühundert"), as a
   recogniser writes out what it heard. German only (Standard or Swiss); other languages keep their digits.
   Only a plain amount qualifies: no decimal, no date, no identifier (more than 5 digits), no leading zero.
2. one word is lost: a filler ("eigentlich", "euh", "allora", "um") when the text has one, else a short word (three
   letters or fewer). Never a negation (glossary.negations), an insurance term (css_config.glossary), or a word
   next to a number ("CHF 300", "300 Fr.").
3. everything lower-case.
4. punctuation lost (except inside numbers: "2.50", "1'000").

Deterministic: the choices (which number, which word) come from a random generator seeded with `seed` and the text
itself, so the same text always gets the same noise and nothing depends on a case id. These are rules for a whole
class of inputs; nothing here may be edited for one eval case (E2E_PLAN.md, "No overfitting").
"""

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass, field

from css_config import glossary

# Fillers a recogniser keeps or drops, per language. A filler carries no meaning: losing it changes nothing.
FILLERS: dict[str, frozenset[str]] = {
    "de": frozenset({"eigentlich", "also", "ja", "halt", "mal", "denn", "doch", "eben", "gerade", "bitte", "nun",
                     "äh", "ähm", "hm", "so", "einfach", "genau", "irgendwie"}),
    "fr": frozenset({"euh", "bon", "alors", "donc", "bien", "juste", "vraiment", "enfin", "quoi", "voilà"}),
    "it": frozenset({"allora", "ecco", "beh", "cioè", "pure", "proprio", "quindi", "insomma", "dunque"}),
    "en": frozenset({"um", "uh", "well", "so", "just", "actually", "really", "like", "please", "basically"}),
}
SHORT_WORD = 3  # letters: the longest word rule 2 may drop when the text has no filler
MAX_AMOUNT = 99_999

TOKEN = re.compile(r"\d{1,3}(?:['’]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?|[^\W\d_]+(?:['’][^\W\d_]+)*", re.UNICODE)
# A plain amount: "300", "1'000", "1’500"; not part of a date, a decimal, an identifier or a time.
AMOUNT = re.compile(r"(?<![\w.,'’/:\-])(?:\d{1,3}(?:['’]\d{3})+|\d+)(?![\w'’/:\-]|[.,]\d)")
PUNCTUATION = re.compile(r"[.,](?!\d)|(?<!\d)[.,]|[;:!?¿¡\"“”„«»()\[\]…–—]")  # "2.50" keeps its point


@dataclass
class Noisy:
    text: str
    rules: list[str] = field(default_factory=list)  # what was done, for the failure list


# ----------------------------------------------------------------------------------------------- number words
_DE_ONES = ["null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf",
            "zwölf", "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn"]
_DE_TENS = ["", "", "zwanzig", "dreissig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig"]
# Swiss German as a recogniser trained on it writes it (Zurich-like spelling; regions differ, the rule does not).
_GSW_ONES = ["null", "eis", "zwöi", "drü", "vier", "füf", "sächs", "sibe", "acht", "nün", "zäh", "elf", "zwölf",
             "drizä", "vierzä", "füfzä", "sächzä", "sibezä", "achtzä", "nünzä"]
_GSW_TENS = ["", "", "zwänzg", "drissg", "vierzg", "füfzg", "sächzg", "sibezg", "achtzg", "nünzg"]


def number_word(n: int, swiss: bool = False) -> str:
    """0 <= n <= 999'999 as one German number word: 300 -> "dreihundert" (Swiss: "drühundert"), 1250 ->
    "tausendzweihundertfünfzig", 21 -> "einundzwanzig" (Swiss: "einezwänzg")."""
    if not 0 <= n <= 999_999:
        raise ValueError(n)
    ones, tens = (_GSW_ONES, _GSW_TENS) if swiss else (_DE_ONES, _DE_TENS)
    one_prefix, joiner, hundred, thousand = ("ein", "e", "hundert", "tuusig") if swiss else \
        ("ein", "und", "hundert", "tausend")

    def below_100(k: int) -> str:
        if k < 20:
            return ones[k]
        unit, ten = k % 10, k // 10
        if not unit:
            return tens[ten]
        return (one_prefix if unit == 1 else ones[unit]) + joiner + tens[ten]

    def below_1000(k: int) -> str:
        h, rest = divmod(k, 100)
        head = "" if not h else (hundred if h == 1 else ones[h] + hundred)
        return head + (below_100(rest) if rest else "")

    if n == 0:
        return ones[0]
    t, rest = divmod(n, 1000)
    multiplier = below_1000(t)
    if multiplier.endswith(ones[1]):  # "einundzwanzigtausend", but "hunderteintausend"
        multiplier = multiplier[: -len(ones[1])] + one_prefix
    head = "" if not t else (thousand if t == 1 else multiplier + thousand)
    return head + (below_1000(rest) if rest else "")


def _amount_value(token: str) -> int | None:
    digits = re.sub(r"['’]", "", token)
    if len(digits) > 1 and digits.startswith("0"):
        return None
    value = int(digits)
    return value if 0 < value <= MAX_AMOUNT else None


# ---------------------------------------------------------------------------------------------------- the rules
def _rng(seed: int | str, text: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}\x00{text}".encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


def _numbers_to_word(text: str, rng: random.Random, swiss: bool) -> tuple[str, str | None]:
    found = [m for m in AMOUNT.finditer(text) if _amount_value(m.group()) is not None]
    if not found:
        return text, None
    m = rng.choice(found)
    word = number_word(_amount_value(m.group()) or 0, swiss)
    return text[:m.start()] + word + text[m.end():], f"number word: {m.group()} -> {word}"


def _drop_word(text: str, language: str, rng: random.Random) -> tuple[str, str | None]:
    tokens = list(TOKEN.finditer(text))
    keep = glossary.negations(language) | {w.lower() for w in glossary.terms()}
    fillers = FILLERS.get(language, frozenset())

    def droppable(i: int, short: bool) -> bool:
        word = tokens[i].group()
        low = word.lower()
        if not word[0].isalpha() or low in keep:
            return False
        if any(0 <= j < len(tokens) and tokens[j].group()[0].isdigit() for j in (i - 1, i + 1)):
            return False  # "CHF 300", "300 Franken": the unit stays with its amount
        return len(word) <= SHORT_WORD if short else low in fillers

    candidates = [i for i in range(len(tokens)) if droppable(i, short=False)]
    kind = "filler"
    if not candidates:
        candidates, kind = [i for i in range(len(tokens)) if droppable(i, short=True)], "short word"
    if not candidates:
        return text, None
    m = tokens[rng.choice(candidates)]
    out = (text[:m.start()].rstrip() + " " + text[m.end():].lstrip()).strip()
    return out, f"dropped {kind}: {m.group()}"


def stt_noise(text: str, language: str, seed: int | str = 0, swiss: bool = False) -> Noisy:
    """`text` as a recogniser might write it (rules 1 to 4 above). `language`: de, fr, it, en (others: rules 2 to 4
    without fillers); `swiss`: the speaker speaks Swiss German (number words in Swiss spelling)."""
    rng = _rng(seed, text)
    noisy, rules = text, []
    if language == "de":
        noisy, rule = _numbers_to_word(noisy, rng, swiss)
        rules += [rule] if rule else []
    noisy, rule = _drop_word(noisy, language, rng)
    rules += [rule] if rule else []
    lowered = noisy.lower()
    if lowered != noisy:
        rules.append("lower-case")
    stripped = re.sub(r"\s+", " ", PUNCTUATION.sub(" ", lowered)).strip()
    if stripped != lowered.strip():
        rules.append("no punctuation")
    return Noisy(stripped, rules)
