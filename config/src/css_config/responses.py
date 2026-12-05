"""Reviewed, localized messages for blocked and failed turns, from config/responses.yaml.

    from css_config import responses

    r = responses.get("EMERGENCY", "fr", emergency_number="145")
    r.display, r.speech, r.next_step.label     # the texts, placeholders filled
    r.behaviour                                 # "HANDOVER"
    r.tts.tone, r.tts.safe_mode                 # "serious", True   (how tts-api speaks it)
    r.avatar.mood, r.avatar.gesture             # "neutral", "handup"
    r.style.as_dict()                           # {"tts": {...}, "avatar": {...}} for an API response

    responses.key_for("HANDOVER")               # "error": a verdict without its own entry gets the fallback entry
    responses.behaviour_style("ANSWER")         # Style of a generated (not templated) answer

The catalogue is read once and cached (load()). It is validated as it is read: every entry has every language,
only known placeholders, and a known behaviour, tone, professionalism, mood, gesture and next-step type; a speech
text has no brackets or URLs (it is spoken). A bad file raises ValueError at startup, never in the middle of a turn.

Scenarios: $CSS_RESPONSES_FILE names an overlay YAML that replaces single entries or single fields of them
(`responses: {EMERGENCY: {de: {display: ...}}}`). The merged catalogue is validated like the base file.
"""

from __future__ import annotations

import os
import string
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from css_config._files import config_file, read_yaml

FILE = "responses.yaml"
ENV_OVERLAY = "CSS_RESPONSES_FILE"

# What the fields may hold. Tones and professionalism levels are tts-api's (tts_api.core.models.Tone,
# Professionalism); moods and gestures are TalkingHead's (avatar/README.md); behaviours and next-step types are
# answer-engine's (answer_engine.models.Behaviour, NextStepType).
BEHAVIOURS: tuple[str, ...] = ("ANSWER", "CALCULATE", "CLARIFY", "GUIDE", "HANDOVER")
NEXT_STEP_TYPES = frozenset({"advisor", "mycss", "priminfo", "doctor", "emergency", "none"})
TONES = frozenset({"neutral", "warm", "calm", "cheerful", "empathetic", "serious"})
PROFESSIONALISM = frozenset({"casual", "standard", "professional"})
MOODS = frozenset({"neutral", "happy", "angry", "sad", "fear", "disgust", "love", "sleep"})
GESTURES = frozenset({"handup", "index", "ok", "thumbup", "thumbdown", "side", "shrug", "namaste"})

# The parts of the file an overlay may change. Languages, the default language and the fallback key stay fixed.
OVERLAY_KEYS = frozenset({"version", "placeholders", "behaviours", "responses"})


@dataclass(frozen=True)
class TtsStyle:
    tone: str
    professionalism: str
    safe_mode: bool  # true: a dialect locale is spoken in Swiss Standard German (safety-critical message)


@dataclass(frozen=True)
class AvatarStyle:
    mood: str
    gesture: str


@dataclass(frozen=True)
class Style:
    """How a message is spoken and shown: tts-api fields and the avatar's mood and gesture."""

    tts: TtsStyle
    avatar: AvatarStyle

    def as_dict(self) -> dict[str, dict[str, Any]]:
        return asdict(self)


@dataclass(frozen=True)
class NextStep:
    type: str
    label: str


@dataclass(frozen=True)
class Text:
    """The unfilled texts of one entry in one language."""

    display: str
    speech: str
    next_step: NextStep


@dataclass(frozen=True)
class Entry:
    key: str
    behaviour: str
    style: Style
    texts: Mapping[str, Text]  # by language


@dataclass(frozen=True)
class Response:
    """One message, ready to show and speak: placeholders filled, in one language."""

    key: str
    language: str  # the language of the texts (the default language when the asked one has none)
    display: str
    speech: str
    next_step: NextStep
    behaviour: str
    style: Style

    @property
    def tts(self) -> TtsStyle:
        return self.style.tts

    @property
    def avatar(self) -> AvatarStyle:
        return self.style.avatar


def _merge(base: Any, overlay: Any) -> Any:
    """Overlay dicts into base dicts, key by key; anything else in the overlay replaces the base value."""
    if isinstance(base, dict) and isinstance(overlay, dict):
        return {**base, **{k: _merge(base.get(k), v) for k, v in overlay.items()}}
    return overlay


