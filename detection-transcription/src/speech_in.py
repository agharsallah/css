"""Speech-in: audio -> Standard German / French / Italian text + language + locale (dialect) + confidence.

One model only: openai/whisper-large-v3 (run locally through its CTranslate2 conversion,
Systran/faster-whisper-large-v3, i.e. the same weights). The STT benchmark
(research/testing-stt/REPORT.md) picked it over every Swiss German fine-tune: 17.7% WER on
Swiss German, 11.5% on French, and the only model that got every amount right.

Per request (archi-pt2 sequence diagram, steps 3 and 4):

  audio --> encoder (first 30 s, run once)
              |-> language ID       de (Swiss German, incl. lb/nl/af confusions) | fr | it | en
              '-> dialect ID        pooled encoder output -> gsw-BS | gsw-BE | gsw-VS | gsw-LU | ... (dialect_id.py)
        --> transcribe            whisper-large-v3 with the detected language + domain terms
        --> SpeechInResult        .to_response() is the step-4 answer to the orchestrator, which shows
                                  the text to the user (step 5) before forwarding it to Safety-in

Locale codes (gsw-BS, fr-CH, ...) come from the repo-wide config/locales.yaml, the same codes the TTS
catalog and the evals use. The locale only drives the dialect voice in Speech-out; the core pipeline
always works on the transcript. If the UI dialect picker sent a hint it wins over the classifier (archi-pt2 §4:
"ship the picker as the reliable default").

Usage:
  python src/speech_in.py [audio ...]   # print the step-4 response per clip (wav, mp3, webm, ...)
  python src/speech_in.py --eval        # all data/*.wav, WER + language + dialect accuracy
  python src/server.py                  # HTTP service for the orchestrator: POST /v1/speech-in
"""
from __future__ import annotations

import argparse
import logging
import io
import json
import math
import os
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import BinaryIO

# On Windows, CTranslate2 needs the cuBLAS/cuDNN DLLs from the nvidia-* pip packages on the DLL path.
_nv = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
for _sub in ("cublas", "cudnn", "cuda_nvrtc"):
    _d = _nv / _sub / "bin"
    if _d.is_dir():
        os.add_dll_directory(str(_d))
        os.environ["PATH"] = str(_d) + os.pathsep + os.environ["PATH"]

import av
import numpy as np

try:  # whisper (STT_BACKEND scribe / whisper / nemotron). A scribe-only deployment installs neither package.
    import ctranslate2
    from faster_whisper import WhisperModel
except ImportError:
    ctranslate2 = WhisperModel = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from confirm import LOW, amount_words_to_digits, flag_words, read_back
from dialect_id import DIALECT_MIN_CONF, DialectClassifier, head_path, pool, tag_from_filename
from dialect_text import TextDialectModel
from css_config import glossary, locales
from css_config.locales import for_language, get, resolve

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("speech_in")
DATA = ROOT / "data"

MODEL_NAME = "openai/whisper-large-v3"
MODEL_CT2 = os.environ.get("STT_MODEL_DIR", "Systran/faster-whisper-large-v3")  # CT2 copy of the same weights
if (ROOT / MODEL_CT2).is_dir():  # a fine-tuned model from src/finetune/export.py, relative to the project
    MODEL_CT2 = str(ROOT / MODEL_CT2)
if os.environ.get("STT_MODEL_DIR"):
    MODEL_NAME = f"{MODEL_NAME} + LoRA ({Path(MODEL_CT2).name})"
SAMPLE_RATE = 16000
MAX_AUDIO_S = 60  # sequence diagram: "audio (max 60 s)"

SUPPORTED = {"de", "fr", "it", "en"}
# Swiss German is often mis-identified as a nearby Germanic language; fold those into "de".
GERMANIC = {"de", "lb", "nl", "af", "yi", "nn", "no", "da"}
LID_MIN_CONF = 0.6
STT_MIN_CONF = 0.5  # exp(mean avg_logprob); below this the UI should insist on confirmation
LOW_WORD_SHARE = 0.1  # >= 10% unsure words: only Basel clip 01 (the dropped "nicht") on the test set
UNKNOWN_DIALECT = locales.unknown_dialect()  # "gsw": Swiss German, region not known

