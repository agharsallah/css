"""The laptop dialect classifier in STT_BACKEND=scribe-only, offline: a fake encoder, a hand-made head, a faked Scribe.

What Speech-in must do with it (dialect_id.py, the validation gate): report a region only for a gate-validated
region above DIALECT_MIN_CONF, keep the picker first, run the classifier while Scribe transcribes, and behave exactly
as before when there is no head. Also the training side: the per-region gate and the training card.
Run: python -m pytest tests -q
"""

import asyncio
import json
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

import dialect_encoder  # noqa: E402
import dialect_id  # noqa: E402
import scribe_client  # noqa: E402
import speech_in  # noqa: E402
from css_config import locales  # noqa: E402

UNKNOWN = locales.unknown_dialect()
TAGS = ["gsw-BE", "gsw-BS", "gsw-VS"]
AUDIO = np.zeros(16000 * 2, np.float32)


def scribe_body(text: str = "Was isch d Franchise?", code: str = "deu") -> dict:
    words = [{"text": w, "type": "word", "start": 0.0, "end": 0.3, "logprob": -0.01} for w in text.split()]
    return {"language_code": code, "language_probability": 0.97, "text": text, "words": words}


def head(confidence: float, top: str = "gsw-BS", validated: bool = True, regions: list[str] | None = None
         ) -> dialect_id.DialectClassifier:
    """A head whose answer for any embedding is `top` with exactly `confidence` (the others share the rest)."""
    k = len(TAGS)
    logits = np.full(k, np.log((1 - confidence) / (k - 1)), np.float32)
    logits[TAGS.index(top)] = np.log(confidence)
    d = 4
    metrics = {"validated": validated, "encoder": "whisper-small",
               "validated_regions": TAGS if regions is None else regions}
    return dialect_id.DialectClassifier(TAGS, np.zeros((d, k), np.float32), logits, np.zeros(d, np.float32),
                                        np.ones(d, np.float32), 1.0, metrics)


