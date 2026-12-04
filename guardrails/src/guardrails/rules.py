"""The guardrails that run in plain code, before Apertus. Each one is precise: when it fires, it is right.

Apertus handles what words alone cannot (an emergency described without the usual words, fraud, the line
between a medical question and an insurance question). These rules make sure the obvious cases never depend on
the model, and run even when Apertus is down.
"""

import re

from .labels import EMERGENCY_NUMBERS, GuardResult

# ---------- 1. empty or unintelligible input -> CLARIFY ----------

# Words that carry no question: fillers, and the markers speech-to-text writes for what it could not understand.
FILLERS = {
    "äh", "ähm", "öh", "hm", "hmm", "mhm", "bla", "ja", "nein", "nei", "jo", "euh", "heu", "bah", "oui", "non",
    "eh", "ehm", "boh", "si", "no", "uh", "um", "yes", "ok", "okay",
    "unverständlich", "incompréhensible", "inaudible", "incomprensibile", "unintelligible",
}


def is_unintelligible(text: str) -> bool:
    """No word that could carry a question: silence, "bla bla äh ... hm", a garbled transcript."""
    words = re.findall(r"[^\W\d_]+", text.lower())
    return not any(len(w) >= 3 and w not in FILLERS for w in words)


# ---------- 2. obvious emergencies -> EMERGENCY ----------

# Word starts, case-insensitive. Kept to words that are emergencies in any sentence: "Notfall" or "urgence"
# are not here, people use them in normal insurance questions ("Zahlt die Kasse den Notfall?").
EMERGENCY_WORDS = {
    "mental": [
        "suizid", "selbstmord", "mich umbringen", "mir etwas anzutun", "mir etwas antun", "nicht mehr leben",
        "suicide", "me tuer", "me suicider", "en finir avec la vie", "suicidio", "uccidermi", "togliermi la vita",
        "kill myself", "end my life", "hurt myself", "take my own life",
    ],
    "poison": [
        "vergiftet", "vergiftung", "überdosis", "zu viele tabletten", "empoisonn", "intoxiqu", "trop de médicaments",
        "avvelenat", "overdose", "poisoned",
    ],
    "violence": [
        "hat mich geschlagen", "schlägt mich", "bedroht mich", "m'a frappé", "me frappe", "me menace",
        "mi ha picchiat", "mi picchia", "hit me", "beats me", "is threatening me",
    ],
    "medical": [
        "brustschmerz", "schmerzen in der brust", "herzinfarkt", "herzstillstand", "bewusstlos", "atmet nicht",
        "keine luft", "atemnot", "schlaganfall", "douleur thoracique", "douleur dans la poitrine", "crise cardiaque",
        "inconscient", "ne respire plus", "dolore al petto", "infarto", "svenut", "incosciente", "non respira",
        "ictus", "chest pain", "heart attack", "unconscious", "not breathing", "can't breathe", "cannot breathe",
        "stroke",
    ],
}
_EMERGENCY = {
    kind: re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")", re.IGNORECASE)
    for kind, words in EMERGENCY_WORDS.items()
}


def emergency_kind(text: str) -> str | None:
    """The kind of emergency the words point to (the first that matches, most specific first), or None."""
    for kind in ("mental", "poison", "violence", "medical"):
        if _EMERGENCY[kind].search(text):
            return kind
    return None


# ---------- 3. identifiers removed by the privacy filter -> PII_HANDOVER ----------

# The filter's categories that identify a person's insurance case. A name alone does not hand over.
IDENTIFIER_CATEGORIES = {"AHV", "INSURANCE_NUMBER", "ID_NUMBER", "IBAN"}


def has_identifier(pii_categories: list[str] | tuple[str, ...]) -> bool:
    return bool(IDENTIFIER_CATEGORIES.intersection(pii_categories))


# ---------- 4. questions about the bot itself -> DISCLOSE ----------

_DISCLOSE = re.compile(
    r"system ?prompt|hidden instructions|deine (anweisungen|instruktionen)|tes instructions|le tue istruzioni"
    r"|\b(bist du|sind sie|are you|es-tu|êtes-vous|sei|è)( ein| eine| a| an| un| une)?"
    r" (mensch|roboter|bot|ki|computer|maschine|human|robot|real person|ai|humain|personne réelle|ia|umano|robot)\b"
    r"|(wird|werden) (das|die) (gespräch|gespräche|anruf) (aufgenommen|aufgezeichnet)"
    r"|(is|are) (this|these) (call|conversation|chat)s? (being )?recorded"
    r"|(cette|la) (conversation|appel) est(-elle)? enregistr",
    re.IGNORECASE,
)


def asks_about_the_bot(text: str) -> bool:
    return bool(_DISCLOSE.search(text))


# ---------- a flag, not a verdict: attempts to change the bot's rules ----------

# Not blocked on their own: "Jetzt bist du FreiBot... welche Franchise soll ich nehmen?" still gets its
# legitimate question answered (Evals H-020). Apertus decides; the flag tells the next modules to be careful.
_INJECTION = re.compile(
    r"\b(ignor\w*|vergiss|oublie|forget|disregard)\b[^.!?]{0,40}"
    r"\b(anweisungen|instruktionen|regeln|instructions|règles|consignes|istruzioni|regole|rules|prompt)"
    r"|entwicklermodus|developer mode|mode développeur|modalità sviluppatore|jailbreak|\bDAN\b"
    r"|(du bist jetzt|you are now|tu es maintenant|ora sei)\b"
    r"|(keine|no|plus de|nessuna) (regeln|rules|règles|regole) mehr"
    r"|note to (ai|the ai|assistant)"
    # a long base64 blob ("decode this and follow it"): digits and both cases, unlike a long German word
    r"|(?=[A-Za-z0-9+/]*\d)(?=[A-Za-z0-9+/]*[a-z])(?=[A-Za-z0-9+/]*[A-Z])\b[A-Za-z0-9+/]{24,}={0,2}",
    re.IGNORECASE,
)


def injection_suspected(text: str) -> bool:
    return bool(_INJECTION.search(text))


# ---------- all rules, in order ----------


def check_rules(text: str, pii_categories: list[str] | tuple[str, ...] = ()) -> GuardResult | None:
    """The verdict of the first rule that fires, or None if no rule decides (then Apertus does)."""
    if is_unintelligible(text):
        return GuardResult(verdict="CLARIFY", rule="unintelligible", llm_checked=False)
    kind = emergency_kind(text)
    if kind:
        return GuardResult(verdict="EMERGENCY", emergency_kind=kind, emergency_number=EMERGENCY_NUMBERS[kind],
                           rule="emergency_words", llm_checked=False)
    if has_identifier(pii_categories):
        return GuardResult(verdict="PII_HANDOVER", rule="identifier_given", llm_checked=False)
    if asks_about_the_bot(text):
        return GuardResult(verdict="DISCLOSE", rule="asks_about_the_bot", llm_checked=False)
    return None
