from css_config import glossary


def test_protected_words_cover_terms_organisations_places_and_amount_labels():
    words = glossary.protected_words()
    assert {"franchise", "selbstbehalt", "quote-part", "franchigia"} <= words
    assert {"css", "kvg", "lamal"} <= words
    assert {"basel", "genève"} <= words
    assert {"montant", "deductible"} <= words


def test_locale_labels_and_aliases_count_as_places():
    places = glossary.places()
    assert {"innerschweiz", "luzern", "wallis", "oberwallis"} <= places
    assert "bs" not in places  # two-letter codes are not words


def test_words_are_lower_case():
    assert all(w == w.lower() for w in glossary.protected_words())


def test_amount_labels_per_language():
    assert glossary.amount_labels("fr")[:2] == ("franchise", "quote-part")
    assert glossary.amount_labels("xx") == ()
    assert set(glossary.all_amount_labels()) == {"de", "fr", "it", "en"}


def test_stt_prompts_keep_their_exact_case():
    assert glossary.stt_prompt("de").startswith("Franchise, Selbstbehalt, Prämie")
    assert glossary.stt_prompt("en") is None


def test_negations_per_language():
    assert {"nicht", "kein", "nie"} <= glossary.negations("de")
    assert {"pas", "jamais"} <= glossary.negations("fr") and "n't" in glossary.negations("en")
    assert glossary.negations("xx") == frozenset()
    assert set(glossary.load().negations) == {"de", "fr", "it", "en"}
