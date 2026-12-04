"""Against the real corpus (SSH tunnel + .env) and the real embedding model: ``uv run pytest -m live``."""

from __future__ import annotations

import pytest

from knowledge_api.domain.models import SearchRequest

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def live():
    from knowledge_api.application.container import build
    from knowledge_api.settings import Settings

    s = Settings()
    if not s.database_url:
        pytest.skip("KNOWLEDGE_DATABASE_URL not set")
    c = build(s, stats_in_background=False)
    yield c
    c.close()


@pytest.mark.parametrize("query,lang,expect", [
    ("Was ist der Unterschied zwischen Franchise und Selbstbehalt?", "de", "kostenbeteiligung"),
    ("Comment changer de franchise?", "fr", "franchise"),
    ("Quanto costa la franchigia minima?", "it", "franchi"),
    ("Zahlt die Grundversicherung Physiotherapie?", "de", "grundversicherung"),
])
def test_sensible_top_results(live, query, lang, expect):
    r = live.search.search(SearchRequest(query=query, lang=lang))
    assert not r.warnings, r.warnings
    assert r.results
    top = " ".join((p.title + " " + p.url + " " + p.text).lower() for p in r.results[:3])
    assert expect in top


def test_article_number_is_found_exactly(live):
    r = live.search.search(SearchRequest(query="Art. 64a KVG"))
    assert any(p.signals.exact for p in r.results)


def test_off_topic_is_empty(live):
    assert live.search.search(SearchRequest(query="Rezept für Tiramisu", lang="de")).results == []


def test_read_document(live):
    r = live.search.search(SearchRequest(query="Prämienverbilligung", lang="de", top_k=1))
    doc = live.documents.read(r.results[0].content_id, lang="fr")
    assert doc.text and doc.sections is not None
