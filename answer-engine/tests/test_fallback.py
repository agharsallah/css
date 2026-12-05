"""retrieval.fallback=static: knowledge-api first, the fact sheet when it is unavailable, and the trace says which.
Offline: knowledge-api is an httpx MockTransport, the fact sheet is the real Evals/facts.md."""

import httpx
import pytest
from conftest import FakeGateway, composed, understood

from answer_engine.engine import make_knowledge
from answer_engine.knowledge import FallbackKnowledge, HttpKnowledge, KnowledgeError, StaticKnowledge
from answer_engine.models import AnswerRequest
from answer_engine.settings import ROOT, Settings, load_settings

HIT = {"id": "c1", "content_id": "page:1", "title": "Franchise", "url": "https://www.bag.admin.ch/de/franchise",
       "site": "bag.admin.ch", "publisher": "BAG", "kind": "page", "lang": "de",
       "text": "Die ordentliche Franchise beträgt CHF 300 pro Jahr.", "score": 0.9}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def static() -> StaticKnowledge:
    return StaticKnowledge(ROOT.parent / "Evals" / "facts.md", ROOT.parent / "Evals" / "sources.json")


def http_kb(outcome, calls: list):
    """knowledge-api answering `outcome`: an httpx.Response or an exception to raise."""

    def handler(request):
        calls.append(request.url.path)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return HttpKnowledge("https://kb.test", api_key="k", http=httpx.Client(transport=httpx.MockTransport(handler)))


def fallback_kb(outcome, calls: list, clock: Clock | None = None, cooldown: float = 30) -> FallbackKnowledge:
    return FallbackKnowledge(http_kb(outcome, calls), static(), cooldown_s=cooldown, clock=clock or Clock())


# ---------- which source answers ----------


def test_reachable_knowledge_api_answers():
    calls = []
    result = fallback_kb(httpx.Response(200, json={"results": [HIT]}), calls).search("Franchise", lang="de")
    assert calls == ["/v1/search"]
    assert result.source == "knowledge-api" and result.fallback_reason is None
    assert [p.id for p in result.passages] == ["c1"]
    assert result.source_note() == {"source": "knowledge-api"}


@pytest.mark.parametrize(("outcome", "reason"), [
    (httpx.ConnectError("connection refused"), "unreachable"),
    (httpx.ReadTimeout("too slow"), "timeout"),
    (httpx.ConnectTimeout("no route"), "timeout"),
    (httpx.Response(401, json={"title": "Unauthorized"}), "http_401"),
    (httpx.Response(503, json={"title": "Knowledge store unavailable"}), "http_503"),
    (httpx.Response(502, text="<html>Bad Gateway</html>"), "http_502"),
    (httpx.Response(200, text="<html>captive portal</html>"), "bad_response"),
])
def test_unavailable_knowledge_api_falls_back_to_the_fact_sheet(outcome, reason):
    calls = []
    result = fallback_kb(outcome, calls).search("Franchise Selbstbehalt", lang="de")
    assert calls == ["/v1/search"]
    assert result.source == "static-fallback" and result.fallback_reason == reason
    assert result.passages and all(p.id.startswith("static:") for p in result.passages)
    assert result.passages[0].url.startswith("https://")  # the fact sheet's passages are citable too
    assert result.source_note() == {"source": "static-fallback", "fallback_reason": reason}


@pytest.mark.parametrize("status", [400, 404, 422])
def test_a_rejected_request_is_not_an_outage(status):
    with pytest.raises(KnowledgeError) as err:
        fallback_kb(httpx.Response(status, json={"title": "Invalid request"}), []).search("x")
    assert err.value.reason == f"http_{status}" and not err.value.unavailable


def test_cooldown_skips_a_dead_endpoint_then_retries_it():
    calls, clock = [], Clock()
    kb = fallback_kb(httpx.ConnectError("down"), calls, clock, cooldown=30)
    assert kb.search("Franchise").fallback_reason == "unreachable"
    clock.now += 10
    second = kb.search("Franchise")
    assert calls == ["/v1/search"]  # not called again during the cooldown
    assert second.source == "static-fallback" and second.fallback_reason == "cooldown after unreachable"
    assert kb.health()["status"] == "degraded" and kb.health()["backend"] == "static-fallback"
    assert calls == ["/v1/search"]  # health during the cooldown does not wait for a timeout either
    clock.now += 25
    kb.search("Franchise")
    assert calls == ["/v1/search", "/v1/search"]  # cooldown over: knowledge-api is tried again


