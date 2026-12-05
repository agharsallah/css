"""Curated cantonal and international sources (corpus/supplements): region detection, retrieval, merge."""

from __future__ import annotations

import pytest

from knowledge_api.domain.models import SearchRequest
from knowledge_api.domain.supplements import SupplementIndex, regions_in
from knowledge_api.settings import PROJECT_ROOT

INDEX = SupplementIndex.load(PROJECT_ROOT / "corpus" / "supplements")


@pytest.mark.parametrize(("query", "regions"), [
    ("Wo beantrage ich Prämienverbilligung im Kanton Zug?", {"ZG"}),
    ("Prämienverbilligung im Kanton ZH", {"ZH"}),
    ("Comment obtenir un subside dans le canton de Vaud ?", {"VD"}),
    ("Wie funktionieren Zuzahlungen in Deutschland?", {"DEU"}),
    ("Comment fonctionne la franchise en France ?", {"FRA"}),
    ("Come funziona il ticket sanitario in Italia?", {"ITA"}),
    ("Ich bin Grenzgänger, wer verbilligt meine Prämie?", {"EU"}),
    ("Kann ich die Franchise auf Französisch erklärt bekommen?", set()),  # a language, not France
    ("Are you an AI?", set()),  # not Appenzell Innerrhoden
    ("Was ist die Franchise?", set()),
])
def test_regions_in(query, regions):
    assert regions_in(query) == regions


def test_every_supplement_has_an_official_url_and_a_date():
    assert len({c.doc_id for c in INDEX.chunks}) >= 15
    for c in INDEX.chunks:
        assert c.url.startswith("https://") and c.fetched and c.publisher and c.lang in ("de", "fr", "it")


@pytest.mark.parametrize(("query", "doc"), [
    ("Wo beantrage ich Prämienverbilligung im Kanton Zug?", "supp:ahv-iv-kantonale-stellen-pv-de"),
    ("Comment obtenir un subside pour mes primes dans le canton de Vaud ?", "supp:vd-subside-fr"),
    ("Wie funktionieren Zuzahlungen in Deutschland?", "supp:de-gesund-bund-zuzahlungen"),
    ("Comment fonctionne la franchise en France ?", "supp:fr-service-public-ticket-moderateur"),
    ("Come funziona il ticket sanitario in Italia?", "supp:it-lombardia-ticket-esenzioni"),
    ("Ich bin Grenzgänger, wer verbilligt meine Prämie?", "supp:bag-praemienverbilligung-eu-efta-de"),
])
def test_a_named_region_finds_its_page(query, doc):
    hits = INDEX.search(query)
    assert hits and hits[0].chunk.doc_id == doc and hits[0].region_match


def test_the_canton_entry_of_the_national_list():
    hit = INDEX.search("Wo beantrage ich Prämienverbilligung im Kanton Zug?")[0]
    assert hit.chunk.region == "ZG" and "Zug" in hit.chunk.text


def test_another_canton_is_never_returned():
    for h in INDEX.search("Wie hoch ist die Prämienverbilligung im Kanton Zürich?", limit=5):
        assert h.chunk.region in ("ZH", "CH", "ALL")


def test_a_general_question_gets_no_cantonal_page():
    assert all(h.chunk.region in ("CH", "ALL") for h in INDEX.search("Was ist die Franchise?", limit=5))


def test_search_puts_a_named_region_first_and_keeps_the_budget(container):
    r = container.search.search(SearchRequest(query="Wie funktionieren Zuzahlungen in Deutschland?", lang="de",
                                              top_k=3, max_chars=3000))
    assert r.results[0].source == "supplement" and r.results[0].site == "gesund.bund.de"
    assert r.results[0].publisher.startswith("gesund.bund.de") and r.results[0].updated_at is not None
    assert len(r.results) <= 3 and r.total_chars == sum(len(p.text) for p in r.results) <= 3000


def test_restricting_sites_leaves_supplements_out(container):
    r = container.search.search(SearchRequest(query="Zuzahlungen in Deutschland", lang="de", sites=["bag.admin.ch"]))
    assert all(p.source != "supplement" for p in r.results)
