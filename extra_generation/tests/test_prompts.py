"""The prompt files render for every form, carry the right sections, and never leak an example's sources."""

from __future__ import annotations

import json

import pytest

from extra_generation import PromptLibrary, Settings, VisualGenerator, VisualRequest

FORMS = ["auto", "chart", "slides", "bar", "line", "donut"]


@pytest.fixture(scope="module")
def generator():
    return VisualGenerator(client=None, settings=Settings())  # type: ignore[arg-type]


@pytest.mark.parametrize("form", FORMS)
def test_every_form_renders_completely(generator, form):
    messages, version = generator.messages(VisualRequest(text="Sie zahlen CHF 370.", form=form, data={"a": 1}))
    system_text, user_text = messages[0]["content"], messages[1]["content"]
    assert messages[0]["role"] == "system" and messages[1]["role"] == "user"
    assert "{{" not in system_text and "{%" not in system_text and "{{" not in user_text
    assert version.startswith(PromptLibrary.load().version + "+")
    assert "Numbers come only from the input" in system_text
    assert "https://" not in system_text, "the examples' sources must not reach the model"


def test_a_specific_form_gets_only_its_section(generator):
    system_text = generator.messages(VisualRequest(text="CHF 300 und CHF 70", form="donut"))[0][0]["content"]
    assert "Form: donut chart" in system_text
    assert "Form: bar chart" not in system_text and "Form: slides" not in system_text
    assert "Choosing the form" not in system_text
    assert '"type": "donut"' in system_text  # the reference example


def test_auto_explains_the_choice_and_offers_slides(generator):
    system_text = generator.messages(VisualRequest(text="x", form="auto"))[0][0]["content"]
    for section in ("Choosing the form", "Form: bar chart", "Form: line chart", "Form: donut chart", "Form: slides"):
        assert section in system_text
    assert "make `slides`" in system_text


def test_language_and_locale_follow_css_config(generator):
    messages, _ = generator.messages(VisualRequest(text="x", locale="Bern", form="slides", max_slides=3))
    system_text, user_text = messages[0]["content"], messages[1]["content"]
    assert '"locale": "de-CH"' in system_text and "Swiss Standard German" in system_text
    assert "1-3 slides" in system_text and "at most 3 slides" in user_text
    fr = generator.messages(VisualRequest(text="x", locale="fr-CH"))[0][0]["content"]
    assert "French" in fr and "(vous)" in fr


def test_the_user_message_carries_question_answer_data_and_hint(generator):
    request = VisualRequest(text="Sie zahlen CHF 370.", question="Was zahle ich?", data={"customer": 370},
                            hint="Aufteilung der Rechnung", form="donut")
    user_text = generator.messages(request)[0][1]["content"]
    assert "QUESTION" in user_text and "Was zahle ich?" in user_text
    assert "ANSWER" in user_text and "Sie zahlen CHF 370." in user_text
    assert json.dumps({"customer": 370}, indent=1) in user_text
    assert "Aufteilung der Rechnung" in user_text and 'a donut chart ("kind": "chart"' in user_text
    assert "and no others: 370\n" in user_text
    bare = generator.messages(VisualRequest(text="x"))[0][1]["content"]
    assert "DATA: none" in bare and "NUMBERS you may draw: none. Make no chart" in bare


def test_slides_reference_has_amounts_only_when_the_caller_sends_data(generator):
    without = generator.messages(VisualRequest(text="x", form="slides"))[0][0]["content"]
    assert "Tiers garant" in without and '"layout": "stat"' not in without
    with_data = generator.messages(VisualRequest(text="x", form="slides", data={"bill": 1000}))[0][0]["content"]
    assert '"layout": "stat"' in with_data and "Tiers garant" not in with_data


def test_repair_lists_the_errors():
    lib = PromptLibrary.load()
    text = lib.repair(["$.chart.highlight: must be one of the categories"], has_data=True, form="bar")
    assert "- $.chart.highlight: must be one of the categories" in text and "DATA" in text
    assert "send a `slides` visual instead" not in text
    assert "send a `slides` visual instead" in lib.repair(["x"], has_data=False, form="auto")
