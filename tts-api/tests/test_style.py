"""Tone + professionalism + speed -> provider parameters. Expected values computed from config/catalog.yaml."""

import pytest

from tts_api.catalog.schema import Catalog
from tts_api.core.models import SpeechRequest
from tts_api.services.style import style_params


def req(tone="neutral", professionalism="standard", speed=1.0) -> SpeechRequest:
    return SpeechRequest(text="x", tone=tone, professionalism=professionalism, speed=speed)


def test_elevenlabs_params_combine_tone_professionalism_and_speed(catalog):
    # warm (0.45, 0.30, 1.0) + casual (-0.10, +0.10, x1.03) at speed 1.1
    assert style_params(catalog, "elevenlabs", req("warm", "casual", 1.1)) == {
        "stability": 0.35, "style": 0.4, "similarity_boost": 0.75, "speed": 1.133,
    }


def test_piper_params_combine_tone_professionalism_and_speed(catalog):
    # warm (1.02, 0.75, 0.85) + casual: faster speech = shorter length_scale, more variation
    assert style_params(catalog, "piper", req("warm", "casual", 1.1)) == {
        "length_scale": 0.9, "noise_scale": 0.825, "noise_w_scale": 0.935,
    }


@pytest.mark.parametrize(
    ("tone", "professionalism", "speed", "expected_speed"),
    [("cheerful", "casual", 1.3, 1.2), ("calm", "professional", 0.7, 0.7)],
    ids=["above-max", "below-min"],
)
def test_elevenlabs_speed_is_clamped_to_provider_range(catalog, tone, professionalism, speed, expected_speed):
    assert style_params(catalog, "elevenlabs", req(tone, professionalism, speed))["speed"] == expected_speed


def test_elevenlabs_style_never_goes_below_zero(catalog):
    # neutral style 0.0 + professional style_delta -0.10
    assert style_params(catalog, "elevenlabs", req("neutral", "professional"))["style"] == 0.0


def _extreme_catalog(catalog_data) -> Catalog:
    catalog_data["tones"]["serious"]["elevenlabs"]["stability"] = 1.0
    catalog_data["tones"]["calm"]["piper"].update(length_scale=1.9, noise_scale=1.5, noise_w_scale=1.5)
    catalog_data["tones"]["cheerful"]["piper"]["length_scale"] = 0.51
    return Catalog.model_validate(catalog_data)


def test_elevenlabs_stability_never_exceeds_one(catalog_data):
    params = style_params(_extreme_catalog(catalog_data), "elevenlabs", req("serious", "professional"))

    assert params["stability"] == 1.0


def test_piper_params_are_clamped_at_the_upper_bounds(catalog_data):
    params = style_params(_extreme_catalog(catalog_data), "piper", req("calm", "casual", 0.7))

    assert params == {"length_scale": 1.8, "noise_scale": 1.2, "noise_w_scale": 1.2}


def test_piper_length_scale_is_clamped_at_the_lower_bound(catalog_data):
    params = style_params(_extreme_catalog(catalog_data), "piper", req("cheerful", "casual", 1.3))

    assert params["length_scale"] == 0.6


def test_unknown_provider_has_no_style_mapping(catalog):
    with pytest.raises(ValueError, match="no style mapping for provider azure"):
        style_params(catalog, "azure", req())
