import json

import httpx
import pytest

from answer_engine.knowledge import HttpKnowledge, KnowledgeError, StaticKnowledge
from answer_engine.settings import ROOT


def kb(handler):
    return HttpKnowledge("http://kb.test", api_key="secret", http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_search_follows_the_contract_and_ignores_unknown_fields():
    seen = {}

    def handler(request):
        seen["body"], seen["key"], seen["path"] = json.loads(request.read()), request.headers.get("x-api-key"), \
            request.url.path
        return httpx.Response(200, json={"query": "q", "results": [{
            "id": "c1", "content_id": "page:1", "title": "T", "section": "A > B", "url": "https://x/de",
            "url_in_lang": "https://x/fr", "site": "bag.admin.ch", "publisher": "BAG", "kind": "page", "lang": "de",
            "text": "Franchise CHF 300", "score": 0.8, "new_field": {"x": 1}}], "warnings": ["keyword only"],
            "took_ms": 12, "another": True})

    result = kb(handler).search("Franchise", lang="fr", top_k=50, max_chars=100, exclude_ids=["c0"])
    assert seen["path"] == "/v1/search" and seen["key"] == "secret"
    assert seen["body"]["top_k"] == 15 and seen["body"]["max_chars"] == 500 and seen["body"]["lang"] == "fr"
    assert seen["body"]["exclude_ids"] == ["c0"] and seen["body"]["insurance_focus"] is True
    p = result.passages[0]
    assert (p.id, p.url_in_lang, p.score, p.section) == ("c1", "https://x/fr", 0.8, "A > B")
    assert result.warnings == ["keyword only"]


def test_empty_results_are_valid():
    assert kb(lambda r: httpx.Response(200, json={"results": []})).search("x").passages == []


@pytest.mark.parametrize("response", [httpx.Response(503, json={"title": "no store"}), httpx.ConnectError("down")])
def test_errors_raise_knowledge_error(response):
    def handler(request):
        if isinstance(response, Exception):
            raise response
        return response

    with pytest.raises(KnowledgeError):
        kb(handler).search("x")


def test_read_document():
    def handler(request):
        assert request.url.path == "/v1/documents/page:1" and request.url.params["section"] == "A"
        return httpx.Response(200, json={"content_id": "page:1", "title": "T", "url": "u", "text": "more",
                                         "truncated": True, "sections": ["A"]})

    doc = kb(handler).read_document("page:1", lang="de", section="A")
    assert doc.text == "more" and doc.truncated


def test_health_reports_down_instead_of_raising():
    assert \
        kb(lambda r: httpx.Response(500)).health()["status"] == "down"


def test_static_fact_sheet():
    static = StaticKnowledge(ROOT.parent / "Evals" / "facts.md", ROOT.parent / "Evals" / "sources.json")
    result = static.search("Spitalbeitrag pro Tag hospital contribution", top_k=5, max_chars=6000)
    assert result.passages and {p.publisher for p in static.passages} == {"BAG", "CSS"}
    assert any("CHF 15 per day" in p.text for p in result.passages)
    assert all(p.url.startswith(("https://www.bag.admin.ch", "https://www.css.ch")) for p in static.passages)


def test_read_document_quotes_content_ids_with_slashes_and_hashes():
    seen = []

    def handler(request):
        seen.append(request.url.raw_path.decode())
        return httpx.Response(200, json={"content_id": "x", "title": "T", "url": "u", "text": "t"})

    kb(handler).read_document("css/de/faq page#w2")
    assert seen[0].startswith("/v1/documents/css/de/faq%20page%23w2")


def test_citation_keeps_the_passage_page_when_the_url_is_a_translation():
    from answer_engine.evidence import Evidence
    from answer_engine.knowledge import Passage

    ev = Evidence()
    [n] = ev.add([Passage(id="c1", content_id="page:1", title="Prämien", section="Prämien > FAQ",
                          url="https://x/de/p", url_in_lang="https://x/en/p", text="t")])
    c = ev.citation(n)
    assert (c.url, c.passage_url, c.section) == ("https://x/en/p", "https://x/de/p", "Prämien > FAQ")
