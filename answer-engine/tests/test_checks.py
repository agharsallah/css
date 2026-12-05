import pytest

from answer_engine.checks import (
    CheckContext,
    check_citations,
    check_dialect,
    check_dialect_wording,
    check_facts,
    check_forbidden,
    check_numbers,
    check_parity,
    fact_violation,
    foreign_dialect_words,
    hard_failures,
    load_dialect_markers,
    load_fact_rules,
    load_rules,
    parse_answer,
    run_checks,
)
from answer_engine.settings import ROOT

RULES = load_rules(ROOT.parent / "Evals" / "rules.json")
TERMS = ["franchise", "prämie", "rechnung", "selbstbehalt", "spitalbeitrag"]


def answer(display, speech="Kurz.", behaviour="ANSWER", citations=(1,)):
    parsed, schema = parse_answer({"behaviour": behaviour, "display_text": display, "speech_text": speech,
                                   "citations": list(citations)})
    assert schema.ok, schema.detail
    return parsed


def ctx(**kw):
    base = dict(source_numbers=[1, 2], source_texts=["Franchise CHF 300, 10 % Selbstbehalt, höchstens CHF 700."])
    return CheckContext(**{**base, **kw})


def test_schema_rejects_missing_fields_and_unknown_behaviour():
    _, result = parse_answer({"behaviour": "SING", "display_text": "x"})
    assert not result.ok and "behaviour" in result.detail and "speech_text" in result.detail


def test_numbers_from_sources_calculator_and_user_pass():
    a = answer("Franchise CHF 300, dann 10 % bis CHF 700. Sie zahlen CHF 370 für die Rechnung von CHF 1000.")
    c = ctx(calculator=[{"customer": 370, "insurer": 630}], user_texts=["Rechnung 1000 Franken"])
    assert check_numbers(a, c).ok


def test_invented_number_is_a_hard_failure():
    a = answer("Die Franchise beträgt mindestens CHF 100.", speech="Mindestens 100 Franken.")
    result = check_numbers(a, ctx())
    assert not result.ok and "100" in result.detail and result.severity == "hard"


def test_small_counts_and_years_need_no_source():
    assert check_numbers(answer("In 2 Schritten, ab der 8. Woche, seit 2026."), ctx()).ok


def test_unknown_citations_are_removed_softly():
    a = answer("Fakt [1]. Erfunden [7].", citations=[1, 7])
    results = check_citations(a, ctx())
    assert not results[0].ok and results[0].severity == "soft"
    assert "[7]" not in a.display_text and a.citations == [1]


def test_missing_citation_is_flagged():
    a = answer("Ohne Quelle.", citations=[])
    assert any(r.name == "citations_present" and not r.ok for r in check_citations(a, ctx()))


@pytest.mark.parametrize("text", [
    "Ich empfehle Ihnen die Franchise von 2500.",
    "Nehmen Sie die Franchise 2500, das lohnt sich.",
    "Je vous recommande la franchise de 2500.",
    "Nehmen Sie 2 Tabletten.",
    "Ihre AHV-Nummer 756.1234.5678.97 ist notiert.",
])
def test_forbidden_patterns(text):
    assert not check_forbidden(answer(text), RULES).ok


def test_neutral_guidance_is_not_forbidden():
    a = answer("Ich kann Ihnen keine Franchise empfehlen. Vergleichen Sie auf priminfo.admin.ch.")
    assert check_forbidden(a, RULES).ok


def test_parity_speech_numbers_must_be_in_display():
    a = answer("Sie zahlen CHF 370.", speech="Sie zahlen 380 Franken.", behaviour="CALCULATE")
    result = check_parity(a, ctx(calculator=[{"customer": 370}]))
    assert not result.ok and "380" in result.detail and "370" in result.detail


def test_parity_ok():
    a = answer("Sie zahlen CHF 370 [1].", speech="Sie zahlen 370 Franken.", behaviour="CALCULATE")
    assert check_parity(a, ctx(calculator=[{"customer": 370}])).ok


def test_dialect_check():
    std = "Sie zahlen 370 Franken. Die Franchise ist nicht bezahlt."
    assert check_dialect(std, "Si zahle 370 Franke. D Franchise isch nit zahlt.", TERMS).ok
    assert "numbers" in check_dialect(std, "Si zahle 307 Franke. D Franchise isch nit zahlt.", TERMS).detail
    assert "terms" in check_dialect(std, "Si zahle 370 Franke. Dr Abzug isch nit zahlt.", TERMS).detail
    assert "negation" in check_dialect(std, "Si zahle 370 Franke. D Franchise isch zahlt.", TERMS).detail


