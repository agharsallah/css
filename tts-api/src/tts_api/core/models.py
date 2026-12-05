"""Public API models (request/response). These define the Swagger/OpenAPI contract."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Gender(StrEnum):
    female = "female"
    male = "male"
    any = "any"


class Tone(StrEnum):
    neutral = "neutral"
    warm = "warm"
    calm = "calm"
    cheerful = "cheerful"
    empathetic = "empathetic"
    serious = "serious"


class Professionalism(StrEnum):
    casual = "casual"
    standard = "standard"
    professional = "professional"


class AudioFormat(StrEnum):
    mp3 = "mp3"
    wav = "wav"


class ProviderChoice(StrEnum):
    auto = "auto"
    elevenlabs = "elevenlabs"
    piper = "piper"


class InputVariety(StrEnum):
    dialect = "dialect"
    standard = "standard"


class SpeechRequest(BaseModel):
    """What to say and how to say it."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "text": "Zersch zahlet Dir d Franchise, und när no zäh Prozänt Säubschtbehaut.",
                    "locale": "gsw-BE",
                    "gender": "female",
                    "tone": "warm",
                    "professionalism": "standard",
                    "format": "mp3",
                },
                {
                    "text": "Bitte nennen Sie mir keine Versichertennummer. Ich verbinde Sie mit einer Beraterin.",
                    "locale": "gsw-BS",
                    "safe_mode": True,
                    "tone": "serious",
                    "professionalism": "professional",
                },
                {"text": "Bonjour, comment puis-je vous aider ?", "locale": "fr-CH", "gender": "male"},
            ]
        }
    )

    text: str = Field(
        ...,
        min_length=1,
        max_length=10000,  # hard schema cap; the configurable limit (TTS_MAX_TEXT_CHARS) is applied after this
        description="Text to speak. For `gsw-*` locales, write it in the dialect.",
    )
    locale: str = Field(
        "de-CH",
        description="Language or Swiss German dialect code, e.g. `de-CH`, `fr-CH`, `gsw-BE`. "
        "The authoritative list is `GET /v1/locales` (driven by config/catalog.yaml).",
        examples=["gsw-BE"],
    )
    gender: Gender = Field(Gender.any, description="Voice category.")
    tone: Tone = Field(Tone.neutral, description="Emotional tone. Details: `GET /v1/styles`.")
    professionalism: Professionalism = Field(
        Professionalism.standard, description="Register: picks a suitable voice and adjusts delivery."
    )
    voice_id: str | None = Field(
        None, description="Force a catalog voice (see `GET /v1/voices`). Overrides gender/professionalism."
    )
    speed: float = Field(1.0, ge=0.7, le=1.3, description="Speaking rate multiplier, applied on top of the tone.")
    format: AudioFormat = Field(AudioFormat.mp3, description="Audio container.")
    provider: ProviderChoice = Field(
        ProviderChoice.auto, description="Force a provider. `auto` follows the locale's routing."
    )
    input_variety: InputVariety = Field(
        InputVariety.dialect,
        description="For dialect locales: is `text` already written in dialect (`dialect`) or Standard German "
        "(`standard`)? Standard German read by a dialect voice is not dialect; the API warns about it.",
    )
    safe_mode: bool = Field(
        False,
        description="Speak dialect requests in Swiss Standard German instead. Use for safety-critical sentences "
        "(privacy refusals, handovers, amounts): dialect synthesis lost a negation in testing.",
    )


class VoiceOut(BaseModel):
    id: str
    name: str
    provider: str
    gender: str
    registers: list[str]
    locales: list[str]
    licence: str
    commercial_use: bool
    gain_db: float = Field(0.0, description="Loudness correction applied to this voice (0 = not measured).")
    available: bool = Field(description="Enabled by configuration and licence policy right now.")


class LocaleOut(BaseModel):
    code: str = Field(description="Repo-wide locale code from config/locales.yaml, e.g. `gsw-BS`.")
    label: str = Field(description="Short name, e.g. `Basel`.")
    id: str = Field(description="`<label>-<code>`, e.g. `Basel-gsw-BS`.")
    name: str
    language: str
    kind: str = Field(description="`standard` or `dialect`.")
    providers: list[str]
    safe_fallback: str | None
    available_voices: int


class StyleOut(BaseModel):
    tones: dict[str, str]
    professionalism: dict[str, str]


class HealthOut(BaseModel):
    status: str
    version: str
    catalog_version: str
    providers: dict[str, bool]


class TimedSpeechOut(BaseModel):
    """Audio with word timings, for an avatar's lip sync. One JSON body: the audio is base64, not streamed."""

    audio_b64: str = Field(description="Base64 of little-endian 16-bit mono PCM (no container, no header).")
    encoding: str = Field("pcm_s16le", description="Always `pcm_s16le`.")
    sample_rate: int = Field(description="Hz of the PCM, e.g. 22050.")
    duration_ms: int = Field(description="Length of the audio.")
    words: list[str] | None = Field(
        description="The spoken words in order (punctuation stays with its word). `null` when the provider has "
        "no timings (Piper): spread the words evenly over `duration_ms` instead."
    )
    wtimes: list[int] | None = Field(description="Start of each word, ms from the start of the audio.")
    wdurations: list[int] | None = Field(description="Length of each word, ms.")
    wchars: list[list[int]] | None = Field(
        None, description="Start (ms) of each letter of each word, to time mouth shapes inside a word."
    )