# Which engine transcribes (results on the 10 CSS clips: technical_report.md, results/*_css.json):
#   scribe       ElevenLabs Scribe, all languages. Closed model, the audio goes to ElevenLabs. Default for the
#                hackathon: the audio is test data and black-box STT is allowed. Needs ELEVENLABS_API_KEY.
#                whisper still runs here for language ID and dialect ID, and transcribes when Scribe fails.
#   scribe-only  ElevenLabs Scribe for everything: transcription AND language ID (its language_code). No local
#                transcription model (no whisper-large download): for a laptop. The dialect region comes from the
#                UI picker, else from the optional laptop dialect classifier (whisper-small encoder on CPU + a
#                trained head, run at the same time as Scribe: dialect_encoder.py), else from the words of the
#                transcript (dialect_text.py), else Swiss German is "gsw" (region unknown, with a suggestion).
#                Scribe down = 503.
#   whisper      openai/whisper-large-v3, open weights, runs here (Apache-2.0): the sovereign option.
#   nemotron     Flurin17 Nemotron for Swiss German only (CC-BY-NC, an 80 GB GPU job); whisper for the rest.
SCRIBE_ONLY = "scribe-only"
STT_BACKENDS = ("scribe", SCRIBE_ONLY, "whisper", "nemotron")
DEFAULT_STT_BACKEND = "scribe"


class SttUnavailable(RuntimeError):
    """No engine could transcribe (scribe-only: ElevenLabs down, refusing, or no key). The server answers 503."""


def stt_backend() -> str:
    """STT_BACKEND from the environment or detection-transcription/.env (STT_DE_BACKEND, its old name, still works)."""
    value = os.environ.get("STT_BACKEND") or os.environ.get("STT_DE_BACKEND")
    env = Path(__file__).resolve().parent.parent / ".env"
    if not value and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            name, _, rest = line.strip().partition("=")
            if name in ("STT_BACKEND", "STT_DE_BACKEND") and rest.strip():
                value = rest.strip().strip("'\"")
                break
    value = (value or DEFAULT_STT_BACKEND).lower()
    if value not in STT_BACKENDS:
        log.warning("unknown STT_BACKEND=%s (choose %s); using %s", value, "/".join(STT_BACKENDS), DEFAULT_STT_BACKEND)
        return DEFAULT_STT_BACKEND
    return value


# Who decided `dialect.locale`: the UI picker, the audio dialect classifier or the text dialect ID (dialect_text.py:
# the words of the transcript) for a gate-validated region with confidence above DIALECT_MIN_CONF, language ID
# (fr-CH, it-CH, en: no dialect to find), or nobody (gsw, region unknown; the top guess is then a suggestion).
PICKER, CLASSIFIER, TEXT, LANGUAGE, NONE = "picker", "classifier", "text", "language", "none"
DIALECT_WAIT_S = 3.0  # scribe-only: how long after Scribe's answer the classifier may still take (else: none)


@dataclass
class Dialect:
    locale: str  # config/locales.yaml code: gsw-BS | gsw-BE | gsw-VS | gsw-LU | ... | gsw (region unknown) | fr-CH | ...
    label: str
    confidence: float
    source: str  # PICKER | CLASSIFIER | LANGUAGE | NONE
    scores: dict[str, float] = field(default_factory=dict)
    guess: dict | None = None  # the classifier's top region when it ran: {locale, confidence, region_validated}
    text_guess: dict | None = None  # the text dialect ID's top region: {locale, confidence, region_validated, standard}
    suggested: dict | None = None  # region unknown: the best guess for the UI to preselect {locale, confidence, source}


