"""Voice resolution against the shipped catalog, with fake providers toggled on/off."""

import pytest

from conftest import make_registry
from tts_api.core.errors import ProviderUnavailableError, UnknownLocaleError, VoiceNotFoundError
from tts_api.core.models import SpeechRequest
from tts_api.services.voice_resolver import VoiceResolver


def resolver(catalog, *, elevenlabs=True, piper=True, allow_nc=False) -> VoiceResolver:
    return VoiceResolver(catalog, make_registry(elevenlabs=elevenlabs, piper=piper), allow_nc)


def req(**kw) -> SpeechRequest:
    return SpeechRequest(text="Grüezi", **kw)


def test_picks_voice_matching_gender_and_professionalism(catalog):
    res = resolver(catalog).resolve(req(locale="de-CH", gender="female", professionalism="professional"))

    assert (res.voice.id, res.spoken_locale, res.fallbacks) == ("el-heidi-ch", "de-CH", [])


def test_relaxes_professionalism_when_no_voice_of_that_gender_has_the_register(catalog):
    r = resolver(catalog, elevenlabs=False, allow_nc=True)

    res = r.resolve(req(locale="gsw-BE", gender="female", professionalism="professional"))

    assert res.voice.id == "piper-be"
    assert res.fallbacks == ["provider_skipped:elevenlabs", "professionalism:professional->casual,standard"]


def test_relaxes_gender_when_only_the_other_gender_is_available(catalog):
    r = resolver(catalog, elevenlabs=False, allow_nc=True)

    res = r.resolve(req(locale="gsw-LU", gender="female"))

    assert res.voice.id == "piper-lu"
    assert res.fallbacks == ["provider_skipped:elevenlabs", "gender:female->male"]


def test_safe_mode_speaks_a_dialect_request_in_swiss_standard_german(catalog):
    res = resolver(catalog).resolve(req(locale="gsw-BS", safe_mode=True, gender="male"))

    assert (res.requested_locale, res.spoken_locale) == ("gsw-BS", "de-CH")
    assert res.fallbacks == ["safe_mode:gsw-BS->de-CH"]
    assert "de-CH" in res.voice.locales


def test_safe_mode_leaves_a_standard_locale_unchanged(catalog):
    res = resolver(catalog).resolve(req(locale="fr-CH", safe_mode=True))

    assert (res.spoken_locale, res.fallbacks) == ("fr-CH", [])


def test_elevenlabs_is_preferred_over_piper_for_dialects(catalog):
    res = resolver(catalog, allow_nc=True).resolve(req(locale="gsw-ZH", gender="female"))

    assert (res.voice.provider, res.fallbacks) == ("elevenlabs", [])


def test_disabled_elevenlabs_is_skipped_and_reported(catalog):
    res = resolver(catalog, elevenlabs=False, allow_nc=True).resolve(req(locale="gsw-ZH", gender="female"))

    assert (res.voice.id, res.fallbacks) == ("piper-zh", ["provider_skipped:elevenlabs"])


def test_forcing_a_provider_bypasses_routing_order(catalog):
    res = resolver(catalog, allow_nc=True).resolve(req(locale="gsw-ZH", provider="piper"))

    assert (res.voice.id, res.fallbacks) == ("piper-zh", [])


def test_non_commercial_voices_are_excluded_by_default_licence_policy(catalog):
    r = resolver(catalog, elevenlabs=False, allow_nc=False)

    with pytest.raises(VoiceNotFoundError, match="licence policy"):
        r.resolve(req(locale="gsw-BE"))


def test_no_enabled_provider_for_the_locale_is_unavailable(catalog):
    with pytest.raises(ProviderUnavailableError, match="No enabled provider for de-CH"):
        resolver(catalog, elevenlabs=False).resolve(req(locale="de-CH"))


def test_unknown_locale_is_rejected(catalog):
    with pytest.raises(UnknownLocaleError, match="Unknown locale 'de-AT'"):
        resolver(catalog).resolve(req(locale="de-AT"))


def test_forced_voice_overrides_gender_and_professionalism(catalog):
    res = resolver(catalog).resolve(req(locale="de-CH", voice_id="el-thomas-ch", gender="female",
                                        professionalism="casual"))

    assert (res.voice.id, res.fallbacks) == ("el-thomas-ch", [])


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"locale": "de-CH", "voice_id": "nobody"}, "Unknown voice_id 'nobody'"),
        ({"locale": "de-CH", "voice_id": "el-leonie-de"}, "does not speak de-CH"),
        ({"locale": "gsw-BE", "voice_id": "el-mia-ch", "provider": "piper"}, "belongs to provider elevenlabs"),
        ({"locale": "gsw-BE", "voice_id": "piper-be"}, "non-commercial"),
        ({"locale": "gsw-BS", "voice_id": "piper-bs", "safe_mode": True}, "does not speak de-CH"),
    ],
    ids=["unknown-id", "wrong-locale", "wrong-provider", "non-commercial-disabled", "safe-mode-moves-locale"],
)
def test_forced_voice_that_cannot_be_used_is_rejected(catalog, kwargs, message):
    with pytest.raises(VoiceNotFoundError, match=message):
        resolver(catalog, allow_nc=False).resolve(req(**kwargs))


def test_forced_voice_on_a_disabled_provider_is_unavailable(catalog):
    r = resolver(catalog, piper=False, allow_nc=True)

    with pytest.raises(ProviderUnavailableError, match="piper"):
        r.resolve(req(locale="gsw-BE", voice_id="piper-be"))