def wait_for(condition, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


class FakeEncoder:
    def __init__(self, fail: bool = False):
        self.calls, self.fail = 0, fail

    def embed(self, audio):
        self.calls += 1
        if self.fail:
            raise RuntimeError("encoder broke")
        return np.ones(4, np.float32)


@pytest.fixture
def build(monkeypatch, tmp_path):
    """build(classifier, encoder, answer) -> SpeechIn in scribe-only mode with the laptop classifier wired in."""
    monkeypatch.setenv("STT_BACKEND", "scribe-only")
    monkeypatch.delenv("DIALECT_CLASSIFIER", raising=False)
    monkeypatch.setenv("DIALECT_HEAD", str(tmp_path / "no-head.npz"))
    monkeypatch.setattr(scribe_client, "api_key", lambda: "k")

    def make(classifier=None, encoder=None, answer=None, post=None):
        def default_post(self, data, lang, filename="audio.wav"):
            return answer or scribe_body()

        monkeypatch.setattr(scribe_client.ScribeClient, "_post", post or default_post)
        return speech_in.SpeechIn(dialect_classifier=classifier, dialect_encoder=encoder)

    return make


# ---------- Speech-in behaviour ----------


def test_no_head_is_todays_behaviour(build):
    s = build()  # DIALECT_HEAD points at a file that does not exist
    body = s.process(AUDIO).to_response()
    assert s.dialects is None and s.dialect_encoder is None and s.dialect_status == "off"
    assert body["locale"] == UNKNOWN and body["dialect"]["source"] == "none"
    assert body["dialect"]["use_for_voice"] is False and body["dialect"]["confirm"] is False
    assert body["dialect"]["classifier"] is None and "dialect" not in body["timings_ms"]


def test_a_confident_validated_region_is_reported(build):
    enc = FakeEncoder()
    body = build(head(0.92), enc).process(AUDIO).to_response()
    d = body["dialect"]
    assert body["locale"] == "gsw-BS" and d["locale"] == "gsw-BS" and d["source"] == "classifier"
    assert d["confidence"] == pytest.approx(0.92, abs=1e-3) and d["use_for_voice"] is True
    assert d["confirm"] is True and d["id"] == locales.get("gsw-BS").id
    assert d["classifier"] == {"locale": "gsw-BS", "confidence": 0.92, "region_validated": True}
    assert enc.calls == 1 and "dialect" in body["timings_ms"] and "stt" in body["timings_ms"]


def test_low_confidence_stays_region_unknown(build):
    body = build(head(0.6), FakeEncoder()).process(AUDIO).to_response()
    d = body["dialect"]
    assert body["locale"] == UNKNOWN and d["source"] == "none" and d["use_for_voice"] is False
    assert d["confirm"] is False and d["classifier"]["locale"] == "gsw-BS" and d["classifier"]["confidence"] == 0.6


def test_a_region_that_failed_the_gate_stays_region_unknown(build):
    clf = head(0.95, top="gsw-VS", regions=["gsw-BE", "gsw-BS"])  # VS: not validated on held-out speakers
    body = build(clf, FakeEncoder()).process(AUDIO).to_response()
    assert body["locale"] == UNKNOWN and body["dialect"]["source"] == "none"
    assert body["dialect"]["classifier"] == {"locale": "gsw-VS", "confidence": 0.95, "region_validated": False}


def test_an_unvalidated_classifier_reports_no_region(build):
    body = build(head(0.99, validated=False), FakeEncoder()).process(AUDIO).to_response()
    assert body["locale"] == UNKNOWN and body["dialect"]["use_for_voice"] is False


def test_the_picker_wins_and_the_classifier_is_not_run(build):
    enc = FakeEncoder()
    body = build(head(0.99, top="gsw-BS"), enc).process(AUDIO, dialect_hint="Bern").to_response()
    assert body["locale"] == "gsw-BE" and body["dialect"]["source"] == "picker"
    assert body["dialect"]["confirm"] is False and enc.calls == 0


def test_french_does_not_use_the_classifier(build):
    enc = FakeEncoder()
    body = build(head(0.99), enc, scribe_body("Qu'est-ce que la franchise ?", "fra")).process(AUDIO).to_response()
    assert body["locale"] == locales.for_language("fr") and body["dialect"]["source"] == "language"
    assert body["dialect"]["classifier"] is None


def test_a_french_language_hint_does_not_start_the_classifier(build):
    enc = FakeEncoder()
    build(head(0.99), enc, scribe_body("Bonjour", "fra")).process(AUDIO, lang_hint="fr")
    assert enc.calls == 0


def test_the_classifier_runs_while_scribe_transcribes(build):
    """The encoder waits until Scribe has started and Scribe waits until the encoder is done: only a concurrent
    run finishes (run one after the other, the first wait times out)."""
    scribe_started, embedded = threading.Event(), threading.Event()

    class WaitingEncoder:
        def embed(self, audio):
            assert scribe_started.wait(5), "the classifier did not run while Scribe was transcribing"
            embedded.set()
            return np.ones(4, np.float32)

    def post(self, data, lang, filename="audio.wav"):
        scribe_started.set()
        assert embedded.wait(5), "Scribe waited for nothing"
        return scribe_body()

    body = build(head(0.9), WaitingEncoder(), post=post).process(AUDIO).to_response()
    assert body["locale"] == "gsw-BS"


def test_a_failing_encoder_means_region_unknown_not_an_error(build):
    body = build(head(0.99), FakeEncoder(fail=True)).process(AUDIO).to_response()
    assert body["locale"] == UNKNOWN and body["dialect"]["source"] == "none" and body["text"]


def test_a_slow_encoder_is_not_waited_for(build, monkeypatch):
    monkeypatch.setattr(speech_in, "DIALECT_WAIT_S", 0.05)
    release = threading.Event()

    class SlowEncoder:
        def embed(self, audio):
            release.wait(5)
            return np.ones(4, np.float32)

    body = build(head(0.99), SlowEncoder()).process(AUDIO).to_response()
    release.set()
    assert body["locale"] == UNKNOWN and "dialect" not in body["timings_ms"]


def test_dialect_classifier_off_switch(build, monkeypatch):
    monkeypatch.setenv("DIALECT_CLASSIFIER", "off")
    s = build(None, FakeEncoder())
    assert s.dialects is None and s.process(AUDIO).to_response()["dialect"]["source"] == "none"


def test_a_head_on_disk_is_loaded_and_its_encoder_loaded_in_the_background(build, monkeypatch, tmp_path):
    path = tmp_path / "dialect_classifier_whisper-small.npz"
    head(0.9).save(path)
    monkeypatch.setenv("DIALECT_HEAD", str(path))
    loaded = threading.Event()

    class FakeWhisperEncoder(FakeEncoder):
        def __init__(self, name):
            super().__init__()
            assert name == "whisper-small"
            loaded.set()

    monkeypatch.setattr(dialect_encoder, "WhisperEncoder", FakeWhisperEncoder)
    s = build()
    assert loaded.wait(5) and wait_for(lambda: s.dialect_status != "loading")
    assert s.dialect_status == "ready" and s.process(AUDIO).to_response()["locale"] == "gsw-BS"


def test_an_encoder_that_cannot_load_leaves_the_region_to_the_picker(build, monkeypatch, tmp_path):
    path = tmp_path / "head.npz"
    head(0.9).save(path)
    monkeypatch.setenv("DIALECT_HEAD", str(path))

    def no_network(name):
        raise OSError("no network")

    monkeypatch.setattr(dialect_encoder, "WhisperEncoder", no_network)
    s = build()
    assert wait_for(lambda: s.dialect_status != "loading")
    assert s.dialect_status == "failed" and s.process(AUDIO).to_response()["locale"] == UNKNOWN


def test_health_reports_the_classifier(build):
    import server

    s = build(head(0.9, regions=["gsw-BS"]), FakeEncoder())
    server.state["speech"] = s
    try:
        out = {}

        async def send(m):
            if m["type"] == "http.response.body":
                out["body"] = m["body"]

        async def receive():
            return {"type": "http.request", "body": b""}

        scope = {"type": "http", "method": "GET", "path": "/health", "raw_path": b"/health", "query_string": b"",
                 "headers": [], "http_version": "1.1", "scheme": "http", "server": ("t", 80), "client": ("t", 1),
                 "root_path": "", "asgi": {"version": "3.0"}}
        asyncio.run(server.app(scope, receive, send))
        body = json.loads(out["body"])
    finally:
        server.state["speech"] = None
    assert body["dialect_classifier"] is True and body["dialect_status"] == "ready"
    assert body["dialect_regions_validated"] == ["gsw-BS"] and body["dialect_encoder"] == "whisper-small"


# ---------- the encoder (no download: a fake whisper model) ----------


class FakeWhisper:
    def __init__(self):
        self.shapes = []

    def feature_extractor(self, audio):
        return np.ones((80, len(audio) // 160 + 1), np.float32)  # whisper's 10 ms hop, plus one frame

    def encode(self, feats):
        self.shapes.append(feats.shape)
        return np.ones((1, feats.shape[1] // 2, 6), np.float32)


def test_encoder_reads_the_clip_itself_not_a_padded_30_s_window():
    enc = object.__new__(dialect_encoder.WhisperEncoder)
    enc.model = FakeWhisper()
    v = enc.embed(np.zeros(16000 * 5, np.float32))
    assert enc.model.shapes == [(80, 502)]  # 501 frames, made even: not 3000
    assert v.shape == (12,)  # mean and standard deviation of 6-d frames
    enc.embed(np.zeros(16000 * 40, np.float32))
    assert enc.model.shapes[-1][1] == 1002  # capped at WINDOW_S = 10 s


def test_unknown_encoder_name_is_refused(monkeypatch):
    monkeypatch.setenv("DIALECT_ENCODER", "whisper-huge")
    with pytest.raises(ValueError):
        dialect_encoder.encoder_name()


# ---------- training: per-region gate, calibration, card ----------


def rows_and_vectors(speakers: dict[str, int], clips: int = 6, confusable: tuple[str, ...] = (), seed: int = 0):
    """Synthetic embeddings: each region a cluster; `confusable` regions share one cluster (cannot be told apart)."""
    rng = np.random.default_rng(seed)
    centres = {t: rng.normal(0, 1, 16) * 4 for t in speakers}
    for t in confusable:
        centres[t] = centres[confusable[0]]
    rows, X = [], []
    for t, n in speakers.items():
        for s in range(n):
            for c in range(clips):
                rows.append({"audio": f"{t}/{s}/{c}.wav", "dialect": t, "speaker": f"{t}-{s}"})
                X.append(centres[t] + rng.normal(0, 1, 16))
    return rows, np.array(X, np.float32)


def train_with(monkeypatch, tmp_path, speakers, confusable=()):
    rows, X = rows_and_vectors(speakers, confusable=confusable)
    manifest = tmp_path / "m.jsonl"
    manifest.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    monkeypatch.setattr(dialect_id, "embed", lambda rs, encoder: X[[rows.index(r) for r in rs]])
    monkeypatch.setenv("DIALECT_HEAD", str(tmp_path / "head.npz"))
    args = type("A", (), {"manifest": str(manifest), "per_speaker": None, "encoder": "whisper-small", "l2": 1e-2,
                          "data_note": "synthetic test vectors"})()
    dialect_id.train(args)
    return dialect_id.DialectClassifier.load(tmp_path / "head.npz")


def test_train_validates_separable_regions_and_writes_a_card(monkeypatch, tmp_path):
    clf = train_with(monkeypatch, tmp_path, {"gsw-BS": 8, "gsw-BE": 8, "gsw-VS": 8})
    assert clf.validated and clf.encoder == "whisper-small"
    assert clf.validated_regions == ["gsw-BE", "gsw-BS", "gsw-VS"]
    m = clf.metrics
    assert set(m["regions"]) == set(clf.tags) and m["confusion"]["tags"] == clf.tags
    assert 0 <= m["calibration"]["ece"] <= 1 and m["calibration"]["reliability"]
    card = (tmp_path / "head.md").read_text(encoding="utf-8")
    for needle in ("whisper-small", "Speakers per region", "Confusion matrix", "Reliability", "synthetic test vectors"):
        assert needle in card


def test_a_region_with_too_few_speakers_fails_the_whole_classifier(monkeypatch, tmp_path):
    clf = train_with(monkeypatch, tmp_path, {"gsw-BS": 8, "gsw-BE": 8, "gsw-VS": 3})
    assert not clf.validated and clf.validated_regions == []


def test_regions_that_cannot_be_told_apart_are_not_reported(monkeypatch, tmp_path):
    clf = train_with(monkeypatch, tmp_path, {"gsw-BS": 10, "gsw-BE": 10, "gsw-VS": 10, "gsw-LU": 10, "gsw-ZH": 10,
                                             "gsw-GR": 10, "gsw-SG": 10, "gsw-AG": 10},
                     confusable=("gsw-AG", "gsw-ZH"))
    gate = clf.metrics["region_gate"]
    assert "gsw-AG" not in clf.validated_regions and "gsw-ZH" not in clf.validated_regions
    assert gate["gsw-AG"] and gate["gsw-ZH"]  # each says why
    if clf.validated:  # the six distinct regions pass when the overall precision holds
        assert {"gsw-BS", "gsw-BE"} <= set(clf.validated_regions)


def test_a_head_without_a_region_list_counts_all_its_regions_when_validated():
    clf = head(0.9)
    clf.metrics.pop("validated_regions")
    assert clf.validated_regions == TAGS
    clf.metrics["validated"] = False
    assert clf.validated_regions == []


def test_calibration_of_a_perfectly_calibrated_predictor_is_near_zero():
    P = np.array([[0.8, 0.2]] * 10)
    idx = np.array([0] * 8 + [1] * 2)
    assert dialect_id.calibration(P, idx)["ece"] == pytest.approx(0.0, abs=1e-6)