@dataclass
class SpeechInResult:
    trace_id: str
    transcript: str
    language: str
    language_confidence: float
    dialect: Dialect
    stt_confidence: float
    duration_s: float
    words: list[dict] = field(default_factory=list)
    model: str = MODEL_NAME
    timings_ms: dict[str, int] = field(default_factory=dict)  # scribe-only: stt (Scribe), dialect (the classifier)

    def __post_init__(self) -> None:
        # "null Franke" -> "0 Franke": a spelled-out number before a unit is written as digits (confirm.py)
        self.transcript, self.words = amount_words_to_digits(self.transcript, self.words, self.language)

    @property
    def needs_confirmation(self) -> bool:
        rb = read_back(self.words, self.language)
        low_share = sum(w["p"] < LOW for w in self.words) / len(self.words) if self.words else 0.0
        return bool(not self.transcript or self.language_confidence < LID_MIN_CONF
                    or self.stt_confidence < STT_MIN_CONF or low_share >= LOW_WORD_SHARE
                    or (rb and rb["uncertain"]))

    def to_response(self) -> dict:
        """Step 4 of the sequence diagram: what Speech-in returns to the orchestrator.

        The orchestrator shows `text` to the user as "Did I understand you correctly?" (editable,
        step 5; always, and with more insistence when `needs_confirmation`), then sends the confirmed
        text to Safety-in. Field names follow archi-pt2's API contract.
        """
        d = self.dialect
        use_for_voice = d.confidence > DIALECT_MIN_CONF and d.locale != UNKNOWN_DIALECT
        return {
            "trace_id": self.trace_id,
            "text": self.transcript,
            "language": self.language,
            "locale": d.locale,
            "dialect": {
                "locale": d.locale,
                "label": d.label,
                "id": get(d.locale).id,
                "confidence": round(d.confidence, 3),
                "source": d.source,  # picker | classifier | language | none
                "use_for_voice": use_for_voice,
                # Detected, not picked: the UI may ask "Bärndütsch erkannt, stimmt das?" and offer the picker
                # (a picked region wins from the next recording on).
                "confirm": d.source in (CLASSIFIER, TEXT) and use_for_voice,
                "classifier": d.guess,  # what the classifier heard, also when it was not used; null = it did not run
                "text": d.text_guess,  # what the text dialect ID read in the transcript; null = it did not run
                # Region unknown (or not sure enough): the top guess, for the UI to preselect and the caller to
                # confirm ("Schweizerdeutsch – Region?"). Never used for the voice by itself. null = no guess.
                "suggested": _suggestion(d.suggested),
            },
            "stt": {
                "model": self.model,
                "confidence": round(self.stt_confidence, 3),
                "language_confidence": round(self.language_confidence, 3),
                "duration_s": round(self.duration_s, 1),
            },
            "needs_confirmation": self.needs_confirmation,
            # Step 5 aids: per-word confidence (flag "low" < 0.5, "check" < 0.7) and the amounts and
            # negations to read back to the user before the text goes on (see confirm.py).
            "words": flag_words(self.words),
            "read_back": read_back(self.words, self.language),
            "timings_ms": self.timings_ms,
        }


def _suggestion(suggested: dict | None) -> dict | None:
    if not suggested:
        return None
    loc = get(suggested["locale"])
    return {**suggested, "label": loc.label, "id": loc.id}


def load_audio(source: str | Path | bytes | BinaryIO) -> np.ndarray:
    """Decode any format ffmpeg/PyAV reads (wav, mp3, ogg, webm/opus from browsers) to 16 kHz mono float32."""
    if isinstance(source, bytes):
        source = io.BytesIO(source)
    chunks = []
    with av.open(str(source) if isinstance(source, Path) else source, mode="r") as container:
        if not container.streams.audio:
            raise ValueError("no audio stream")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
        for frame in container.decode(audio=0):
            chunks += [f.to_ndarray().reshape(-1) for f in resampler.resample(frame)]
        chunks += [f.to_ndarray().reshape(-1) for f in resampler.resample(None)]
    return np.concatenate(chunks).astype(np.float32) if chunks else np.zeros(0, np.float32)


def hinted_language(lang_hint: str | None, dialect_hint: str | None) -> str | None:
    """The language the UI fixed: `lang` (de/fr/it/en or a locale such as fr-CH), else the picker's locale
    ("French-fr-CH", "gsw-BE"). None: detect it."""
    if lang_hint and lang_hint not in SUPPORTED and (code := resolve(lang_hint)):
        lang_hint = get(code).language  # "fr-CH" -> "fr"
    if lang_hint in SUPPORTED:
        return lang_hint
    picked = resolve(dialect_hint)
    return get(picked).language if picked else None


