import pytest

from tts_api.core.errors import EmptyTextError, TextTooLongError
from tts_api.core.models import InputVariety
from tts_api.services.text import prepare_text, warnings_for

DIALECT = InputVariety.dialect
STANDARD = InputVariety.standard


def warning_codes(warnings: list[str]) -> list[str]:
    return [w.split(":", 1)[0] for w in warnings]


def test_text_is_nfc_normalised():
    decomposed = "Zürich"  # u + combining diaeresis

    assert prepare_text(decomposed, 100) == "Zürich"


def test_whitespace_runs_collapse_and_ends_are_trimmed():
    assert prepare_text("  Grüezi \n\t  mitenand  ", 100) == "Grüezi mitenand"


def test_text_at_the_limit_is_accepted():
    assert prepare_text("a" * 10, 10) == "a" * 10


def test_text_one_over_the_limit_is_rejected_with_the_counts():
    with pytest.raises(TextTooLongError, match="11 characters; the limit is 10"):
        prepare_text("a" * 11, 10)


def test_limit_applies_after_whitespace_collapse():
    assert prepare_text("a" + " " * 50 + "b", 3) == "a b"


def test_whitespace_only_text_is_rejected():
    with pytest.raises(EmptyTextError):
        prepare_text(" \n\t ", 100)


def test_standard_text_for_a_dialect_locale_is_warned_about(catalog):
    warnings = warnings_for("Guten Tag", catalog.locales["gsw-BE"], STANDARD, safe_mode=False)

    assert warning_codes(warnings) == ["standard-text-for-dialect"]


@pytest.mark.parametrize(
    "text",
    ["Ich ha kei Ziit", "Das isch keis Problem", "Mir händ ke Uswahl", "Ich chume nöd",
     "Das gaht nid", "Es isch nit wahr", "Ich weiss nüt", "Ich komme nicht", "Das passiert nie"],
)
def test_negation_in_dialect_text_is_warned_about(catalog, text):
    warnings = warnings_for(text, catalog.locales["gsw-ZH"], DIALECT, safe_mode=False)

    assert warning_codes(warnings) == ["negation-in-dialect"]


def test_negation_ned_in_lucerne_dialect_is_warned_about(catalog):
    warnings = warnings_for("Ich cha ned cho", catalog.locales["gsw-LU"], DIALECT, safe_mode=False)

    assert warning_codes(warnings) == ["negation-in-dialect"]


def test_dialect_text_without_negation_has_no_warning(catalog):
    assert warnings_for("Mir chöme hüt am Nomittag", catalog.locales["gsw-ZH"], DIALECT, safe_mode=False) == []


def test_safe_mode_suppresses_the_negation_warning(catalog):
    assert warnings_for("Ich chume nöd", catalog.locales["gsw-ZH"], DIALECT, safe_mode=True) == []


def test_standard_locales_never_warn(catalog):
    assert warnings_for("Ich komme nicht", catalog.locales["de-CH"], STANDARD, safe_mode=False) == []
