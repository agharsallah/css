"""The Visual contract in Python: the same rules, paths and messages as web/src/validate.ts (the check the UI runs
before drawing) and schema/visual.schema.json. A visual this module accepts is drawn; one it rejects is not.

    errors = validate_visual(obj)          # [] or ["$.chart.series[0].values: needs one value per category (6)", ...]
    form_of(obj)                           # "bar" | "line" | "donut" | "slides" | None
    form_errors(obj, "donut", max_slides)  # the caller asked for a donut but got something else

The messages are fed back to Apertus in the repair round, so they say what to change, at which path.
"""

from __future__ import annotations

import re
from typing import Any

SHORT = 60
TEXT = 160
ALT = 400
SAY = 400
STAT_VALUE = 20
UNITS = ("CHF", "%", "none")

LIMITS = {"short": SHORT, "text": TEXT, "alt": ALT, "categories": 12, "series": 4, "segments": 5, "slides": 6}

_HTTPS = re.compile(r"^https://\S+$")


class _Checker:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def fail(self, path: str, msg: str) -> None:
        self.errors.append(f"{path}: {msg}")

    def obj(self, v: Any, path: str, required: list[str], allowed: list[str]) -> bool:
        if not isinstance(v, dict):
            self.fail(path, "must be an object")
            return False
        for k in required:
            if k not in v:
                self.fail(path, f'missing "{k}"')
        for k in v:
            if k not in allowed:
                self.fail(f"{path}.{k}", "unknown field")
        return True

    def text(self, v: Any, path: str, max_len: int, optional: bool = False) -> None:
        if v is None and optional:
            return
        if not isinstance(v, str) or not v.strip():
            self.fail(path, "must be a non-empty string")
        elif len(v) > max_len:
            self.fail(path, f"longer than {max_len} characters")

    def one_of(self, v: Any, path: str, options: tuple[Any, ...]) -> None:
        if v not in options or isinstance(v, bool):
            self.fail(path, "must be one of " + ", ".join(f'"{o}"' for o in options))

    def array(self, v: Any, path: str, lo: int, hi: int) -> bool:
        if not isinstance(v, list):
            self.fail(path, "must be an array")
            return False
        if not lo <= len(v) <= hi:
            self.fail(path, f"needs {lo} to {hi} items, has {len(v)}")
        return True

    def num(self, v: Any, path: str, minimum: float | None = None) -> None:
        if isinstance(v, bool) or not isinstance(v, int | float) or v != v or v in (float("inf"), float("-inf")):
            self.fail(path, "must be a number")
        elif minimum is not None and v < minimum:
            self.fail(path, f"must be at least {minimum:g}")


def _check_chart(c: _Checker, v: Any, path: str) -> None:
    kind = v.get("type") if isinstance(v, dict) else None
    if kind == "donut":
        if not c.obj(v, path, ["type", "unit", "segments"], ["type", "unit", "segments", "center_label"]):
            return
        c.one_of(v.get("unit"), f"{path}.unit", UNITS)
        c.text(v.get("center_label"), f"{path}.center_label", SHORT, True)
        if c.array(v.get("segments"), f"{path}.segments", 2, 5):
            for i, s in enumerate(v["segments"]):
                p = f"{path}.segments[{i}]"
                if not c.obj(s, p, ["label", "value"], ["label", "value"]):
                    continue
                c.text(s.get("label"), f"{p}.label", SHORT)
                c.num(s.get("value"), f"{p}.value", 0)
        return
    if kind not in ("bar", "line"):
        c.fail(f"{path}.type", 'must be "bar", "line" or "donut"')
        return
    allowed = ["type", "unit", "x_label", "y_label", "categories", "series", "highlight", "references"]
    if kind == "bar":
        allowed.append("stacked")
    if not c.obj(v, path, ["type", "unit", "categories", "series"], allowed):
        return
    c.one_of(v.get("unit"), f"{path}.unit", UNITS)
    c.text(v.get("x_label"), f"{path}.x_label", SHORT, True)
    c.text(v.get("y_label"), f"{path}.y_label", SHORT, True)
    if "stacked" in v and not isinstance(v["stacked"], bool):
        c.fail(f"{path}.stacked", "must be true or false")
    n = 0
    if c.array(v.get("categories"), f"{path}.categories", 2 if kind == "line" else 1, 12):
        n = len(v["categories"])
        for i, x in enumerate(v["categories"]):
            c.text(x, f"{path}.categories[{i}]", SHORT)
        if "highlight" in v and v["highlight"] not in v["categories"]:
            c.fail(f"{path}.highlight", "must be one of the categories")
    if c.array(v.get("series"), f"{path}.series", 1, 4):
        for i, s in enumerate(v["series"]):
            p = f"{path}.series[{i}]"
            if not c.obj(s, p, ["name", "values"], ["name", "values"]):
                continue
            c.text(s.get("name"), f"{p}.name", SHORT)
            if c.array(s.get("values"), f"{p}.values", 1, 12):
                if n and len(s["values"]) != n:
                    c.fail(f"{p}.values", f"needs one value per category ({n})")
                for j, x in enumerate(s["values"]):
                    c.num(x, f"{p}.values[{j}]")
    if "references" in v and c.array(v["references"], f"{path}.references", 0, 2):
        for i, r in enumerate(v["references"]):
            p = f"{path}.references[{i}]"
            if not c.obj(r, p, ["value", "label"], ["value", "label"]):
                continue
            c.num(r.get("value"), f"{p}.value")
            c.text(r.get("label"), f"{p}.label", SHORT)


