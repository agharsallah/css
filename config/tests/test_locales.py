import copy

import pytest

from css_config import locales
from css_config._files import config_file, read_yaml
from css_config.locales import Locales


@pytest.fixture
def data() -> dict:
    return copy.deepcopy(read_yaml(config_file(locales.FILE)))


@pytest.mark.parametrize(
    ("spelling", "code"),
    [
        ("gsw-BS", "gsw-BS"), ("Basel-gsw-BS", "gsw-BS"), ("BS", "gsw-BS"), ("basel", "gsw-BS"),
        ("gsw-BE", "gsw-BE"), ("Bern-gsw-BE", "gsw-BE"),
        ("gsw-VS", "gsw-VS"), ("Wallis-gsw-VS", "gsw-VS"),
        ("gsw-LU", "gsw-LU"), ("Innerschweiz-gsw-LU", "gsw-LU"), ("IS", "gsw-LU"), ("zentralschweiz", "gsw-LU"),
        ("fr-CH", "fr-CH"), ("French-fr-CH", "fr-CH"), ("fr", "fr-CH"),
        ("de", "gsw"), ("CH-DE", "gsw"), ("gsw-lu", "gsw-LU"),
    ],
)
def test_resolve_accepts_every_spelling(spelling, code):
    assert locales.resolve(spelling) == code


@pytest.mark.parametrize("value", [None, "", "  ", "xx", "gsw-XX"])
def test_resolve_returns_none_for_unknown(value):
    assert locales.resolve(value) is None


def test_ids_match_the_agreed_format():
    assert [locales.get(c).id for c in ("gsw-BS", "fr-CH", "gsw-BE", "gsw-VS", "gsw-LU")] == [
        "Basel-gsw-BS", "French-fr-CH", "Bern-gsw-BE", "Wallis-gsw-VS", "Innerschweiz-gsw-LU",
    ]


def test_dialect_codes_exclude_region_unknown():
    codes = locales.dialect_codes()
    assert "gsw" not in codes
    assert {"gsw-BS", "gsw-BE", "gsw-VS", "gsw-LU"} <= set(codes)
    assert locales.unknown_dialect() == "gsw"


def test_every_dialect_falls_back_to_a_standard_locale():
    loaded = locales.load()
    for loc in loaded:
        if loc.is_dialect:
            assert loaded.get(loc.safe_fallback).kind == "standard"


def test_stdlib_codes_reader_agrees_with_the_yaml_loader():
    assert locales.codes() == set(locales.load().codes())


def test_rejects_an_alias_used_twice(data):
    data["locales"]["gsw-BE"]["aliases"].append("basel")
    with pytest.raises(ValueError, match="'basel' is used by both gsw-BS and gsw-BE"):
        Locales(data)


def test_rejects_dialect_without_safe_fallback(data):
    del data["locales"]["gsw-BE"]["safe_fallback"]
    with pytest.raises(ValueError, match="dialect gsw-BE needs a safe_fallback"):
        Locales(data)


def test_rejects_language_default_to_unknown_locale(data):
    data["language_defaults"]["fr"] = "fr-FR"
    with pytest.raises(ValueError, match=r"unknown locales \['fr-FR'\]"):
        Locales(data)


def test_config_dir_can_be_overridden(tmp_path, monkeypatch, data):
    data["locales"] = {"en": data["locales"]["en"]}
    data["language_defaults"] = {"en": "en"}
    import yaml

    (tmp_path / "locales.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    monkeypatch.setenv("CSS_CONFIG_DIR", str(tmp_path))
    assert Locales.from_file().codes() == ["en"]


def test_sign_languages_are_input_locales_with_a_written_language():
    assert locales.resolve("DSGS") == "sgg-CH"
    assert locales.resolve("Gebärdensprache") == "sgg-CH"
    assert locales.resolve("DGS") == "gsg-DE"
    for code in ("sgg-CH", "gsg-DE"):
        loc = locales.get(code)
        assert loc.kind == "sign" and loc.language == "de" and not loc.is_dialect
    assert "sgg-CH" not in locales.dialect_codes()
