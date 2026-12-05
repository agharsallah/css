"""Numbers come from the input, never from the model.

Apertus writes the words and picks the form; every amount it draws must already be in what the caller sent: the
answer text, the question, or `data` (the calculator's output). A chart value, donut segment, reference line or
stat number that is not there makes the visual invalid, and the message says which one (the repair round sees it).

    allowed = allowed_numbers(request)         # {300.0, 70.0, 370.0, 630.0, 1000.0, 10.0, ...}
    grounding_errors(visual, allowed)          # ["$.chart.segments[2].value: 640 is not in the answer or DATA ..."]
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from .models import VisualRequest

# 1'000 · 1’000 · 1 000 (narrow no-break space) · 370 · 10.5 · 10,5
_NUMBER = re.compile(r"(?<![\w.,])(\d{1,3}(?:['’  ]\d{3})+|\d+)(?:[.,](\d+))?(?![\d'’])")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
_N = r"\d{1,3}(?:['’  ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
# an amount or a rate in a sentence: "CHF 1'000", "Fr. 70.–", "300 Franken", "10 %"; a bare number (a year, an age,
# "2 Folien") is left alone
_AMOUNT = re.compile(rf"(?:\b(?:CHF|Fr\.)\s*({_N}))"
                     rf"|(?:(?<![\w.,'’])(?<!\d )({_N})\s*(?:CHF\b|Fr\.|Franken\b|francs?\b|franchi\b|%))")
_CODES = ("kind", "locale", "layout", "type", "unit", "url", "sources")
TOLERANCE = 0.011  # rounding to the cent


def numbers_in_text(text: str) -> set[float]:
    out: set[float] = set()
    for whole, frac in _NUMBER.findall(text or ""):
        digits = re.sub(r"\D", "", whole)
        out.add(float(f"{digits}.{frac}" if frac else digits))
    return out


def numbers_in_data(data: Any) -> set[float]:
    """Every number in a JSON value; a rate between 0 and 1 also counts as a percentage (0.1 -> 10)."""
    out: set[float] = set()
    if isinstance(data, bool) or data is None:
        return out
    if isinstance(data, int | float):
        out.add(float(data))
        if 0 < data < 1:
            out.add(round(float(data) * 100, 6))
    elif isinstance(data, str):
        if not _DATE.match(data):  # "2026-02-10" is a date, not three amounts
            out |= numbers_in_text(data)
    elif isinstance(data, dict):
        for value in data.values():
            out |= numbers_in_data(value)
    elif isinstance(data, list):
        for value in data:
            out |= numbers_in_data(value)
    return out


def allowed_numbers(request: VisualRequest) -> set[float]:
    return {0.0} | numbers_in_text(request.text) | numbers_in_text(request.question or "") | numbers_in_data(
        request.data) | numbers_in_text(request.hint or "")


def count_numbers(request: VisualRequest) -> int:
    """How many different non-zero numbers the input holds (fewer than 2: nothing to chart)."""
    return len(allowed_numbers(request) - {0.0})


def amounts_in_text(text: str) -> set[float]:
    """The amounts and rates a sentence states ("CHF 1'000", "10 %"), not its bare numbers."""
    return {next(iter(numbers_in_text(a or b))) for a, b in _AMOUNT.findall(text or "") if numbers_in_text(a or b)}


def _strings(value: Any, path: str = "$") -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        for k, v in value.items():
            if k not in _CODES:
                yield from _strings(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _strings(v, f"{path}[{i}]")
    elif isinstance(value, str):
        yield path, value


def _chart_numbers(chart: Any, path: str) -> Iterator[tuple[str, Any]]:
    if not isinstance(chart, dict):
        return
    for i, s in enumerate(chart.get("series") or []):
        if isinstance(s, dict):
            for j, v in enumerate(s.get("values") or []):
                yield f"{path}.series[{i}].values[{j}]", v
    for i, s in enumerate(chart.get("segments") or []):
        if isinstance(s, dict):
            yield f"{path}.segments[{i}].value", s.get("value")
    for i, r in enumerate(chart.get("references") or []):
        if isinstance(r, dict):
            yield f"{path}.references[{i}].value", r.get("value")


def drawn_numbers(visual: Any) -> Iterator[tuple[str, float]]:
    """(path, number) for every amount the visual draws or states as a stat."""
    if not isinstance(visual, dict):
        return
    found = list(_chart_numbers(visual.get("chart"), "$.chart"))
    for i, slide in enumerate(visual.get("slides") or []):
        if not isinstance(slide, dict):
            continue
        found += _chart_numbers(slide.get("chart"), f"$.slides[{i}].chart")
        if slide.get("layout") == "stat" and isinstance(slide.get("value"), str):
            found += [(f"$.slides[{i}].value", n) for n in sorted(numbers_in_text(slide["value"]))]
    for path, text in _strings(visual):  # amounts written in a sentence: title, caption, bullet, takeaway, alt...
        if not path.endswith(".value") or "chart" in path:
            found += [(path, n) for n in sorted(amounts_in_text(text))]
    for path, v in found:
        if isinstance(v, int | float) and not isinstance(v, bool):
            yield path, float(v)


def listed(numbers: set[float]) -> str:
    """The allowed numbers for the prompt: "10, 300, 1000" (zero left out; empty: nothing to draw)."""
    return ", ".join(_fmt(n) for n in sorted(numbers - {0.0}))


def _fmt(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def grounding_errors(visual: Any, allowed: set[float]) -> list[str]:
    errors = []
    for path, v in drawn_numbers(visual):
        if not any(abs(v - a) <= TOLERANCE for a in allowed):
            errors.append(f"{path}: {_fmt(v)} is not in the answer or the DATA (use a number from the input, or "
                          "remove the slide, segment or category it belongs to)")
    return errors