_SLIDE_FIELDS: dict[str, tuple[list[str], list[str]]] = {
    "title": ([], ["subheading"]),
    "bullets": (["bullets"], []),
    "steps": (["steps"], []),
    "stat": (["value", "caption"], []),
    "compare": (["left", "right"], []),
    "chart": (["chart"], ["caption"]),
}


def _check_slide(c: _Checker, v: Any, path: str) -> None:
    layout = v.get("layout") if isinstance(v, dict) else None
    fields = _SLIDE_FIELDS.get(layout) if isinstance(layout, str) else None
    if fields is None:
        c.fail(f"{path}.layout", "must be one of " + ", ".join(_SLIDE_FIELDS))
        return
    required = ["layout", "heading", *fields[0]]
    if not c.obj(v, path, required, [*required, *fields[1], "say"]):
        return
    c.text(v.get("heading"), f"{path}.heading", SHORT)
    c.text(v.get("say"), f"{path}.say", SAY, True)
    c.text(v.get("subheading"), f"{path}.subheading", TEXT, True)
    c.text(v.get("caption"), f"{path}.caption", TEXT, layout != "stat")
    if layout == "stat":
        c.text(v.get("value"), f"{path}.value", STAT_VALUE)
    if layout == "bullets" and c.array(v.get("bullets"), f"{path}.bullets", 1, 5):
        for i, b in enumerate(v["bullets"]):
            c.text(b, f"{path}.bullets[{i}]", TEXT)
    if layout == "steps" and c.array(v.get("steps"), f"{path}.steps", 2, 4):
        for i, s in enumerate(v["steps"]):
            p = f"{path}.steps[{i}]"
            if not c.obj(s, p, ["title", "text"], ["title", "text"]):
                continue
            c.text(s.get("title"), f"{p}.title", SHORT)
            c.text(s.get("text"), f"{p}.text", TEXT)
    if layout == "compare":
        for side in ("left", "right"):
            col, p = v.get(side), f"{path}.{side}"
            if not c.obj(col, p, ["title", "points"], ["title", "points"]):
                continue
            c.text(col.get("title"), f"{p}.title", SHORT)
            if c.array(col.get("points"), f"{p}.points", 1, 4):
                for i, x in enumerate(col["points"]):
                    c.text(x, f"{p}.points[{i}]", TEXT)
    if layout == "chart":
        _check_chart(c, v.get("chart"), f"{path}.chart")


def validate_visual(v: Any) -> list[str]:
    """Every problem found (path: message), or [] when the UI will draw it."""
    c = _Checker()
    kind = v.get("kind") if isinstance(v, dict) else None
    common = ["kind", "version", "locale", "title", "alt", "sources"]
    required = ["kind", "version", "locale", "title", "alt"]
    if kind == "chart":
        if c.obj(v, "$", [*required, "chart"], [*common, "subtitle", "chart", "takeaway"]):
            c.text(v.get("subtitle"), "$.subtitle", TEXT, True)
            c.text(v.get("takeaway"), "$.takeaway", TEXT, True)
            _check_chart(c, v.get("chart"), "$.chart")
    elif kind == "slides":
        if c.obj(v, "$", [*required, "slides"], [*common, "slides"]) and c.array(v.get("slides"), "$.slides", 1, 6):
            for i, s in enumerate(v["slides"]):
                _check_slide(c, s, f"$.slides[{i}]")
    else:
        c.fail("$.kind", 'must be "chart" or "slides"')
    if isinstance(v, dict):
        if v.get("version") != 1 or isinstance(v.get("version"), bool):
            c.fail("$.version", "must be 1")
        c.text(v.get("locale"), "$.locale", 20)
        c.text(v.get("title"), "$.title", SHORT)
        c.text(v.get("alt"), "$.alt", ALT)
        if "sources" in v and c.array(v["sources"], "$.sources", 0, 3):
            for i, s in enumerate(v["sources"]):
                p = f"$.sources[{i}]"
                if not c.obj(s, p, ["title", "url"], ["title", "url"]):
                    continue
                c.text(s.get("title"), f"{p}.title", SHORT)
                url = s.get("url")
                if not isinstance(url, str) or not _HTTPS.match(url) or len(url) > 300:
                    c.fail(f"{p}.url", "must be an https:// link")
    return c.errors


def form_of(v: Any) -> str | None:
    """bar | line | donut | slides, from the JSON (None when it is neither)."""
    if not isinstance(v, dict):
        return None
    if v.get("kind") == "slides":
        return "slides"
    chart = v.get("chart")
    if v.get("kind") == "chart" and isinstance(chart, dict) and chart.get("type") in ("bar", "line", "donut"):
        return chart["type"]
    return None


def form_errors(v: Any, form: str, max_slides: int = 6) -> list[str]:
    """What does not match the request: the wrong kind or chart type, or more slides than asked for."""
    got = form_of(v)
    errors = []
    if form == "chart" and got not in (None, "bar", "line", "donut"):
        errors.append('$.kind: must be "chart" (a bar, line or donut chart was asked for)')
    elif form == "slides" and got not in (None, "slides"):
        errors.append('$.kind: must be "slides" (a slide deck was asked for)')
    elif form in ("bar", "line", "donut") and got is not None and got != form:
        errors.append(f'$.chart.type: must be "{form}" (a {form} chart was asked for)'
                      if got != "slides" else f'$.kind: must be "chart" with chart.type "{form}"')
    if got == "slides" and isinstance(v.get("slides"), list) and len(v["slides"]) > max_slides:
        errors.append(f"$.slides: at most {max_slides} slides were asked for, has {len(v['slides'])}")
    return errors
