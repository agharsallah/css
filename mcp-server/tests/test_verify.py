"""The live checker's own logic, offline."""

from css_mcp.verify import CaseResult, check_precision, figures, numbers


def test_numbers_read_swiss_and_international_formats():
    assert numbers("CHF 2'500, 2’500, 2 500, 1 000, 1 000 und 10 %") == {2500.0, 1000.0, 10.0}
    assert numbers("CHF 1,000 or 2.5 %") == {1000.0, 2.5}


def test_figures_skip_small_counts_and_years():
    assert figures("Ab der 13. Woche, 8 Wochen, im Jahr 2026: CHF 700") == {13.0, 700.0}


def answer(text, *sources):
    return {"answer": text, "language": "de",
            "sources": [{"n": i, "section": f"S{i}", "title": "T"} for i in range(1, len(sources) + 1)]}


def test_precision_flags_a_source_that_supports_nothing_and_bunched_markers():
    res = CaseResult(id="x", question="q", locale="de-CH")
    out = answer("Die Franchise beträgt CHF 300. Der Selbstbehalt beträgt zehn Prozent. Quelle: BAG [1, 2].", 1, 2)
    cited = [("Die ordentliche Franchise beträgt 300 Franken", "", "de"),
             ("Bonusversicherung erlaubt erhöhte Jahresfranchise", "", "de")]
    check_precision(out, cited, res)
    assert any(w.startswith("[2] seems to support nothing") for w in res.warnings)
    assert not any(w.startswith("[1]") for w in res.warnings)
    assert any("last sentence only" in w for w in res.warnings)
    assert any("'Source:' line" in w for w in res.warnings)
    assert res.ok  # heuristics warn, never fail


def test_precision_does_not_judge_overlap_across_languages():
    res = CaseResult(id="x", question="q", locale="en")
    out = {**answer("You pay the deductible first [1].", 1), "language": "en"}
    check_precision(out, [("Die Franchise zahlen Sie zuerst", "", "de")], res)
    assert res.warnings == []