def _fields(text: str) -> set[str]:
    """The {placeholders} of a text. A positional, attribute or index field raises ValueError."""
    names = set()
    for _, name, spec, conversion in string.Formatter().parse(text):
        if name is None:
            continue
        if not name.isidentifier() or spec or conversion:
            raise ValueError(f"{{{name}}}: only plain {{name}} placeholders are allowed")
        names.add(name)
    return names


class Responses:
    """A validated catalogue. Build it from a dict to test with other data; the module functions use load()."""

    def __init__(self, data: Mapping[str, Any], source: str = FILE):
        self.source = source
        self.version = str(data.get("version", ""))
        self.languages: tuple[str, ...] = tuple(data.get("languages") or ())
        self.default_language: str = str(data.get("default_language", ""))
        self.fallback: str = str(data.get("fallback", ""))
        self.placeholders: dict[str, str] = {str(k): str(v) for k, v in (data.get("placeholders") or {}).items()}
        self._behaviour_styles = {b: self._style(f"behaviours.{b}", spec)
                                  for b, spec in (data.get("behaviours") or {}).items()}
        self._entries = {str(k): self._entry(str(k), spec) for k, spec in (data.get("responses") or {}).items()}
        self._validate()

    @classmethod
    def from_file(cls, path: Path | None = None, overlay: Path | None = None) -> Responses:
        """The base file, with `overlay` merged in when given (an overlay may change single entries or fields)."""
        path = path or config_file(FILE)
        data, source = read_yaml(path), str(path)
        if overlay is not None:
            extra = read_yaml(overlay) or {}
            if bad := sorted(set(extra) - OVERLAY_KEYS):
                raise ValueError(f"{overlay}: an overlay may only change {sorted(OVERLAY_KEYS)}, not {bad}")
            version = str(extra.pop("version", overlay.stem))
            data = _merge(data, extra)
            data["version"] = f"{data.get('version', '')}+{version}"
            source = f"{path} + {overlay}"
        return cls(data, source=source)

    # --- reading the file ---------------------------------------------------------------------------------
    def _fail(self, where: str, problem: str) -> ValueError:
        return ValueError(f"{self.source}: {where}: {problem}")

    def _style(self, where: str, spec: Any) -> Style:
        if not isinstance(spec, Mapping):
            raise self._fail(where, "needs tts and avatar")
        tts, avatar = spec.get("tts"), spec.get("avatar")
        if not isinstance(tts, Mapping) or not isinstance(avatar, Mapping):
            raise self._fail(where, "needs tts {tone, professionalism, safe_mode} and avatar {mood, gesture}")
        checks = ((tts.get("tone"), TONES, "tts.tone"), (tts.get("professionalism"), PROFESSIONALISM,
                                                         "tts.professionalism"),
                  (avatar.get("mood"), MOODS, "avatar.mood"), (avatar.get("gesture"), GESTURES, "avatar.gesture"))
        for value, allowed, name in checks:
            if value not in allowed:
                raise self._fail(where, f"{name} {value!r} is not one of {sorted(allowed)}")
        if not isinstance(tts.get("safe_mode"), bool):
            raise self._fail(where, "tts.safe_mode must be true or false")
        return Style(TtsStyle(tts["tone"], tts["professionalism"], tts["safe_mode"]),
                     AvatarStyle(avatar["mood"], avatar["gesture"]))

    def _entry(self, key: str, spec: Any) -> Entry:
        if not isinstance(spec, Mapping):
            raise self._fail(key, "must be a mapping")
        behaviour = spec.get("behaviour")
        if behaviour not in BEHAVIOURS:
            raise self._fail(key, f"behaviour {behaviour!r} is not one of {list(BEHAVIOURS)}")
        texts = {}
        for language in self.languages:
            raw = spec.get(language)
            if not isinstance(raw, Mapping):
                raise self._fail(key, f"no {language!r} text (every entry needs {list(self.languages)})")
            texts[language] = self._text(f"{key}.{language}", raw)
        if extra := sorted(set(spec) - {"behaviour", "tts", "avatar", *self.languages}):
            raise self._fail(key, f"unknown fields {extra} (a language not in `languages`?)")
        return Entry(key=key, behaviour=behaviour, style=self._style(key, spec), texts=texts)

    def _text(self, where: str, raw: Mapping[str, Any]) -> Text:
        display, speech = raw.get("display"), raw.get("speech")
        step = raw.get("next_step")
        for name, value in (("display", display), ("speech", speech)):
            if not isinstance(value, str) or not value.strip():
                raise self._fail(where, f"{name} must be a non-empty text")
        if not isinstance(step, Mapping) or step.get("type") not in NEXT_STEP_TYPES:
            raise self._fail(where, f"next_step needs a type, one of {sorted(NEXT_STEP_TYPES)}")
        label = str(step.get("label") or "")
        if any(mark in speech for mark in ("[", "]", "http", "www.")):
            raise self._fail(where, "speech is spoken: no brackets, no URLs")
        for name, value in (("display", display), ("speech", speech), ("next_step.label", label)):
            try:
                unknown = _fields(value) - set(self.placeholders)
            except ValueError as exc:
                raise self._fail(f"{where}.{name}", str(exc)) from exc
            if unknown:
                raise self._fail(f"{where}.{name}", f"unknown placeholders {sorted(unknown)}; known: "
                                                    f"{sorted(self.placeholders)}")
        return Text(display=display, speech=speech, next_step=NextStep(type=step["type"], label=label))

    def _validate(self) -> None:
        if not self.languages:
            raise self._fail("languages", "list the languages every entry must have")
        if self.default_language not in self.languages:
            raise self._fail("default_language", f"{self.default_language!r} is not in {list(self.languages)}")
        if self.fallback not in self._entries:
            raise self._fail("fallback", f"{self.fallback!r} is not an entry")
        if missing := [b for b in BEHAVIOURS if b not in self._behaviour_styles]:
            raise self._fail("behaviours", f"no style for {missing}")

    # --- lookup -------------------------------------------------------------------------------------------
    def __contains__(self, key: object) -> bool:
        return key in self._entries

    def keys(self) -> list[str]:
        return list(self._entries)

    def entry(self, key: str) -> Entry:
        return self._entries[key]

    def key_for(self, verdict: str) -> str:
        """The entry for a guardrails verdict: its own, or the fallback entry (fail closed)."""
        return verdict if verdict in self._entries else self.fallback

    def language_for(self, language: str | None) -> str:
        """The language the texts are given in: the asked one, or the default language."""
        return language if language in self.languages else self.default_language

    def get(self, key: str, language: str | None, **fill: str | None) -> Response:
        """One message in one language, placeholders filled (a missing or None value uses its default).
        An unknown key raises KeyError; an unknown placeholder name raises ValueError."""
        entry = self._entries[key]
        if unknown := sorted(set(fill) - set(self.placeholders)):
            raise ValueError(f"unknown placeholders {unknown}; known: {sorted(self.placeholders)}")
        values = {**self.placeholders, **{k: str(v) for k, v in fill.items() if v is not None}}
        lang = self.language_for(language)
        text = entry.texts[lang]
        return Response(key=key, language=lang, display=text.display.format_map(values),
                        speech=text.speech.format_map(values),
                        next_step=NextStep(text.next_step.type, text.next_step.label.format_map(values)),
                        behaviour=entry.behaviour, style=entry.style)

    def behaviour_style(self, behaviour: str) -> Style:
        """The style of a generated answer with this behaviour (HANDOVER's for an unknown one)."""
        return self._behaviour_styles.get(behaviour) or self._behaviour_styles["HANDOVER"]


@lru_cache(maxsize=1)
def load() -> Responses:
    """The repo's catalogue (config/responses.yaml or $CSS_CONFIG_DIR/responses.yaml), with the overlay named by
    $CSS_RESPONSES_FILE merged in, read and validated once. Call load.cache_clear() after changing either."""
    overlay = os.environ.get(ENV_OVERLAY)
    return Responses.from_file(overlay=Path(overlay) if overlay else None)


def get(key: str, language: str | None, **fill: str | None) -> Response:
    return load().get(key, language, **fill)


def key_for(verdict: str) -> str:
    return load().key_for(verdict)


def behaviour_style(behaviour: str) -> Style:
    return load().behaviour_style(behaviour)


def keys() -> list[str]:
    return load().keys()