def test_both_empty_fails_closed():
    everything = [p.id for p in static().passages]
    with pytest.raises(KnowledgeError, match="fact sheet has nothing"):
        fallback_kb(httpx.ConnectError("down"), []).search("Franchise", exclude_ids=everything)


def test_read_document_of_a_fact_sheet_passage_never_calls_knowledge_api():
    calls = []
    kb = fallback_kb(httpx.ConnectError("down"), calls)
    passage = kb.search("Franchise").passages[0]
    doc = kb.read_document(passage.content_id)
    assert doc.text and calls == ["/v1/search"]


def test_read_document_marks_knowledge_api_down():
    calls = []
    kb = fallback_kb(httpx.Response(503, json={}), calls)
    with pytest.raises(KnowledgeError):
        kb.read_document("page:1")
    assert kb.search("Franchise").fallback_reason == "cooldown after http_503"
    assert calls == ["/v1/documents/page:1"]


# ---------- settings ----------


def test_fallback_is_on_by_default_and_can_be_turned_off(monkeypatch):
    s = Settings()
    s.retrieval.backend = "http"
    assert s.retrieval.fallback == "static"
    assert isinstance(make_knowledge(s), FallbackKnowledge)
    monkeypatch.setenv("ANSWER_ENGINE_RETRIEVAL__FALLBACK", "off")
    monkeypatch.setenv("ANSWER_ENGINE_RETRIEVAL__FALLBACK_COOLDOWN_SECONDS", "5")
    s = load_settings()
    s.retrieval.backend = "http"
    assert s.retrieval.fallback == "off" and s.retrieval.fallback_cooldown_seconds == 5
    assert isinstance(make_knowledge(s), HttpKnowledge)


# ---------- the trace of a turn ----------


def ask(engine):
    return engine.answer(AnswerRequest(text="Wie hoch ist die Franchise?", locale="de-CH"))


def retrieve_step(result):
    return next(s for s in result.trace.steps if s.name == "retrieve")


def test_trace_names_knowledge_api_when_it_answers(make_engine):
    gw = FakeGateway(understand=understood("ANSWER"),
                     compose=composed("Die ordentliche Franchise beträgt CHF 300 pro Jahr [1].",
                                      "Die ordentliche Franchise beträgt 300 Franken pro Jahr."))
    kb = fallback_kb(httpx.Response(200, json={"results": [HIT]}), [])
    result = ask(make_engine(gw, kb))
    assert result.behaviour == "ANSWER" and result.citations[0].url == HIT["url"]
    detail = retrieve_step(result).detail
    assert detail["source"] == "knowledge-api" and "fallback_reason" not in detail


@pytest.mark.parametrize(("outcome", "reason"), [
    (httpx.ConnectError("down"), "unreachable"),
    (httpx.Response(401, json={"title": "Unauthorized"}), "http_401"),
    (httpx.ReadTimeout("slow"), "timeout"),
])
def test_trace_names_the_fact_sheet_and_why_after_a_fallback(make_engine, outcome, reason):
    gw = FakeGateway(understand=understood("ANSWER"),
                     compose=composed("Die ordentliche Franchise beträgt CHF 300 pro Kalenderjahr [1].",
                                      "Die ordentliche Franchise beträgt 300 Franken pro Jahr."))
    result = ask(make_engine(gw, fallback_kb(outcome, [])))
    step = retrieve_step(result)
    assert step.ok and step.detail["source"] == "static-fallback" and step.detail["fallback_reason"] == reason
    assert result.behaviour == "ANSWER" and not result.fallback
    assert result.citations and result.citations[0].id.startswith("static:")


def test_fallback_off_fails_closed(make_engine):
    gw = FakeGateway(understand=understood("ANSWER"), compose=composed("CHF 300 [1].", "300 Franken."))
    result = ask(make_engine(gw, http_kb(httpx.ConnectError("down"), [])))
    assert result.fallback and result.trace.fail_reason == "KnowledgeError"
