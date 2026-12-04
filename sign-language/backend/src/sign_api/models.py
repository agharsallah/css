"""The API's data shapes. Landmark coordinates are MediaPipe's: x, y in 0..1 of the image (y down), z relative.

A frame carries whatever the client could detect; a missing hand is null, not zeros.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Point = list[float]  # [x, y] or [x, y, z] or [x, y, z, visibility]

POSE_POINTS = 33
HAND_POINTS = 21


class Frame(BaseModel):
    t: float = Field(0.0, description="milliseconds since the clip started")
    pose: list[Point] | None = Field(None, description=f"{POSE_POINTS} MediaPipe pose landmarks")
    left_hand: list[Point] | None = Field(None, description=f"{HAND_POINTS} landmarks of the signer's left hand")
    right_hand: list[Point] | None = Field(None, description=f"{HAND_POINTS} landmarks of the signer's right hand")
    face: list[Point] | None = Field(None, description="optional face landmarks (unused by the default recognizer)")

    @field_validator("pose")
    @classmethod
    def _pose_size(cls, v):
        if v is not None and len(v) != POSE_POINTS:
            raise ValueError(f"pose needs {POSE_POINTS} points, got {len(v)}")
        return v

    @field_validator("left_hand", "right_hand")
    @classmethod
    def _hand_size(cls, v):
        if v is not None and len(v) != HAND_POINTS:
            raise ValueError(f"a hand needs {HAND_POINTS} points, got {len(v)}")
        return v


class Clip(BaseModel):
    frames: list[Frame] = Field(..., min_length=1, max_length=3000)
    fps: float | None = Field(None, description="frames per second the client sampled at (informational)")
    aspect: float | None = Field(None, gt=0.2, lt=5,
                                 description="image width / height the landmarks were measured on (x is scaled by it "
                                             "so shapes are not stretched); default from config")
    source: str | None = Field(None, description="client name, e.g. 'web-mediapipe-0.10'")


class SignInRequest(Clip):
    locale: str | None = Field(None, description="sign language, any spelling (default from config: sgg-CH)")
    mode: Literal["sentence", "single", "spell"] = Field(
        "sentence", description="sentence: cut the clip into signs at pauses; single: the clip is one sign; "
                                "spell: fingerspelling, each held handshape is a letter or digit")
    compose: bool = Field(True, description="also write a German sentence from the glosses")
    glosses: list[str] | None = Field(
        None, description="only consider these signs (e.g. the words of one topic): fewer choices, fewer mistakes")
    top_n: int | None = Field(None, ge=1, le=10, description="alternatives per sign (default from config)")


class ComposeRequest(BaseModel):
    """Glosses the user already picked (word by word) -> one German sentence."""

    glosses: list[str] = Field(..., min_length=1)
    locale: str | None = None


class ComposeResponse(BaseModel):
    locale: str
    glosses: list[str]
    text_de: str
    composer: str
    warnings: list[str] = Field(default_factory=list)


class Candidate(BaseModel):
    gloss: str
    confidence: float


class RecognizedSign(BaseModel):
    gloss: str = Field(..., description="the best gloss, or '?' when nothing is confident enough")
    text: str | None = Field(None, description="the German word(s) for the gloss, from the vocabulary")
    kind: str | None = None
    confidence: float
    start_ms: float
    end_ms: float
    alternatives: list[Candidate] = Field(default_factory=list)


class SignInResponse(BaseModel):
    locale: str
    glosses: list[str]
    signs: list[RecognizedSign]
    text_de: str = Field(..., description="the German sentence; show it to the user before acting on it")
    confidence: float = Field(..., description="lowest confidence of the recognised signs (0 when none)")
    needs_confirmation: bool = Field(True, description="always true: sign recognition must be confirmed")
    recognizer: str
    composer: str
    warnings: list[str] = Field(default_factory=list)


class SampleIn(Clip):
    gloss: str
    signer: str | None = Field(None, description="pseudonymous signer id, to test on people not in training")
    locale: str | None = None


class SampleInfo(BaseModel):
    id: str
    gloss: str
    frames: int
    signer: str | None = None
    created: str
    source: str | None = Field(None, description="where it came from: signsuisse:<id>, video:<file>, web-mediapipe-…")
    reference_url: str | None = Field(None, description="page with the original video (Signsuisse samples)")


class SampleDetail(SampleInfo):
    """One sample with its landmarks, for replaying it."""

    text: str | None = None
    aspect: float
    start: int = Field(..., description="first frame of the sign itself (hands moving), for the player")
    end: int = Field(..., description="frame after the sign, exclusive")
    clip: list[Frame]


class VocabularyEntry(BaseModel):
    gloss: str
    text: str
    kind: str
    topic: str | None = None
    samples: int = 0


class VocabularyResponse(BaseModel):
    locale: str
    signs: list[VocabularyEntry]
    trained_glosses: int
    total_samples: int


class EvalResponse(BaseModel):
    samples: int
    glosses: int
    accuracy: float | None
    top3_accuracy: float | None
    per_gloss: dict[str, float]
    confusions: list[tuple[str, str, int]]
    method: str
