"""Query analysis: language, lexicon expansion, exact tokens."""

from __future__ import annotations

import re

import pytest

from knowledge_api.domain.lexicon import Lexicon
from knowledge_api.domain.query import analyze, detect_exact
from knowledge_api.domain.text import detect_language


@pytest.mark.parametrize("text,lang", [
    ("Was ist der Unterschied zwischen Franchise und Selbstbehalt?", "de"),
    ("Comment changer de franchise ?", "fr"),
    ("Quanto costa la franchigia minima?", "it"),
    ("What is the difference between the deductible and the co-payment?", "en"),
])
def test_detect_language(text, lang):
    assert detect_language(text)[0] == lang


def test_no_language_signal():
    assert detect_language("Art. 64a KVG")[0] is None


def test_french_question_expands_to_german_terms(lexicon):
    aq = analyze("Comment changer de franchise ?", lang="fr", lexicon=lexicon, chunk_langs_always=["de"])
    assert aq.query_lang == "fr"
    assert {"deductible", "change_deductible"} <= set(aq.concepts)
    assert "de" in aq.chunk_langs and "fr" in aq.chunk_langs
    assert "Franchise" in aq.keyword_terms["de"]
    assert "Franchise wechseln" in aq.keyword_terms["de"]
    # the French function words never reach the German query
    assert "comment" not in [t.lower() for t in aq.keyword_terms["de"]]
    assert any("Franchise" in q for q in aq.expanded_queries()[1:])


def test_synonym_groups_merge_query_word_into_its_concept(lexicon):
    aq = analyze("Selbstbehalt Physiotherapie Grundversicherung", lang="de", lexicon=lexicon)
    groups = aq.term_groups["de"]
    copay = next(g for g in groups if "Kostenbeteiligung" in g)
    assert "Selbstbehalt" in copay
    assert sum(1 for g in groups if "Selbstbehalt" in g) == 1  # not also a group of its own


def test_compound_and_folded_spelling_match(lexicon):
    assert "deductible" in [g.id for g in lexicon.match("Meine Jahresfranchise ist hoch")]
    assert "premium" in [g.id for g in lexicon.match("Die Praemie steigt")]
    assert "copayment" in [g.id for g in lexicon.match("la quote-part")]


def test_expansion_off(lexicon):
    aq = analyze("Comment changer de franchise ?", lang="fr", lexicon=lexicon, expansion=False)
    assert aq.groups == []
    assert aq.keyword_terms.get("de", []) == []


def test_lexicon_rejects_duplicates():
    with pytest.raises(ValueError):
        Lexicon.from_dict({"groups": [{"id": "a", "de": ["x"]}, {"id": "a", "de": ["y"]}]})


def test_exact_article_and_amounts():
    terms = detect_exact("Art. 64a KVG und CHF 2'500, 300 Franken, im Jahr 2026")
    kinds = {t.kind: t for t in terms}
    assert kinds["article"].label.startswith("Art. 64a")
    assert re.search(kinds["article"].py_pattern, "gemäss Artikel 64a KVG", re.I)
    labels = [t.label for t in terms if t.kind == "amount"]
    assert "CHF 2500" in labels and "CHF 300" in labels
    assert not any(t.label == "2026" for t in terms)  # a year is not an exact token
    amount = next(t for t in terms if t.label == "CHF 2500")
    assert re.search(amount.pattern, "Franchise von 2’500 Franken")
    assert not re.search(amount.pattern, "25000")


def test_quoted_phrase_is_exact():
    assert any(t.kind == "quoted" and t.label == "tiers payant" for t in detect_exact('Was ist "tiers payant"?'))
