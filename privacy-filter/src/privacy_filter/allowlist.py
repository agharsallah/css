"""What must survive the filter, because the next modules need it.

Applied to what Apertus reports (the regex rules are narrow enough not to need it). An amount, a domain term,
a month or a canton is not personal data, and masking it would break the calculator and the retrieval.
"""

import re

DOMAIN_TERMS = {
    # de
    "franchise", "selbstbehalt", "kostenbeteiligung", "prämie", "praemie", "grundversicherung",
    "zusatzversicherung", "krankenkasse", "krankenversicherung", "versicherung", "versicherer", "rechnung",
    "arztrechnung", "leistungsabrechnung", "arzt", "ärztin", "arztpraxis", "hausarzt", "hausärztin", "spital",
    "apotheke", "behandlung", "termin", "medikament", "medikamente", "kalenderjahr", "jahr", "spitalbeitrag",
    "versichertennummer", "versicherungsnummer",
    # fr
    "quote-part", "prime", "assurance", "assureur", "assurance de base", "facture", "médecin", "medecin",
    "hôpital", "hopital", "pharmacie", "traitement", "année", "numéro d'assuré",
    # it
    "aliquota", "premio", "assicurazione", "fattura", "medico", "ospedale", "farmacia", "trattamento",
    # organisations and laws
    "css", "bag", "ofsp", "ufsp", "foph", "kvg", "lamal", "lamal/kvg", "priminfo", "ch.ch", "admin.ch",
}

CANTONS_AND_REGIONS = {
    "schweiz", "suisse", "svizzera", "basel", "bâle", "bern", "berne", "wallis", "valais", "vallese",
    "innerschweiz", "zentralschweiz", "zürich", "zurich", "luzern", "lucerne", "genf", "genève", "geneve",
    "lausanne", "waadt", "vaud", "tessin", "ticino", "graubünden", "aargau", "argovie", "solothurn", "st. gallen",
    "freiburg", "fribourg", "neuenburg", "neuchâtel", "jura", "schwyz", "uri", "obwalden", "nidwalden", "zug",
    "glarus", "thurgau", "schaffhausen", "appenzell", "baselland", "basel-stadt", "basel-landschaft",
}

_MONTHS_DAYS = re.compile(
    r"^(?:januar|jänner|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember|"
    r"janvier|février|mars|avril|juin|juillet|août|septembre|octobre|novembre|décembre|"
    r"gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|dicembre|"
    r"montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|lundi|mardi|mercredi|jeudi|vendredi|samedi|"
    r"dimanche)$"
)
# Amounts, percentages and short numbers: "CHF 1'000", "300 Franken", "10 %", "2026". Long digit runs are not here.
_AMOUNT = re.compile(
    r"^(?:chf|fr\.?)?\s*\d{1,6}(?:['’.,\s]\d{3})*(?:[.,]\d{1,2})?\s*"
    r"(?:chf|franken|fr\.?|francs?|franchi|%|prozent|pour\s?cent|percento)?$"
)


def is_protected(value: str) -> bool:
    v = value.strip().strip(".,;:!?\"'«»").lower()
    if len(v) < 2:
        return True
    return v in DOMAIN_TERMS or v in CANTONS_AND_REGIONS or bool(_MONTHS_DAYS.match(v)) or bool(_AMOUNT.match(v))
