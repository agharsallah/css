"""Visuals built in code from calculator data (templates.py): no model call, the same checks as a written visual."""

from __future__ import annotations

import pytest
from conftest import FakeReviewer, example

from extra_generation import VisualRequest
from extra_generation.grounding import allowed_numbers, grounding_errors
from extra_generation.templates import TEMPLATES, build, chf, load
from extra_generation.validate import validate_visual

TEXT = "Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630. Zuerst die Franchise von CHF 300, dann CHF 70."
SPLIT = {"bill": 1000, "franchise": 300, "franchise_part": 300, "co_payment": 70, "customer": 370, "insurer": 630}
WHAT_IF = {"bill": 2000, "by_franchise": [{"franchise": 2500, "customer": 2000, "insurer": 0},
                                          {"franchise": 300, "customer": 470, "insurer": 1530}]}
SOURCE = {"title": "BAG: Kostenbeteiligung", "url": "https://www.bag.admin.ch/de/kostenbeteiligung"}


def test_a_calculator_split_is_a_donut_with_no_model_call(make_generator):
    reviewer = FakeReviewer()
    gen, client = make_generator(reviewer=reviewer)
    result = gen.generate(VisualRequest(text=TEXT, form="donut", data=SPLIT, locale="gsw-BE", sources=[SOURCE]))
    assert result.ok and result.form == "donut" and client.calls == [] and reviewer.calls == []
    v = result.visual
    assert v["locale"] == "de-CH" and v["version"] == 1 and v["sources"] == [SOURCE]
    assert v["title"] == "Ihre Rechnung über CHF 1'000" and v["chart"]["center_label"] == "CHF 1'000"
    assert v["chart"]["segments"] == [{"label": "Franchise (Sie)", "value": 300},
                                      {"label": "Selbstbehalt (Sie)", "value": 70},
                                      {"label": "Krankenkasse", "value": 630}]
    assert v["takeaway"] == "Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630."
    assert "CHF 300 Franchise, CHF 70 Selbstbehalt" in v["alt"]
    assert result.trace.model == "template" and result.trace.review_model is None and result.review is None
    assert result.trace.prompt_version == "template-1" and len(result.trace.attempts) == 1


def test_it_works_without_an_apertus_key(make_generator):
    gen, _ = make_generator(configured=False)
    assert gen.generate(VisualRequest(text=TEXT, form="auto", data=SPLIT)).ok


def test_a_what_if_is_a_stacked_bar_sorted_by_franchise(make_generator):
    gen, client = make_generator()
    result = gen.generate(VisualRequest(text="Mit 300 zahlen Sie CHF 470, mit 2500 CHF 2'000.", form="bar",
                                        data=WHAT_IF, locale="fr-CH"))
    assert result.ok and result.form == "bar" and client.calls == []
    chart = result.visual["chart"]
    assert chart["categories"] == ["Franchise 300", "Franchise 2'500"] and chart["stacked"] is True
    assert chart["series"] == [{"name": "Vous payez", "values": [470, 2000]},
                               {"name": "Caisse-maladie", "values": [1530, 0]}]
    assert result.visual["takeaway"] == "Pour cette facture, vous payez entre CHF 470 et CHF 2'000."


@pytest.mark.parametrize("language", ["de", "fr", "it", "en"])
def test_every_language_is_valid_and_grounded(language):
    hospital = dict(SPLIT, bill=6000, franchise_part=300, co_payment=570, hospital_contribution=75, customer=945,
                    insurer=5055)
    for data, form in ((SPLIT, "donut"), (hospital, "donut"), (WHAT_IF, "bar")):
        request = VisualRequest(text="x", data=data, form=form)
        visual = build(request, language)
        visual.update(version=1, locale="de-CH")
        assert validate_visual(visual) == [], (language, form)
        assert grounding_errors(visual, allowed_numbers(request)) == [], (language, form)
    assert set(load(TEMPLATES)["donut"]) == set(load(TEMPLATES)["bar"]) == {"de", "fr", "it", "en"}


@pytest.mark.parametrize("data,form", [
    (dict(SPLIT, insurer=0, customer=1000, co_payment=700), "donut"),   # one side pays it all
    (dict(SPLIT, customer=371), "donut"),                               # the parts do not add up
    (dict(SPLIT, insurer=600), "donut"),                                # the shares do not make the bill
    ({k: v for k, v in SPLIT.items() if k != "co_payment"}, "donut"),   # not the calculator's shape
    (dict(SPLIT, bill="1000"), "donut"),                                # not a number
    (SPLIT, "slides"),                                                  # a deck was asked for
    (SPLIT, "bar"),                                                     # a bar was asked for, the data is a split
    ({"bill": 2000, "by_franchise": WHAT_IF["by_franchise"][:1]}, "bar"),  # one row is no comparison
    ({"bill": 2000, "by_franchise": [WHAT_IF["by_franchise"][0]] * 2}, "bar"),  # the same franchise twice
])
def test_anything_else_is_left_to_the_model(data, form):
    assert build(VisualRequest(text="x", data=data, form=form), "de") is None


def test_a_template_that_fails_its_checks_goes_to_the_model(make_generator):
    gen, client = make_generator(example("bill-split.chart"), example("bill-split.chart"))
    long_bill = dict(SPLIT, bill=10**60, customer=370, insurer=10**60 - 370)  # a title over 60 characters
    result = gen.generate(VisualRequest(text=TEXT, form="donut", data=long_bill))
    assert len(client.calls) >= 1 and result.trace.model == "apertus-v1-5-8b"


def test_templates_can_be_switched_off(make_generator):
    gen, client = make_generator(example("bill-split.chart"), templates=False)
    assert gen.generate(VisualRequest(text=TEXT, form="donut", data=SPLIT)).ok and len(client.calls) == 1


@pytest.mark.parametrize("value,text", [(1000, "CHF 1'000"), (70, "CHF 70"), (1234.5, "CHF 1'234.50"),
                                        (0.05, "CHF 0.05"), (1234567, "CHF 1'234'567")])
def test_chf(value, text):
    assert chf(value) == text
