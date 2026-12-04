"""Turn tone + professionalism + speed into provider-specific parameters (values come from the catalog)."""

from tts_api.catalog.schema import Catalog
from tts_api.core.models import SpeechRequest


def _clamp(x: float, lo: float, hi: float) -> float:
    return round(max(lo, min(hi, x)), 3)


def style_params(catalog: Catalog, provider: str, req: SpeechRequest) -> dict:
    tone = catalog.tones[req.tone]
    prof = catalog.professionalism[req.professionalism]
    if provider == "elevenlabs":
        t = tone.elevenlabs
        return {
            "stability": _clamp(t.stability + prof.stability_delta, 0.0, 1.0),
            "style": _clamp(t.style + prof.style_delta, 0.0, 1.0),
            "similarity_boost": 0.75,
            "speed": _clamp(t.speed * prof.speed_factor * req.speed, 0.7, 1.2),  # ElevenLabs range
        }
    if provider == "piper":
        t = tone.piper
        return {
            "length_scale": _clamp(t.length_scale / (prof.speed_factor * req.speed), 0.6, 1.8),
            "noise_scale": _clamp(t.noise_scale * (1 - prof.stability_delta), 0.0, 1.2),
            "noise_w_scale": _clamp(t.noise_w_scale * (1 - prof.stability_delta), 0.0, 1.2),
        }
    raise ValueError(f"no style mapping for provider {provider}")
