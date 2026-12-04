"""The whole pipeline over in-memory fakes: expansion across languages, windows of unchunked pages, neighbours,
url_in_lang, filters and degradation."""

from __future__ import annotations

import pytest

from knowledge_api.domain.models import SearchRequest
from knowledge_api.domain.ports import StoreUnavailable


def search(container, **kw):
    return container.search.search(SearchRequest(**kw))


def test_hybrid_finds_insurance_passages_first(container):
    r = search(container, query="Unterschied Franchise Selbstbehalt", lang="de")
    assert r.results, r
    assert r.results[0].site in ("bag.admin.ch", "css.ch")
    assert r.results[0].content_id != "css_page:de/magazin/franchise-tipps"  # magazine demoted
    assert r.warnings == []
    assert r.total_chars == sum(len(p.text) for p in r.results)
    assert r.analysis and set(r.analysis.concepts) >= {"deductible", "copayment"}


def test_insurance_focus_off_keeps_magazine(container):
    focus = [p.content_id for p in search(container, query="Franchise Selbstbehalt Tipps", lang="de").results]
    neutral = [p.content_id for p in search(container, query="Franchise Selbstbehalt Tipps", lang="de",
                                            insurance_focus=False).results]
    mag = "css_page:de/magazin/franchise-tipps"
    assert neutral.index(mag) < (focus.index(mag) if mag in focus else 99)


def test_french_query_gets_french_url_for_german_chunk(container):
    r = search(container, query="Quelle est la quote-part ?", lang="fr")
    de_hits = [p for p in r.results if p.content_id == "page:premiums_de"]
    assert de_hits, [p.content_id for p in r.results]
    assert de_hits[0].url_in_lang == "https://www.bag.admin.ch/fr/assurance-maladie-primes-et-participation-aux-couts"
    assert de_hits[0].url != de_hits[0].url_in_lang


def test_unchunked_page_is_cut_to_its_best_window(container):
    r = search(container, query="Prämienausstände Kanton Forderungen", lang="de", mode="keyword")
    hit = next(p for p in r.results if p.content_id == "page:art64a")
    assert hit.source == "page" and hit.id.startswith("page:art64a#w")
    assert "Art. 64a" in hit.text


def test_exact_mode_finds_article_number(container):
    r = search(container, query="Art. 64a KVG", mode="exact")
    assert [p.content_id for p in r.results] == ["page:art64a"]
    assert r.results[0].signals.exact
    assert r.analysis.exact_terms


def test_neighbour_expansion_adds_adjacent_chunk_of_same_section(container):
    container.config.context.neighbour_min_chars = 200
    r = search(container, query="Franchise fester Betrag Kalenderjahr", lang="de", mode="semantic", top_k=1)
    p = r.results[0]
    assert p.id == "c-prem-1"
    assert p.signals.expanded == [2]  # same top-level section "Kostenbeteiligung"; ordinal 3 is "Prämien"
    assert "Selbstbehalt beträgt" in p.text
    r2 = search(container, query="Franchise fester Betrag Kalenderjahr", lang="de", mode="semantic", top_k=1,
                expand_context=False)
    assert r2.results[0].signals.expanded == []


def test_exclude_ids_skips_already_seen(container):
    first = search(container, query="Franchise Kalenderjahr", lang="de").results[0].id
    again = search(container, query="Franchise Kalenderjahr", lang="de", exclude_ids=[first]).results
    assert first not in [p.id for p in again]


def test_sites_filter(container):
    r = search(container, query="Franchise Selbstbehalt", lang="de", sites=["css.ch"])
    assert r.results and all(p.site == "css.ch" for p in r.results)


def test_budget_is_respected(container):
    r = search(container, query="Franchise Selbstbehalt Prämien", lang="de", max_chars=500, top_k=10)
    assert r.total_chars <= 500


def test_off_topic_question_returns_nothing(container):
    r = search(container, query="Rezept Tiramisu Mascarpone", lang="de")
    assert r.results == []


def test_vector_store_down_degrades_to_keyword(container, semantic):
    semantic.down = True
    r = search(container, query="Franchise Selbstbehalt", lang="de")
    assert r.results
    assert "vector store unavailable: keyword only" in r.warnings
    assert all(p.signals.semantic_rank is None for p in r.results)


def test_no_vector_store_configured(settings, config, store):
    from knowledge_api.application.container import build

    c = build(settings, config=config, store=store, load_models=False)
    r = c.search.search(SearchRequest(query="Franchise", lang="de"))
    assert r.results and "vector store not configured: keyword only" in r.warnings


def test_postgres_down_raises(container, store):
    store.down = True
    with pytest.raises(StoreUnavailable):
        search(container, query="Franchise", lang="de")


def test_rerank_reorders(settings, config, store, semantic, embedder):
    from knowledge_api.application.container import build

    from fakes import FakeReranker

    c = build(settings, config=config, store=store, semantic=semantic, embedder=embedder,
              reranker=FakeReranker("Prämienregion"), load_models=False)
    r = c.search.search(SearchRequest(query="Franchise Prämien Selbstbehalt", lang="de", rerank=True))
    assert "Prämienregion" in r.results[0].text
    assert r.results[0].signals.rerank is not None


def test_rerank_requested_but_not_loaded_warns(container):
    r = search(container, query="Franchise", lang="de", rerank=True)
    assert any("reranker" in w for w in r.warnings)
