from __future__ import annotations

from conftest import example

from extra_generation import VisualRequest, allowed_numbers, grounding_errors
from extra_generation.grounding import count_numbers, listed, numbers_in_data, numbers_in_text


def test_numbers_in_swiss_texts():
    assert numbers_in_text("CHF 1'000, CHF 2’500.50 und 10 % (Kinder CHF 350)") == {1000, 2500.5, 10, 350}
    assert numbers_in_text("Franchise 300, 500 und 1000.") == {300, 500, 1000}
    assert numbers_in_text("1 000 Franken, 10,5 Prozent") == {1000, 10.5}
    assert numbers_in_text("keine Zahl") == set()


def test_numbers_in_data_include_rates_as_percent_and_skip_booleans_and_dates():
    data = {"rate": 0.1, "rows": [{"bill": 180, "label": "Rechnung 2", "date": "2026-02-10"}], "multimed": True}
    assert numbers_in_data(data) == {0.1, 10, 180, 2}


def test_listed_numbers_for_the_prompt():
    assert listed({0.0, 1000.0, 70.0, 10.5}) == "10.5, 70, 1000"
    assert listed({0.0}) == ""


def test_a_visual_with_numbers_from_the_input_is_grounded():
    request = VisualRequest(text="Sie zahlen CHF 370: CHF 300 Franchise und CHF 70 Selbstbehalt. Die CSS übernimmt "
                                 "CHF 630 von CHF 1'000.")
    assert grounding_errors(example("bill-split.chart"), allowed_numbers(request)) == []


def test_an_invented_number_is_named_with_its_path():
    request = VisualRequest(text="Sie zahlen CHF 370, die CSS übernimmt CHF 630 von CHF 1'000.",
                            data={"franchise": 300})
    errors = grounding_errors(example("bill-split.chart"), allowed_numbers(request))
    assert errors[0] == ("$.chart.segments[1].value: 70 is not in the answer or the DATA (use a number from the "
                         "input, or remove the slide, segment or category it belongs to)")
    assert [e.split(":")[0] for e in errors] == ["$.chart.segments[1].value", "$.alt"]  # alt: "... CHF 70 ..."


def test_slides_check_chart_slides_and_stat_values():
    deck = example("cost-sharing.slides")
    request = VisualRequest(text="Rechnung CHF 1'000, Franchise CHF 300: Sie zahlen CHF 300 und CHF 70.")
    errors = grounding_errors(deck, allowed_numbers(request))
    assert [e.split(":")[0] for e in errors] == [
        "$.slides[2].value", "$.slides[3].chart.segments[2].value",  # drawn
        "$.slides[1].steps[1].text", "$.slides[1].steps[2].text", "$.slides[1].steps[2].text",  # written: 10 %, ...
        "$.slides[3].caption", "$.slides[4].right.title"]


def test_count_numbers_ignores_zero():
    assert count_numbers(VisualRequest(text="Was ist eine Franchise?")) == 0
    assert count_numbers(VisualRequest(text="0 Franken", data=[300, 300, 500])) == 2


def test_amounts_written_in_any_text_are_grounded_too():
    from extra_generation.grounding import amounts_in_text

    assert amounts_in_text("Sie zahlen CHF 1'000, dann 10 % und Fr. 70.50 oder 300 Franken") == {1000, 10, 70.5, 300}
    assert amounts_in_text("Im Jahr 2026, ab 18 Jahren, 3 Folien") == set()  # bare numbers are not amounts
    deck = {"kind": "slides", "title": "Kosten", "takeaway": "Sie zahlen höchstens CHF 1'000.",
            "slides": [{"layout": "bullets", "heading": "10 % Selbstbehalt", "bullets": ["bis CHF 700 im Jahr"]}]}
    errors = grounding_errors(deck, {10.0, 700.0})
    assert errors == ["$.takeaway: 1000 is not in the answer or the DATA (use a number from the input, or remove the "
                      "slide, segment or category it belongs to)"]
