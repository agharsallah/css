"""The sign-in service: wires settings, vocabulary, samples, recognizer and composer together.

Used by the HTTP API (api.py) and the command line (__main__.py). Build one with SignService.from_settings().
"""

from __future__ import annotations

import threading
from collections import Counter, defaultdict

import numpy as np
from css_config import locales

from . import composers, recognizers, segment
from .features import clip_features
from .models import (
    Candidate,
    ComposeRequest,
    ComposeResponse,
    EvalResponse,
    RecognizedSign,
    SampleDetail,
    SampleIn,
    SampleInfo,
    SignInRequest,
    SignInResponse,
    VocabularyEntry,
    VocabularyResponse,
)
from .recognizers import Example
from .samples import SampleStore, StoredSample
from .settings import Settings, get_settings
from .vocabulary import Vocabulary

SPELL_KINDS = {"letter", "number"}


def resolve_sign_locale(value: str | None, default: str) -> str:
    code = locales.resolve(value or default)
    if code is None:
        raise ValueError(f"unknown locale {value!r}")
    if locales.get(code).kind != "sign":
        raise ValueError(f"{code} is not a sign language (config/locales.yaml kind: sign)")
    return code


class SignService:
    def __init__(self, settings: Settings, vocabulary: Vocabulary, store: SampleStore):
        self.settings = settings
        self.vocabulary = vocabulary
        self.store = store
        self.locale = resolve_sign_locale(settings.locale, "sgg-CH")
        self.recognizer = recognizers.create(settings.recognizer)
        self.composer = composers.create(settings.composer, vocabulary)
        self._lock = threading.RLock()
        self._counts: Counter[str] = Counter()
        self.refit()

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> SignService:
        settings = settings or get_settings()
        vocab = Vocabulary.from_file(settings.path(settings.vocabulary_file))
        return cls(settings, vocab, SampleStore(settings.path(settings.samples_dir)))

    def _aspect(self, aspect: float | None) -> float:
        return aspect or self.settings.features.default_aspect

    # --- training data -----------------------------------------------------------------------------------
    def _example(self, s: StoredSample) -> Example:
        feats = clip_features(s.frames, self.settings.features.left_handed, self._aspect(s.aspect))
        spans = segment.whole(feats, self.settings.segmentation)
        if spans:
            a, b = spans[0]
            feats = feats[a:b]
        return Example(gloss=s.info.gloss, features=feats, signer=s.info.signer, sample_id=s.info.id)

    def examples(self) -> list[Example]:
        return [self._example(s) for s in self.store.all() if s.info.gloss in self.vocabulary]

    def refit(self) -> None:
        with self._lock:
            examples = self.examples()
            self.recognizer.fit(examples)
            self._counts = Counter(e.gloss for e in examples)

    def add_sample(self, sample: SampleIn) -> SampleInfo:
        if sample.gloss not in self.vocabulary:
            raise ValueError(f"gloss {sample.gloss!r} is not in the vocabulary; add it to config/vocabulary.yaml")
        if sample.locale:
            resolve_sign_locale(sample.locale, self.locale)
        info = self.store.add(sample)
        self.refit()
        return info

    def sample_detail(self, sample_id: str) -> SampleDetail | None:
        s = self.store.get(sample_id)
        if s is None:
            return None
        aspect = self._aspect(s.aspect)
        feats = clip_features(s.frames, self.settings.features.left_handed, aspect)
        spans = segment.whole(feats, self.settings.segmentation)
        start, end = spans[0] if spans else (0, len(s.frames))
        entry = self.vocabulary.get(s.info.gloss)
        return SampleDetail(**s.info.model_dump(), text=entry.text if entry else None, aspect=aspect,
                            start=start, end=end, clip=s.frames)

    def delete_sample(self, sample_id: str) -> bool:
        deleted = self.store.delete(sample_id)
        if deleted:
            self.refit()
        return deleted

    def vocabulary_info(self) -> VocabularyResponse:
        with self._lock:
            counts = dict(self._counts)
        signs = [VocabularyEntry(gloss=s.gloss, text=s.text, kind=s.kind, topic=s.topic,
                                 samples=counts.get(s.gloss, 0)) for s in self.vocabulary]
        return VocabularyResponse(locale=self.locale, signs=signs, trained_glosses=sum(1 for c in counts.values() if c),
                                  total_samples=sum(counts.values()))

    # --- recognition -------------------------------------------------------------------------------------
    def _allowed(self, mode: str, glosses: list[str] | None = None) -> set[str] | None:
        allowed = {s.gloss for s in self.vocabulary if s.kind in SPELL_KINDS} if mode == "spell" else None
        if glosses is not None:
            unknown = sorted(g for g in glosses if g not in self.vocabulary)
            if unknown:
                raise ValueError(f"not in the vocabulary: {', '.join(unknown)}")
            allowed = set(glosses) if allowed is None else allowed & set(glosses)
        return allowed

    def _to_sign(self, candidates: list[Candidate], distance: float | None, start: float, end: float,
                 top_n: int | None = None) -> RecognizedSign:
        cfg = self.settings.recognizer
        best = candidates[0] if candidates else None
        too_far = cfg.max_distance is not None and distance is not None and distance > cfg.max_distance
        ok = best is not None and best.confidence >= cfg.min_confidence and not too_far
        entry = self.vocabulary.get(best.gloss) if ok else None
        return RecognizedSign(
            gloss=best.gloss if ok else composers.UNKNOWN,
            text=entry.text if entry else None,
            kind=entry.kind if entry else None,
            confidence=best.confidence if best else 0.0,
            start_ms=round(start, 1), end_ms=round(end, 1),
            alternatives=candidates[: top_n or cfg.top_n],
        )

    def recognize(self, request: SignInRequest) -> SignInResponse:
        locale = resolve_sign_locale(request.locale, self.locale)
        warnings: list[str] = []
        if locale != self.locale:
            warnings.append(f"samples are recorded for {self.locale}; {locale} signs may not be recognised")
        feats = clip_features(request.frames, self.settings.features.left_handed, self._aspect(request.aspect))
        cut = {"sentence": segment.signs, "single": segment.whole, "spell": segment.holds}[request.mode]
        spans = cut(feats, self.settings.segmentation)
        if not spans:
            warnings.append("no hands seen in the clip" if not np.any(feats[:, 10]) and not np.any(feats[:, 53])
                            else "no sign found: move, then hold still or lower the hands between signs")
        allowed = self._allowed(request.mode, request.glosses)
        times = [f.t for f in request.frames]
        signs: list[RecognizedSign] = []
        with self._lock:
            if not self.recognizer.glosses:
                warnings.append("no training samples yet: record some in the Train tab or POST /v1/samples")
            for a, b in spans:
                pred = self.recognizer.predict(feats[a:b], allowed)
                signs.append(self._to_sign(pred.candidates, pred.distance, times[a], times[b - 1], request.top_n))
        text = ""
        if request.compose:
            text, more = self.composer.compose(signs, locales.get(locale).language)
            warnings += more
        known = [s.confidence for s in signs if s.gloss != composers.UNKNOWN]
        return SignInResponse(
            locale=locale, glosses=[s.gloss for s in signs], signs=signs, text_de=text,
            confidence=round(min(known), 4) if known and len(known) == len(signs) else 0.0,
            recognizer=self.recognizer.name, composer=self.composer.name, warnings=warnings,
        )

    def compose(self, request: ComposeRequest) -> ComposeResponse:
        """Write a sentence from glosses the user picked one by one (no recognition involved)."""
        locale = resolve_sign_locale(request.locale, self.locale)
        signs = []
        for g in request.glosses:
            entry = self.vocabulary.get(g)
            if entry is None:
                raise ValueError(f"gloss {g!r} is not in the vocabulary")
            signs.append(RecognizedSign(gloss=g, text=entry.text, kind=entry.kind, confidence=1.0,
                                        start_ms=0.0, end_ms=0.0))
        text, warnings = self.composer.compose(signs, locales.get(locale).language)
        return ComposeResponse(locale=locale, glosses=request.glosses, text_de=text,
                               composer=self.composer.name, warnings=warnings)

    # --- evaluation --------------------------------------------------------------------------------------
    def evaluate(self) -> EvalResponse:
        """Leave-one-out over the recorded samples. With 2+ signers, leave-one-signer-out (the honest number:
        will it work for someone it has never seen?)."""
        examples = self.examples()
        signers = {e.signer for e in examples if e.signer}
        by_signer = len(signers) >= 2
        method = "leave-one-signer-out" if by_signer else "leave-one-sample-out"
        right: dict[str, list[bool]] = defaultdict(list)
        top3, confusions = [], Counter()
        rec = recognizers.create(self.settings.recognizer)
        groups = sorted(signers) if by_signer else range(len(examples))
        for g in groups:
            if by_signer:
                test = [e for e in examples if e.signer == g]
                train = [e for e in examples if e.signer != g]
            else:
                test, train = [examples[g]], examples[:g] + examples[g + 1:]
            rec.fit(train)
            for e in test:
                if e.gloss not in rec.glosses:
                    continue  # nothing to match against
                cands = rec.predict(e.features).candidates
                guess = cands[0].gloss if cands else None
                right[e.gloss].append(guess == e.gloss)
                top3.append(e.gloss in {c.gloss for c in cands[:3]})
                if guess != e.gloss:
                    confusions[(e.gloss, guess or "-")] += 1
        flat = [v for vs in right.values() for v in vs]
        return EvalResponse(
            samples=len(examples), glosses=len({e.gloss for e in examples}),
            accuracy=round(sum(flat) / len(flat), 4) if flat else None,
            top3_accuracy=round(sum(top3) / len(top3), 4) if top3 else None,
            per_gloss={g: round(sum(v) / len(v), 4) for g, v in sorted(right.items())},
            confusions=[(a, b, n) for (a, b), n in confusions.most_common(15)],
            method=method,
        )