class SpeechIn:
    def __init__(self, device: str | None = None, dialect_classifier: DialectClassifier | bool | None = None,
                 dialect_encoder=None):
        # The transcription engine (STT_BACKEND, see stt_backend()). Except in scribe-only, whisper keeps language
        # ID and dialect ID (one encoder pass), and transcribes itself when the engine is off, not configured or fails.
        self.backend = stt_backend()
        self.remote = None  # the engine's client, None = whisper transcribes
        self.remote_name = ""  # reported as stt.model
        self.remote_languages: set[str] = set()  # languages the engine transcribes; whisper does the others
        self.model = None  # whisper; None in scribe-only
        self.dialects: DialectClassifier | None = None
        # scribe-only: the laptop dialect classifier (dialect_encoder.py). `encoder` has embed(audio) -> vector; it is
        # loaded in the background (first use downloads it), so it may be None for the first requests.
        self.dialect_encoder = None
        self.dialect_encoder_name: str | None = None
        self.dialect_status = "off"  # off (no head) | loading | ready | failed
        self._pool = None  # threads that run the classifier while Scribe transcribes
        # The text dialect ID (dialect_text.py): the region from the words of the transcript, every backend. A small
        # file (models/dialect_text.npz), ~1 ms per transcript. DIALECT_TEXT=off: not loaded.
        self.text_dialects: TextDialectModel | None = None
        if os.environ.get("DIALECT_TEXT", "").lower() not in ("off", "0", "false", "no"):
            try:
                self.text_dialects = TextDialectModel.load()
            except (ValueError, OSError, KeyError) as exc:  # a broken model file: say so, stay without it
                log.error("text dialect ID off: %s", exc)
            if self.text_dialects is not None:
                log.info("text dialect ID: validated regions %s", self.text_dialects.validated_regions or "none")
        if self.backend == SCRIBE_ONLY:
            self._init_scribe_only()
            self._init_laptop_dialects(dialect_classifier, dialect_encoder)
            return
        if WhisperModel is None:
            raise RuntimeError(f"STT_BACKEND={self.backend} needs faster-whisper (pip install -r requirements.txt); "
                               f"or use STT_BACKEND={SCRIBE_ONLY}")
        device = device or ("cuda" if ctranslate2.get_cuda_device_count() else "cpu")
        self.model = WhisperModel(MODEL_CT2, device=device, compute_type="float16" if device == "cuda" else "int8")
        if dialect_classifier is None or dialect_classifier is True:
            dialect_classifier = DialectClassifier.load()
        self.dialects = dialect_classifier or None
        if self.backend == "scribe":
            from scribe_client import NAME as SCRIBE_NAME
            from scribe_client import ScribeClient, api_key

            key = api_key()
            if key:
                self.remote, self.remote_name, self.remote_languages = ScribeClient(key), SCRIBE_NAME, set(SUPPORTED)
                log.info("transcription via ElevenLabs Scribe for %s (audio leaves the server)", sorted(SUPPORTED))
            else:
                log.warning("STT_BACKEND=scribe but no ELEVENLABS_API_KEY (.env): whisper transcribes")
        elif self.backend == "nemotron":
            from nemotron_client import NAME as NEMOTRON_NAME
            from nemotron_client import NemotronClient, endpoint_url

            url = endpoint_url()
            if url:
                self.remote, self.remote_name, self.remote_languages = NemotronClient(url), NEMOTRON_NAME, {"de"}
                log.info("Swiss German transcription via Nemotron at %s", url)
            else:
                log.warning("no Nemotron endpoint (python src/nemotron_job.py serve); Swiss German uses whisper")

    def _init_laptop_dialects(self, classifier: DialectClassifier | bool | None, encoder) -> None:
        """The optional laptop dialect classifier: a head trained on whisper-small embeddings (models/
        dialect_classifier_whisper-small.npz, DIALECT_ENCODER / DIALECT_HEAD to change) and that encoder on CPU.
        No head (or DIALECT_CLASSIFIER=off): off, the region comes from the picker or stays gsw. The encoder loads in
        a background thread (the first start downloads it from Hugging Face); until it is ready, requests get none."""
        if classifier is False or os.environ.get("DIALECT_CLASSIFIER", "").lower() in ("off", "0", "false", "no"):
            return
        from concurrent.futures import ThreadPoolExecutor

        from dialect_encoder import encoder_name

        if isinstance(classifier, DialectClassifier):
            head = classifier
        else:
            try:
                name = encoder_name()
                head = DialectClassifier.load(head_path(name))
            except (ValueError, OSError) as exc:  # unknown DIALECT_ENCODER, unreadable head: say so, stay off
                log.error("dialect classifier off: %s", exc)
                self.dialect_status = "failed"
                return
            if head is None:
                log.info("no dialect head at %s: the region comes from the UI picker, else %s",
                         head_path(name), UNKNOWN_DIALECT)
                return
        self.dialects, self.dialect_encoder_name = head, head.encoder
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="dialect")
        regions = head.validated_regions
        log.info("dialect classifier: %s head, validated regions %s", head.encoder, regions or "none (gsw only)")
        if encoder is not None:
            self.dialect_encoder, self.dialect_status = encoder, "ready"
            return
        self.dialect_status = "loading"
        self._pool.submit(self._load_encoder, head.encoder)

    def _load_encoder(self, name: str) -> None:
        try:
            from dialect_encoder import WhisperEncoder

            t0 = time.perf_counter()
            self.dialect_encoder = WhisperEncoder(name)
            self.dialect_status = "ready"
            log.info("dialect encoder %s ready in %.1f s", name, time.perf_counter() - t0)
        except Exception as exc:  # not installed, no network on first use, broken download: no classifier, no crash
            self.dialect_status = "failed"
            log.error("dialect encoder %s not available (%s: %s): the region comes from the picker, else %s",
                      name, type(exc).__name__, exc, UNKNOWN_DIALECT)

    def _init_scribe_only(self) -> None:
        """No local transcription model: Scribe transcribes and identifies the language. The region comes from the UI
        picker, else from the optional laptop dialect classifier (_init_laptop_dialects), else stays "gsw"."""
        from scribe_client import NAME as SCRIBE_NAME
        from scribe_client import ScribeClient, api_key

        self.remote_name, self.remote_languages = SCRIBE_NAME, set(SUPPORTED)
        key = api_key()
        if key:
            self.remote = ScribeClient(key)
            log.info("STT_BACKEND=%s: ElevenLabs Scribe transcribes and identifies the language; no local model "
                     "(audio leaves the server)", SCRIBE_ONLY)
        else:
            log.error("STT_BACKEND=%s but no ELEVENLABS_API_KEY (.env): every request gets 503", SCRIBE_ONLY)

    @property
    def model_name(self) -> str:
        """The model that writes the text by default (/health)."""
        return self.remote_name if self.backend == SCRIBE_ONLY else MODEL_NAME

    @property
    def language_id_model(self) -> str:
        return self.remote_name if self.backend == SCRIBE_ONLY else MODEL_NAME

    def process_scribe_only(self, audio: np.ndarray, lang_hint: str | None, dialect_hint: str | None,
                            trace_id: str | None) -> SpeechInResult:
        """Scribe is told the language when the UI fixed it, else it detects it (language_code + probability)."""
        if self.remote is None:
            raise SttUnavailable("no ELEVENLABS_API_KEY")
        lang = hinted_language(lang_hint, dialect_hint)
        # The classifier runs at the same time as Scribe (it needs only the audio), so it adds no wait: ~64 ms on
        # CPU against ~1 s for Scribe. Not started when the picker already decided or the language is not German.
        started = time.perf_counter()
        embedding = None
        if self.dialect_encoder is not None and self._pool and not resolve(dialect_hint) and lang in (None, "de"):
            embedding = self._pool.submit(self._timed_embed, audio)
        try:
            text, stt_conf, words, code, prob = self.remote.transcribe_detect(audio, lang)
        except Exception as exc:  # down, 4xx/5xx after retries, bad answer: no local engine to take over
            if embedding is not None:
                embedding.cancel()
            raise SttUnavailable(f"{self.remote_name} failed: {exc}") from exc
        timings = {"stt": int((time.perf_counter() - started) * 1000)}
        if lang:
            lid_conf = 1.0
        else:
            from scribe_client import speech_in_language

            lang, lid_conf = speech_in_language(code, prob, SUPPORTED, GERMANIC)
        vector = None
        if embedding is not None and lang == "de":
            try:
                vector, timings["dialect"] = embedding.result(timeout=DIALECT_WAIT_S)
            except Exception as exc:  # slower than Scribe + DIALECT_WAIT_S, or the encoder failed: region unknown
                log.warning("trace=%s dialect classifier skipped (%s)", trace_id, type(exc).__name__)
        t0 = time.perf_counter()
        dialect = self.detect_dialect(lang, vector, dialect_hint, text=text)
        if dialect.text_guess is not None:
            timings["dialect_text"] = int((time.perf_counter() - t0) * 1000)
        return SpeechInResult(trace_id or uuid.uuid4().hex[:8], text, lang, lid_conf, dialect, stt_conf,
                              len(audio) / SAMPLE_RATE, words, model=self.remote_name, timings_ms=timings)

    def _timed_embed(self, audio: np.ndarray) -> tuple[np.ndarray, int]:
        t0 = time.perf_counter()
        vector = self.dialect_encoder.embed(audio)
        return vector, int((time.perf_counter() - t0) * 1000)

    def transcribe_remote(self, audio: np.ndarray, lang: str) -> tuple[str, float, list[dict]]:
        """The configured engine, same answer shape as transcribe(). Scribe is told the language; Nemotron is
        German-only and takes none."""
        if self.backend == "scribe":
            return self.remote.transcribe(audio, lang)
        return self.remote.transcribe(audio)

    # -- one encoder pass: language ID + dialect embedding ------------------------------------
    def analyze(self, audio: np.ndarray) -> tuple[str, float, np.ndarray]:
        """Return (language, language confidence, dialect embedding) from one pass of the encoder."""
        chunk = audio[: 30 * SAMPLE_RATE]
        feats = self.model.feature_extractor(chunk)
        n_frames = feats.shape[-1]
        feats = np.pad(feats, ((0, 0), (0, max(0, 3000 - n_frames))))[:, :3000]
        enc = self.model.encode(feats)

        probs: dict[str, float] = {}
        for token, p in self.model.model.detect_language(enc)[0]:
            code = token[2:-2]  # "<|de|>" -> "de"
            key = "de" if code in GERMANIC else code
            probs[key] = probs.get(key, 0.0) + p
        lang = max(SUPPORTED, key=lambda c: probs.get(c, 0.0))

        enc_cpu = enc.to_device(ctranslate2.Device.cpu) if enc.device != "cpu" else enc
        frames = np.array(enc_cpu, dtype=np.float32)[0]
        voiced = max(1, min(frames.shape[0], n_frames // 2))  # encoder halves the mel frame rate
        return lang, probs.get(lang, 0.0), pool(frames[:voiced])

    def detect_dialect(self, lang: str, embedding: np.ndarray | None, hint: str | None = None,
                       classifier: DialectClassifier | None = None, text: str | None = None) -> Dialect:
        """The picker wins; then language ID (no dialect outside German); then the audio classifier, then the text
        dialect ID: each reports a region only when that region passed its validation gate (dialect_id.py,
        dialect_text.py) and this clip is confident. Else gsw, with the more confident of the two guesses as a
        suggestion (`suggested`) for the UI to preselect: never used for the voice by itself."""
        if hint and (code := resolve(hint)):
            return Dialect(code, get(code).label, 1.0, PICKER)
        if lang != "de":
            code = for_language(lang)
            return Dialect(code, get(code).label, 1.0, LANGUAGE)
        clf = classifier or self.dialects
        audio = clf.predict(embedding) if clf is not None and embedding is not None else None
        guess = ({"locale": audio.tag, "confidence": round(audio.confidence, 3),
                  "region_validated": audio.tag in clf.validated_regions} if audio else None)
        model = self.text_dialects if text and text.strip() else None
        read = model.predict(text) if model is not None else None
        text_guess = ({"locale": read.tag, "confidence": round(read.confidence, 3),
                       "region_validated": read.tag in model.validated_regions, "standard": round(read.standard, 3)}
                      if read else None)
        if audio and clf.usable(audio):
            return Dialect(audio.tag, get(audio.tag).label, audio.confidence, CLASSIFIER, audio.scores, guess,
                           text_guess)
        if read and model.usable(read):
            return Dialect(read.tag, get(read.tag).label, read.confidence, TEXT, read.scores, guess, text_guess)
        # region not proven on unseen speakers/writers, or this clip unsure: a suggestion only
        candidates = [(g.confidence, g.tag, src) for g, src in ((audio, CLASSIFIER), (read, TEXT)) if g is not None]
        best = max(candidates) if candidates else None
        suggested = {"locale": best[1], "confidence": round(best[0], 3), "source": best[2]} if best else None
        return Dialect(UNKNOWN_DIALECT, get(UNKNOWN_DIALECT).label, 0.0, NONE, audio.scores if audio else {}, guess,
                       text_guess, suggested)

    def transcribe(self, audio: np.ndarray, lang: str) -> tuple[str, float, list[dict]]:
        """Return (text, clip confidence, words). Each word carries whisper's probability `p`."""
        segments, _ = self.model.transcribe(
            audio, language=lang, beam_size=5, temperature=0, vad_filter=True,
            initial_prompt=glossary.stt_prompt(lang),  # config/glossary.yaml
            condition_on_previous_text=False, word_timestamps=True,
        )
        segments = list(segments)
        text = " ".join(s.text.strip() for s in segments).strip()
        dur = sum(s.end - s.start for s in segments)
        mean_lp = sum(s.avg_logprob * (s.end - s.start) for s in segments) / dur if dur else -math.inf
        # Whisper starts each new word with a space; pieces without one ("'000" after "1") continue the
        # previous word. Merge them so "1'000" is one word, with the lowest probability of its pieces.
        words: list[dict] = []
        for w in (w for s in segments for w in (s.words or [])):
            if words and w.word.strip() and not w.word[:1].isspace():
                prev = words[-1]
                prev.update(word=prev["word"] + w.word.strip(), p=min(prev["p"], round(float(w.probability), 3)),
                            end=round(float(w.end), 2))
            elif w.word.strip():
                words.append({"word": w.word.strip(), "p": round(float(w.probability), 3),
                              "start": round(float(w.start), 2), "end": round(float(w.end), 2)})
        return text, math.exp(mean_lp) if segments else 0.0, words

    def process(self, audio: np.ndarray | str | Path | bytes | BinaryIO, lang_hint: str | None = None,
                dialect_hint: str | None = None, trace_id: str | None = None,
                classifier: DialectClassifier | None = None) -> SpeechInResult:
        if not isinstance(audio, np.ndarray):
            audio = load_audio(audio)
        audio = audio[: MAX_AUDIO_S * SAMPLE_RATE]
        if self.backend == SCRIBE_ONLY:
            return self.process_scribe_only(audio, lang_hint, dialect_hint, trace_id)
        lang, lid_conf, emb = self.analyze(audio)
        if hinted := hinted_language(lang_hint, dialect_hint):  # the UI fixed the language (lang or picker)
            lang, lid_conf = hinted, 1.0
        model_used = MODEL_NAME
        if self.remote is not None and lang in self.remote_languages:
            try:
                text, stt_conf, words = self.transcribe_remote(audio, lang)
                model_used = self.remote_name
            except Exception as exc:  # endpoint down, job stopped or API error: keep answering with whisper
                log.warning("%s failed (%s); using whisper", self.remote_name, exc)
                text, stt_conf, words = self.transcribe(audio, lang)
                model_used = f"{MODEL_NAME} ({self.remote_name} unavailable)"
        else:
            text, stt_conf, words = self.transcribe(audio, lang)
        dialect = self.detect_dialect(lang, emb, dialect_hint, classifier, text=text)
        return SpeechInResult(trace_id or uuid.uuid4().hex[:8], text, lang, lid_conf, dialect, stt_conf,
                              len(audio) / SAMPLE_RATE, words, model=model_used)


def load_references() -> dict[int, dict]:
    """Reference texts from data/data_description.md: the "Kundenfrage" quotes (Standard German, French for 03/04)."""
    import re

    text = (DATA / "data_description.md").read_text(encoding="utf-8")
    refs = {}
    for block in re.split(r"\n## ", text)[1:]:
        num = int(block.split(".", 1)[0])
        fr = re.search(r"\*\*Kundenfrage \(FR\):\*\* „(.+?)“", block)
        de = re.search(r"\*\*Kundenfrage:\*\* „(.+?)“", block)
        refs[num] = {"ref": (fr or de).group(1), "lang": "fr" if fr else "de"}
    return refs


def normalize(s: str, lang: str = "de") -> str:
    """Lowercase, strip punctuation, and write numbers as digits so "dreihundert" == "300"."""
    import re
    import string

    from text_to_num import alpha2digit

    s = s.lower().replace("’", "").replace("'", " ").replace("ß", "ss")
    s = re.sub(r"(\d)[’' .](\d{3})(?!\d)", r"\1\2", s)  # 1’000, 1'000, 1 000, 1.000 (Scribe) -> 1000; 12.50 stays
    s = re.sub(r"pour cent|prozent|%", " PCT ", s)
    s = alpha2digit(s, lang).replace("PCT", "prozent")
    s = s.translate(str.maketrans({c: " " for c in string.punctuation + "„“«»–—…"}))
    return re.sub(r"\s+", " ", s).strip()


def evaluate(speech: SpeechIn) -> None:
    """Score all data/*.wav: language ID, WER, dialect ID.

    Dialect accuracy uses the saved classifier (src/dialect_id.py train). It never trains on these
    clips, so they are a held-out test. Without a validated classifier every clip is gsw (region unknown).
    """
    import jiwer

    refs = load_references()
    wavs = sorted(DATA.glob("*.wav"))
    analysed = []
    for wav in wavs:
        audio = load_audio(wav)
        lang, lid, emb = speech.analyze(audio)
        analysed.append((wav, audio, lang, lid, emb))

    rows = []
    for wav, audio, lang, lid, emb in analysed:
        dialect = speech.detect_dialect(lang, emb)
        text, stt_conf, words = speech.transcribe(audio, lang)
        num = int(wav.name[:2])
        ref, ref_lang = refs[num]["ref"], refs[num]["lang"]
        m = jiwer.process_words(normalize(ref, ref_lang), normalize(text, ref_lang))
        expected_tag = tag_from_filename(wav) or for_language(ref_lang)
        rows.append({
            "file": wav.name, "lang": lang, "expected_lang": ref_lang, "lid_conf": lid,
            "dialect": dialect.locale, "dialect_conf": dialect.confidence, "expected_dialect": expected_tag,
            "dialect_scores": dialect.scores, "stt_confidence": stt_conf, "wer": m.wer,
            "errors": m.substitutions + m.deletions + m.insertions,
            "ref_words": m.hits + m.substitutions + m.deletions, "reference": ref, "hypothesis": text, "words": words,
        })
        r = rows[-1]
        mark = "ok" if r["dialect"] == expected_tag else f"✗ expected {expected_tag}"
        print(f"{wav.name:28s} lang={lang} ({lid:.2f})  dialect={dialect.locale} ({dialect.confidence:.2f}) {mark}  "
              f"WER={m.wer:6.1%}  stt_conf={stt_conf:.2f}\n    {text}", flush=True)

    def wer(sel):
        n = sum(r["ref_words"] for r in sel)
        return sum(r["errors"] for r in sel) / n if n else None

    swiss = [r for r in rows if r["expected_lang"] == "de"]
    summary = {
        "model": MODEL_NAME,
        "lid_accuracy": sum(r["lang"] == r["expected_lang"] for r in rows) / len(rows),
        "dialect_accuracy_all": sum(r["dialect"] == r["expected_dialect"] for r in rows) / len(rows),
        "dialect_accuracy_swissgerman": sum(r["dialect"] == r["expected_dialect"] for r in swiss) / len(swiss),
        "dialect_confident_share": sum(r["dialect_conf"] > DIALECT_MIN_CONF for r in swiss) / len(swiss),
        "wer_all": wer(rows), "wer_de": wer(swiss), "wer_fr": wer([r for r in rows if r["expected_lang"] == "fr"]),
        "wer_by_dialect": {t: wer([r for r in swiss if r["expected_dialect"] == t])
                           for t in sorted({r["expected_dialect"] for r in swiss})},
    }
    print(json.dumps(summary, indent=2))
    out = ROOT / "wer_results_speech_in.json"
    out.write_text(json.dumps({"summary": summary, "files": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wavs", nargs="*")
    ap.add_argument("--eval", action="store_true", help="score data/*.wav against data_description.md")
    ap.add_argument("--lang", help="language hint from the UI (de/fr/it/en or a locale such as fr-CH)")
    ap.add_argument("--dialect", help="locale from the UI picker (gsw-BS, gsw-BE, gsw-VS, gsw-LU, fr-CH, ...)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    speech = SpeechIn()
    if args.eval:
        return evaluate(speech)
    for wav in [Path(p) for p in args.wavs] or sorted(DATA.glob("*.wav")):
        payload = speech.process(wav, lang_hint=args.lang, dialect_hint=args.dialect).to_response()
        print(json.dumps({"file": wav.name, **payload}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
