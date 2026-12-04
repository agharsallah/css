from __future__ import annotations

from datetime import datetime

import pytest

from knowledge_api.application.container import build
from knowledge_api.domain.lexicon import Lexicon
from knowledge_api.settings import PROJECT_ROOT, KnowledgeConfig, Settings

from fakes import FakeSemantic, FakeStore, RecordingEmbedder, chunk, page

PREMIUMS_MD = """# Krankenversicherung: Prämien und Kostenbeteiligung

Einleitung zur Krankenversicherung.

## Kostenbeteiligung

### Franchise

Die Franchise ist ein fester Betrag pro Kalenderjahr. Erwachsene zahlen mindestens CHF 300.

### Selbstbehalt

Der Selbstbehalt beträgt 10 Prozent der Kosten über der Franchise, höchstens CHF 700 pro Jahr.

## Prämien

Die Prämien unterscheiden sich nach Kanton und Prämienregion.

""" + "Weitere Informationen zu den Prämien finden Sie bei Priminfo. " * 12 + "\n"

FR_MD = """# Assurance-maladie : primes et participation aux coûts

## Participation aux coûts

La franchise est un montant fixe par année civile. La quote-part est de 10 %.
"""


@pytest.fixture
def config() -> KnowledgeConfig:
    return KnowledgeConfig.from_file(PROJECT_ROOT / "config" / "knowledge.yaml")


@pytest.fixture
def lexicon(config) -> Lexicon:
    return Lexicon.from_file(config.lexicon_path())


@pytest.fixture
def store() -> FakeStore:
    pages = [
        page("page:premiums_de", title="Krankenversicherung: Prämien und Kostenbeteiligung", markdown=PREMIUMS_MD,
             group="g-premiums", url="https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung"),
        page("page:premiums_fr", lang="fr", title="Assurance-maladie : primes et participation aux coûts",
             markdown=FR_MD, group="g-premiums",
             url="https://www.bag.admin.ch/fr/assurance-maladie-primes-et-participation-aux-couts"),
        page("page:art64a", title="Krankenversicherung: Prämienausstände", group="g-arrears",
             markdown="# Prämienausstände\n\nNach Art. 64a KVG übernimmt der Kanton 85 Prozent der Forderungen."),
        page("css_page:de/magazin/franchise-tipps", site="css.ch", content_type="health",
             title="Gesundheitsmagazin: Franchise und Gesundheit", group="g-mag",
             markdown="# Magazin\n\nFranchise Selbstbehalt Tipps für Ihre Gesundheit und Fitness."),
        page("css_page:de/kostenbeteiligung", site="css.ch", content_type="insurance",
             title="Kostenbeteiligung: Das zahlen Sie", group="g-css-copay",
             markdown="# Kostenbeteiligung\n\nFranchise und Selbstbehalt bei der CSS.",
             updated_at=datetime(2026, 11, 1)),
    ]
    chunks = [
        chunk("c-prem-0", "page:premiums_de", 0, "Einleitung zur Krankenversicherung und den Prämien.",
              title=pages[0]["title"], heading_path=[], url=pages[0]["url"]),
        chunk("c-prem-1", "page:premiums_de", 1,
              "Die Franchise ist ein fester Betrag pro Kalenderjahr. Erwachsene zahlen mindestens CHF 300.",
              title=pages[0]["title"], heading_path=["Kostenbeteiligung", "Franchise"], url=pages[0]["url"]),
        chunk("c-prem-2", "page:premiums_de", 2,
              "Der Selbstbehalt beträgt 10 Prozent der Kosten über der Franchise, höchstens CHF 700 pro Jahr.",
              title=pages[0]["title"], heading_path=["Kostenbeteiligung", "Selbstbehalt"], url=pages[0]["url"]),
        chunk("c-prem-3", "page:premiums_de", 3, "Die Prämien unterscheiden sich nach Kanton und Prämienregion.",
              title=pages[0]["title"], heading_path=["Prämien"], url=pages[0]["url"]),
        chunk("c-mag-0", "css_page:de/magazin/franchise-tipps", 0,
              "Franchise Selbstbehalt Tipps für Ihre Gesundheit und Fitness. " * 3,
              title=pages[3]["title"], kind="css_page", url=pages[3]["url"]),
        chunk("c-css-0", "css_page:de/kostenbeteiligung", 0,
              "Franchise und Selbstbehalt bei der CSS: so funktioniert die Kostenbeteiligung im Detail. " * 2,
              title=pages[4]["title"], kind="css_page", url=pages[4]["url"]),
    ]
    return FakeStore(pages, chunks)


@pytest.fixture
def embedder() -> RecordingEmbedder:
    return RecordingEmbedder()


@pytest.fixture
def semantic(store, embedder) -> FakeSemantic:
    return FakeSemantic(store, embedder)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, database_url=None, qdrant_url=None, api_key=None, term_stats=False,
                    warmup=False)


@pytest.fixture
def container(settings, config, store, semantic, embedder):
    return build(settings, config=config, store=store, semantic=semantic, embedder=embedder, load_models=False)