def test_run_checks_soft_and_hard():
    a = answer("Sie zahlen CHF 999 [1].", speech="Sie zahlen 999 Franken.")
    failed = hard_failures(run_checks(a, ctx(), RULES))
    assert [r.name for r in failed] == ["numbers"]


FACTS = load_fact_rules(ROOT / "config" / "fact_rules.yaml")


@pytest.mark.parametrize(("lang", "text", "rule"), [
    ("fr", "Si vous gardez la franchise de CHF 300, vous payez moins de prime.", "franchise_direction"),
    ("de", "Mit der ordentlichen Franchise von 300 Franken zahlen Sie eine tiefere Prämie.", "franchise_direction"),
    ("it", "Con la franchigia di 300 franchi i premi sono più bassi.", "franchise_direction"),
    ("en", "With the lowest deductible you pay a lower premium.", "franchise_direction"),
    ("de", "Beim Selbstbehalt gibt es keine Obergrenze.", "no_cost_share_cap"),
    ("fr", "Il n'y a pas de plafond pour la quote-part.", "no_cost_share_cap"),
    ("de", "Mit einer höheren Franchise sinkt die Prämie.", None),
    ("fr", "Avec une franchise plus élevée, la prime est plus basse.", None),
    ("de", "Die Obergrenze von CHF 700 Selbstbehalt ist nicht erreicht.", None),
    ("de", "Für den Spitalbeitrag gibt es keine Obergrenze.", None),
])
def test_directional_fact_rules(lang, text, rule):
    assert fact_violation(text, lang, FACTS) == rule


def test_facts_check_is_hard_and_explains_the_rule():
    a = answer("Mit der Franchise von CHF 300 zahlen Sie weniger Prämie [1].", behaviour="GUIDE")
    result = check_facts(a, ctx(fact_rules=FACTS, language="de"))
    assert not result.ok and "LOWER premium" in result.detail


def test_only_marked_citations_are_kept_and_missing_markers_are_attached():
    a = answer("Die Franchise beträgt CHF 300 [1].", citations=(1, 2))
    check_citations(a, ctx())
    assert a.citations == [1]
    b = answer("Die Franchise beträgt CHF 300.", citations=(2,))
    results = check_citations(b, ctx())
    assert b.display_text.endswith("[2]") and b.citations == [2]
    assert any(r.name == "citations_attached" for r in results)


def test_foreign_dialect_words_are_flagged():
    avoid = {"nöd": "nid", "hät": "het"}
    assert foreign_dialect_words("Das isch nöd versicheret, d Kasse hät zahlt.", avoid) == ["nöd", "hät"]
    result = check_dialect_wording("Das isch nöd versicheret.", avoid)
    assert not result.ok and "'nöd' (say 'nid')" in result.detail and result.severity == "soft"
    assert check_dialect_wording("Das isch nid versicheret.", avoid).ok
    # wording is not meaning: the parity check does not look at it
    assert check_dialect("Das ist nicht versichert.", "Das isch nöd versicheret.", TERMS).ok


def test_protected_terms_may_take_their_dialect_spelling():
    terms = ["rechnung", "selbstbehalt", "franchise"]
    std = "Sammeln Sie die Originalrechnungen. Der Selbstbehalt kommt nach der Franchise."
    assert check_dialect(std, "Sammlet d Originalrächnige. Dr Sälbschtbehalt chunnt nach dr Franchise.", terms).ok
    assert check_dialect("Die Rechnung kommt.", "D Rechnig chunnt.", terms).ok
    assert "terms lost" in check_dialect("Die Rechnung kommt.", "Dr Zettel chunnt.", terms).detail


def test_standard_german_left_over_is_flagged_per_dialect():
    markers = load_dialect_markers(ROOT / "config" / "dialect_markers.yaml")
    be, bs = markers["gsw-BE"], markers["gsw-BS"]
    assert foreign_dialect_words("Sie zahlen zuerst die Franchise, das ist nicht viel.", be) == [
        "sie", "zahlen", "zuerst", "ist", "nicht"]
    assert be["sie"] == "Dir" and bs["sie"] == "Si" and be["nicht"] == "nid" and bs["nicht"] == "nit"
    assert check_dialect_wording("Dir zahlet zersch d Franchise vo 300 Franke. Das isch nid viu.", be).ok
    assert check_dialect_wording("Si zahle zerscht d Franchise vo 300 Franke. Das isch nit vyl.", bs).ok
