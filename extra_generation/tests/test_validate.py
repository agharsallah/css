"""validate.py says what web/src/validate.ts says, and agrees with schema/visual.schema.json."""

from __future__ import annotations

import copy
import json

import pytest
from conftest import EXAMPLES, ROOT, example
from jsonschema import Draft202012Validator

from extra_generation import form_errors, form_of, validate_visual

SCHEMA = Draft202012Validator(json.loads((ROOT / "schema" / "visual.schema.json").read_text(encoding="utf-8")))
NAMES = sorted(p.stem for p in EXAMPLES.glob("*.json"))


@pytest.mark.parametrize("name", NAMES)
def test_every_example_is_valid_for_both_checks(name):
    visual = example(name)
    assert validate_visual(visual) == []
    assert list(SCHEMA.iter_errors(visual)) == []


def _break(name, change):
    v = copy.deepcopy(example(name))
    change(v)
    return v


# (example, change, expected error, the JSON Schema can see it too)
BROKEN = [
    ("franchise-comparison.chart", lambda v: v["chart"]["series"][0]["values"].pop(),
     "$.chart.series[0].values: needs one value per category (6)", False),
    ("franchise-comparison.chart", lambda v: v["chart"].update(highlight="400"),
     "$.chart.highlight: must be one of the categories", False),
    ("franchise-comparison.chart", lambda v: v.update(colour="red"), "$.colour: unknown field", True),
    ("franchise-comparison.chart", lambda v: v["chart"]["series"][0]["values"].__setitem__(0, "300"),
     "$.chart.series[0].values[0]: must be a number", True),
    ("franchise-comparison.chart", lambda v: v["chart"]["series"][0]["values"].__setitem__(0, True),
     "$.chart.series[0].values[0]: must be a number", True),
    ("franchise-comparison.chart", lambda v: v.update(title="x" * 61), "$.title: longer than 60 characters", True),
    ("franchise-comparison.chart", lambda v: v["sources"][0].update(url="http://bag.admin.ch"),
     "$.sources[0].url: must be an https:// link", True),
    ("year-progress.chart", lambda v: v["chart"].update(stacked=True), "$.chart.stacked: unknown field", True),
    ("bill-split.chart", lambda v: v["chart"]["segments"].__delitem__(slice(1, None)),
     "$.chart.segments: needs 2 to 5 items, has 1", True),
    ("bill-split.chart", lambda v: v["chart"]["segments"][0].update(value=-1),
     "$.chart.segments[0].value: must be at least 0", True),
    ("bill-split.chart", lambda v: v.update(version=2), "$.version: must be 1", True),
    ("cost-sharing.slides", lambda v: v["slides"][0].update(layout="video"),
     "$.slides[0].layout: must be one of title, bullets, steps, stat, compare, chart", True),
    ("cost-sharing.slides", lambda v: v["slides"][2].update(value="CHF 370 und noch mehr Text"),
     "$.slides[2].value: longer than 20 characters", True),
    ("cost-sharing.slides", lambda v: v["slides"][1]["steps"].__delitem__(slice(1, None)),
     "$.slides[1].steps: needs 2 to 4 items, has 1", True),
    ("cost-sharing.slides", lambda v: v["slides"][4].pop("right"), '$.slides[4]: missing "right"', True),
    ("cost-sharing.slides", lambda v: v.update(takeaway="..."), "$.takeaway: unknown field", True),
]


@pytest.mark.parametrize(("name", "change", "message", "schema_sees_it"), BROKEN)
def test_broken_visuals_are_refused_with_a_precise_message(name, change, message, schema_sees_it):
    visual = _break(name, change)
    assert message in validate_visual(visual)
    if schema_sees_it:
        assert list(SCHEMA.iter_errors(visual)), "the JSON Schema should reject this too"


def test_not_an_object():
    assert validate_visual([]) == ['$.kind: must be "chart" or "slides"']
    assert validate_visual({"kind": "chart", "version": 1, "locale": "de-CH", "title": "t", "alt": "a",
                            "chart": []}) == ['$.chart.type: must be "bar", "line" or "donut"']


def test_form_of_and_form_errors():
    bar, slides = example("franchise-comparison.chart"), example("cost-sharing.slides")
    assert (form_of(bar), form_of(slides), form_of({})) == ("bar", "slides", None)
    assert form_errors(bar, "auto") == form_errors(bar, "chart") == form_errors(bar, "bar") == []
    assert form_errors(bar, "donut") == ['$.chart.type: must be "donut" (a donut chart was asked for)']
    assert form_errors(bar, "slides") == ['$.kind: must be "slides" (a slide deck was asked for)']
    assert form_errors(slides, "chart") == ['$.kind: must be "chart" (a bar, line or donut chart was asked for)']
    assert form_errors(slides, "line") == ['$.kind: must be "chart" with chart.type "line"']
    assert form_errors(slides, "slides", max_slides=3) == ["$.slides: at most 3 slides were asked for, has 5"]
