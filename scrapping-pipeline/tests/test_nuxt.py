"""The devalue decoder behind ``__NUXT_DATA__``: hand-built payloads for each rule, then the real page."""

from __future__ import annotations

import json
import math

import pytest

from bag_corpus.infrastructure.nuxt import NuxtPayloadError, decode, extract_payload, find_documents

from fakes import FIXTURES


def html_with(flat: list) -> str:
    return (f'<html><body><div id="__nuxt"></div><script type="application/json" data-ssr="true" '
            f'id="__NUXT_DATA__">{json.dumps(flat)}</script></body></html>')


def test_object_values_are_indexes_into_the_flat_array() -> None:
    assert decode([{"title": 1, "count": 2}, "Chikungunya", 3]) == {"title": "Chikungunya", "count": 3}


def test_arrays_hold_indexes_too() -> None:
    assert decode([[1, 2], "a", {"b": 3}, True]) == ["a", {"b": True}]


@pytest.mark.parametrize("wrapper", ["Reactive", "ShallowReactive", "Ref", "ShallowRef", "EmptyRef"])
def test_vue_wrappers_are_transparent(wrapper: str) -> None:
    assert decode([{"data": 1}, [wrapper, 2], {"k": 3}, "v"]) == {"data": {"k": "v"}}


def test_a_value_referenced_twice_decodes_to_the_same_object() -> None:
    result = decode([{"a": 1, "b": 1}, {"x": 2}, "y"])

    assert result["a"] == {"x": "y"}
    assert result["a"] is result["b"]


def test_a_cycle_decodes_without_recursing_forever() -> None:
    result = decode([{"name": 1, "self": 0}, "loop"])

    assert result["self"] is result


def test_negative_indexes_are_sentinels() -> None:
    result = decode([{"undef": -1, "hole": -2, "nan": -3, "inf": -4, "ninf": -5, "nzero": -6}])

    assert result["undef"] is None and result["hole"] is None
    assert math.isnan(result["nan"])
    assert result["inf"] == math.inf and result["ninf"] == -math.inf
    assert result["nzero"] == 0 and math.copysign(1, result["nzero"]) == -1


def test_date_set_and_map_are_unwrapped() -> None:
    flat = [{"when": 1, "tags": 2, "lookup": 5}, ["Date", "2026-12-03T14:30:01.476Z"], ["Set", 3, 4], "a", "b",
            ["Map", 3, 4]]

    assert decode(flat) == {"when": "2026-12-03T14:30:01.476Z", "tags": ["a", "b"], "lookup": {"a": "b"}}


@pytest.mark.parametrize("flat", [[], {"not": "a list"}])
def test_payload_must_be_a_non_empty_array(flat) -> None:  # noqa: ANN001
    with pytest.raises(NuxtPayloadError):
        decode(flat)


def test_extract_payload_reads_the_script_tag() -> None:
    assert extract_payload(html_with([{"path": 1}, "/de/x"])) == {"path": "/de/x"}


def test_extract_payload_without_script_raises() -> None:
    with pytest.raises(NuxtPayloadError, match="no __NUXT_DATA__"):
        extract_payload("<html><body>search page</body></html>")


def test_extract_payload_with_broken_json_raises() -> None:
    with pytest.raises(NuxtPayloadError, match="not JSON"):
        extract_payload('<script id="__NUXT_DATA__">[{"a": 1</script>')


def test_find_documents_returns_dicts_with_metadata_and_component_content() -> None:
    doc = {"metadata": {"slug": "x"}, "content": [{"identifier": "p", "properties": {"text": "hi"}}]}
    not_a_doc = {"metadata": {"slug": "y"}, "content": ["plain", "strings"]}
    payload = {"data": {"a": not_a_doc, "b": [doc, doc]}}

    assert find_documents(payload) == [doc]


@pytest.fixture(scope="module")
def press_release_payload():  # noqa: ANN201
    return extract_payload((FIXTURES / "nsb_detail_rFWhOgtWd5lS.html").read_text(encoding="utf-8"))


def test_real_press_release_page_decodes_to_its_document(press_release_payload) -> None:  # noqa: ANN001
    document = press_release_payload["data"]["document_group_nnsb_rFWhOgtWd5lS"]["document"]

    assert document["metadata"]["title"] == (
        "Internationale Studie: Schweizer Bevölkerung beurteilt die Gesundheitsversorgung mehrheitlich positiv")
    assert document["metadata"]["publishDate"] == "2026-12-03T14:30:01.476Z"
    assert {t["lang"] for t in document["metadata"]["translationPages"]} == {"en", "fr", "it"}
    assert all("identifier" in c for c in document["content"])


def test_real_press_release_page_has_exactly_one_document(press_release_payload) -> None:  # noqa: ANN001
    docs = find_documents(press_release_payload)

    assert [d["metadata"]["title"][:22] for d in docs] == ["Internationale Studie:"]
