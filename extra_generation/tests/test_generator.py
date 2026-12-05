from __future__ import annotations

import copy

from apertus_client import UnavailableError
from conftest import FakeResponse, example

from extra_generation import VisualRequest

BILL = ("Bei einer Rechnung von CHF 1'000 und Franchise CHF 300 zahlen Sie CHF 370: CHF 300 Franchise und CHF 70 "
        "Selbstbehalt. Die CSS übernimmt CHF 630.")
SOURCE = {"title": "BAG: Kostenbeteiligung", "url": "https://www.bag.admin.ch/de/kostenbeteiligung"}


def donut(**changes):
    v = copy.deepcopy(example("bill-split.chart"))
    v.update(changes)
    return v


def test_a_valid_answer_is_returned_with_our_version_locale_and_sources(make_generator):
    model_json = donut(locale="gsw-BE", version=7, sources=[{"title": "invented", "url": "https://evil.example"}])
    gen, client = make_generator(model_json)
    result = gen.generate(VisualRequest(text=BILL, locale="gsw-BE", form="donut", sources=[SOURCE]))
    assert result.ok and result.reason is None and result.form == "donut"
    assert result.visual["locale"] == result.locale == "de-CH"
    assert result.visual["version"] == 1 and result.visual["sources"] == [SOURCE]
    assert len(result.trace.attempts) == 1 and result.trace.request_ids == ["req-1"]
    assert result.trace.prompt_version and result.trace.prompt_tokens == 100
    call = client.calls[0]
    assert call["json_mode"] is True and call["model"] == "apertus-v1-5-8b"


def test_a_rejected_answer_is_repaired_once_with_the_errors(make_generator):
    wrong = donut()
    wrong["chart"]["segments"][2]["value"] = 640  # not in the input
    gen, client = make_generator(wrong, donut())
    result = gen.generate(VisualRequest(text=BILL, form="donut"))
    assert result.ok and [len(a.errors) for a in result.trace.attempts] == [1, 0]
    repair = client.calls[1]["messages"]
    assert repair[-2]["role"] == "assistant" and '"value": 640' in repair[-2]["content"]
    assert repair[-1]["role"] == "user" and "$.chart.segments[2].value: 640 is not in the answer" in repair[-1][
        "content"]


def test_still_invalid_after_the_repair_gives_no_visual(make_generator):
    gen, client = make_generator("Hier ist Ihr Diagramm.", {"kind": "chart"})
    result = gen.generate(VisualRequest(text=BILL, form="donut"))
    assert not result.ok and result.visual is None and result.reason == "invalid"
    assert result.trace.attempts[0].errors[0].startswith("$: no JSON")
    assert any('missing "chart"' in e for e in result.errors)
    assert len(client.calls) == 2


def test_the_wrong_form_is_an_error(make_generator):
    gen, _ = make_generator(donut(), donut(), max_attempts=2)
    result = gen.generate(VisualRequest(text=BILL, form="bar"))
    assert result.reason == "invalid"
    assert '$.chart.type: must be "bar" (a bar chart was asked for)' in result.errors


def test_wrappers_and_fences_are_tolerated(make_generator):
    import json

    wrapped = "```json\n" + json.dumps({"visual": donut()}, ensure_ascii=False) + "\n```"
    gen, _ = make_generator(wrapped)
    assert gen.generate(VisualRequest(text=BILL, form="chart")).ok


def test_a_chart_without_numbers_is_refused_without_calling_apertus(make_generator):
    gen, client = make_generator()
    result = gen.generate(VisualRequest(text="Die Franchise ist der Betrag, den Sie zuerst selbst zahlen.",
                                        form="bar"))
    assert result.reason == "no_numbers" and client.calls == []


def test_not_configured_and_unavailable(make_generator):
    gen, client = make_generator(configured=False)
    assert gen.generate(VisualRequest(text=BILL)).reason == "not_configured" and client.calls == []
    gen, _ = make_generator(UnavailableError("timeout"))
    result = gen.generate(VisualRequest(text=BILL))
    assert result.reason == "llm_unavailable" and result.errors == ["timeout"]


def test_a_cut_off_answer_asks_for_a_shorter_one(make_generator):
    gen, _ = make_generator(FakeResponse('{"kind": "slides", "slides": [', truncated=True), max_attempts=1)
    result = gen.generate(VisualRequest(text=BILL, form="slides"))
    assert result.reason == "invalid" and any("cut off" in e for e in result.errors)


def test_grounding_off_accepts_any_number(make_generator):
    wrong = donut()
    wrong["chart"]["segments"][2]["value"] = 640
    gen, _ = make_generator(wrong, grounding="off")
    assert gen.generate(VisualRequest(text=BILL, form="donut")).ok


def test_slides_respect_max_slides(make_generator):
    deck = example("cost-sharing.slides")
    gen, _ = make_generator(deck, deck)
    result = gen.generate(VisualRequest(text=BILL, form="slides", max_slides=3))
    assert "$.slides: at most 3 slides were asked for, has 5" in result.errors


def test_a_sentence_copied_from_a_reference_example_is_an_error(make_generator):
    deck = example("doctor-bill.slides")  # the reference deck itself, for an answer about something else
    gen, _ = make_generator(deck, max_attempts=1, grounding="off")
    result = gen.generate(VisualRequest(text="Zuerst zahlen Sie die Franchise, danach 10 % Selbstbehalt.",
                                        form="slides"))
    copied = [e for e in result.errors if "copied from the reference example" in e]
    assert result.reason == "invalid" and "$.slides[3].bullets[1]: copied" in " ".join(copied)
    # the same sentence is fine when the answer itself says it
    gen, _ = make_generator(deck, max_attempts=1, grounding="off")
    answer = " ".join(b for s in deck["slides"] for b in s.get("bullets", []) + [t["text"] for t in s.get(
        "steps", [])] + [x for c in ("left", "right") if c in s for x in s[c]["points"]] + [s.get("subheading", ""),
        s.get("say", "")]) + " " + deck["title"] + " " + deck["alt"]
    assert gen.generate(VisualRequest(text=answer[:4000], form="slides")).ok


def test_copied_bullets_are_dropped_in_code_without_a_repair_round(make_generator):
    deck = example("doctor-bill.slides")
    copied = next(s for s in deck["slides"] if s["layout"] == "bullets" and len(s["bullets"]) > 1)
    own = "Zuerst zahlen Sie die Franchise selbst."
    copied["bullets"] = [own, *copied["bullets"]]
    gen, client = make_generator(deck, max_attempts=1, grounding="off")
    result = gen.generate(VisualRequest(text=f"{own} " + " ".join(
        t for s in deck["slides"] if s is not copied for t in s.get("bullets", []) + [x["text"] for x in s.get(
            "steps", [])] + [x for c in ("left", "right") if c in s for x in s[c]["points"]] + [s.get("subheading", ""),
            s.get("say", "")]) + f" {deck['title']} {deck['alt']}", form="slides"))
    assert result.ok and len(client.calls) == 1, result.errors
    kept = next(s for s in result.visual["slides"] if s["heading"] == copied["heading"])
    assert kept["bullets"] == [own] and result.trace.attempts[0].dropped
