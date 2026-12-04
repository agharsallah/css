import pytest
from pydantic import ValidationError

from tts_api.catalog.schema import Catalog, merge_shared_locales
from tts_api.core.models import Professionalism, Tone


def test_shipped_catalog_loads_with_every_tone_and_professionalism_level(catalog):
    assert set(catalog.tones) == set(Tone)
    assert set(catalog.professionalism) == set(Professionalism)
    assert {"de-CH", "de-DE", "fr-CH", "it-CH", "en"} <= set(catalog.locales)


def test_every_shipped_dialect_falls_back_to_a_standard_locale(catalog):
    dialects = {code: loc for code, loc in catalog.locales.items() if loc.kind == "dialect"}

    assert sorted(dialects) == sorted(f"gsw-{c}" for c in ("BS", "BE", "VS", "LU", "ZH", "AG", "GR", "SG"))
    assert {catalog.locales[loc.safe_fallback].kind for loc in dialects.values()} == {"standard"}


def test_schema_rejects_duplicate_voice_ids(catalog_data):
    catalog_data["voices"].append(dict(catalog_data["voices"][0]))

    with pytest.raises(ValidationError, match="duplicate voice ids: \\['el-mia-ch'\\]"):
        Catalog.model_validate(catalog_data)


def test_schema_rejects_voice_referencing_unknown_locale(catalog_data):
    catalog_data["voices"][0]["locales"].append("xx-YY")

    with pytest.raises(ValidationError, match="references unknown locales \\['xx-YY'\\]"):
        Catalog.model_validate(catalog_data)


def test_schema_rejects_catalog_missing_a_tone(catalog_data):
    del catalog_data["tones"]["calm"]

    with pytest.raises(ValidationError, match="tones missing from catalog"):
        Catalog.model_validate(catalog_data)


def test_schema_rejects_catalog_missing_a_professionalism_level(catalog_data):
    del catalog_data["professionalism"]["casual"]

    with pytest.raises(ValidationError, match="professionalism levels missing"):
        Catalog.model_validate(catalog_data)


def test_schema_rejects_dialect_without_safe_fallback(catalog_data):
    del catalog_data["locales"]["gsw-BE"]["safe_fallback"]

    with pytest.raises(ValidationError, match="dialect locale gsw-BE needs a safe_fallback"):
        Catalog.model_validate(catalog_data)


def test_schema_rejects_safe_fallback_that_is_not_a_locale(catalog_data):
    catalog_data["locales"]["gsw-BE"]["safe_fallback"] = "de-AT"

    with pytest.raises(ValidationError, match="safe_fallback de-AT is not a locale"):
        Catalog.model_validate(catalog_data)


def test_schema_rejects_locale_routed_to_provider_without_a_voice(catalog_data):
    catalog_data["locales"]["de-CH"]["providers"] = ["elevenlabs", "piper"]

    with pytest.raises(ValidationError, match="locale de-CH routes to piper but no piper voice covers it"):
        Catalog.model_validate(catalog_data)


def test_catalog_locales_carry_the_repo_wide_labels_and_ids(catalog):
    assert catalog.locales["gsw-BS"].id("gsw-BS") == "Basel-gsw-BS"
    assert catalog.locales["gsw-LU"].id("gsw-LU") == "Innerschweiz-gsw-LU"
    assert catalog.locales["fr-CH"].id("fr-CH") == "French-fr-CH"


def test_every_catalog_locale_is_defined_in_the_repo_wide_file(raw_catalog_data, shared_locales):
    assert set(raw_catalog_data["locales"]) <= set(shared_locales["locales"])


def test_merge_rejects_locale_missing_from_the_repo_wide_file(raw_catalog_data, shared_locales):
    raw_catalog_data["locales"]["gsw-XX"] = {"providers": ["elevenlabs"]}

    with pytest.raises(ValueError, match="catalog locale gsw-XX is not in config/locales.yaml"):
        merge_shared_locales(raw_catalog_data, shared_locales)


def test_merge_rejects_metadata_repeated_in_the_catalog(raw_catalog_data, shared_locales):
    raw_catalog_data["locales"]["gsw-BE"]["name"] = "Bernese"

    with pytest.raises(ValueError, match=r"catalog locale gsw-BE: \['name'\] belong in config/locales.yaml"):
        merge_shared_locales(raw_catalog_data, shared_locales)
