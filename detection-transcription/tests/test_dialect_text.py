"""The text dialect ID (dialect_text.py) and how Speech-in uses it, offline: a tiny hand-made corpus, a faked Scribe.

What must hold: a region is reported only when it passed the gate and the transcript is confident; otherwise the
region stays unknown (gsw) and the top guess is a suggestion; the picker wins and the audio classifier, when usable,
comes first; a transcript in Standard German suggests nothing confidently. Training groups writers in folds.
Run: python -m pytest tests -q
"""

import sys
from pathlib import Path

import numpy as np
import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

import dialect_id  # noqa: E402
import dialect_text  # noqa: E402
import scribe_client  # noqa: E402
import speech_in  # noqa: E402
from css_config import locales  # noqa: E402

UNKNOWN = locales.unknown_dialect()
AUDIO = np.zeros(16000 * 2, np.float32)
STD = dialect_text.STANDARD

# Made-up sentences with the textbook cue of each region (not from any test set)
CORPUS = {
    "gsw-BE": ["dr aube Ma isch süber cho u het gseit", "mir si o aube dert gsi u hei gluegt", "är het aui gfragt u ou"],
    "gsw-ZH": ["er hät nöd welle cho und hät gseit", "mir händ nöd gwüsst was er hät", "sie hät öis nöd gfröget"],
    "gsw-VS": ["wier sii gsii und hent gredut", "äs ischt schiinu gsii wier hent", "dü bischt gsii und hescht"],
    STD: ["die versicherung zahlt die rechnung nicht", "ich habe eine frage zur franchise", "wir haben das gelesen"],
}


def toy_model(validated: list[str] | None = None, temperature: float = 0.3) -> dialect_text.TextDialectModel:
    texts = [t for ts in CORPUS.values() for t in ts]
    labels = [lab for lab, ts in CORPUS.items() for _ in ts]
    m = dialect_text.TextDialectModel.fit(texts, labels, sorted(CORPUS), max_features=5000)
    m.temperature = temperature
    m.metrics = {"validated_regions": ["gsw-BE", "gsw-ZH", "gsw-VS"] if validated is None else validated}
    return m


def scribe_body(text: str, code: str = "deu") -> dict:
    words = [{"text": w, "type": "word", "start": 0.0, "end": 0.3, "logprob": -0.01} for w in text.split()]
    return {"language_code": code, "language_probability": 0.97, "text": text, "words": words}


@pytest.fixture
def build(monkeypatch, tmp_path):
    """build(text model, transcript) -> SpeechIn in scribe-only mode with that text model and no audio head."""
    monkeypatch.setenv("STT_BACKEND", "scribe-only")
    monkeypatch.setenv("DIALECT_HEAD", str(tmp_path / "no-head.npz"))
    monkeypatch.setattr(scribe_client, "api_key", lambda: "k")

    def make(model, text="Was isch d Franchise?", classifier=False, encoder=None):
        monkeypatch.setattr(scribe_client.ScribeClient, "_post", lambda self, data, lang, filename="a.wav":
                            scribe_body(text))
        s = speech_in.SpeechIn(dialect_classifier=classifier, dialect_encoder=encoder)
        s.text_dialects = model
        return s

    return make


# ---------- the model ----------


def test_features_are_words_and_character_ngrams():
    f = dialect_text.features("Süber!")
    assert dialect_text._h("w:süber") in f and dialect_text._h(" sü") in f and dialect_text._h("ber ") in f
    assert dialect_text.features("123 !!") == {}


def test_each_region_is_read_from_its_cues():
    m = toy_model()
    assert m.predict("u dr Ma isch aube süber cho").tag == "gsw-BE"
    assert m.predict("er hät nöd gwüsst").tag == "gsw-ZH"
    assert m.predict("wier sii gsii").tag == "gsw-VS"


def test_standard_german_is_a_sink_not_a_region():
    g = toy_model().predict("Die Versicherung zahlt die Rechnung nicht")
    assert g.tag != STD and g.standard > 0.5 and g.confidence < 0.5


def test_a_region_is_usable_only_when_validated_and_confident():
    m = toy_model(validated=["gsw-ZH"])
    be = m.predict("u dr Ma isch aube süber cho")
    assert be.confidence > dialect_id.DIALECT_MIN_CONF and not m.usable(be)  # BE did not pass the gate
    assert m.usable(m.predict("er hät nöd gwüsst"))
    unsure = dialect_id.DialectGuess("gsw-ZH", 0.6, {})
    assert not m.usable(unsure)


def test_save_and_load_keep_the_model(tmp_path):
    m = toy_model()
    path = m.save(tmp_path / "m.npz")
    again = dialect_text.TextDialectModel.load(path)
    assert again.tags == m.tags and again.validated_regions == m.validated_regions
    assert again.predict("er hät nöd gwüsst").tag == "gsw-ZH"
    assert dialect_text.TextDialectModel.load(tmp_path / "missing.npz") is None


def test_writer_folds_never_split_a_writer():
    rows = [{"dialect": d, "writer": f"{d}-{i % 7}"} for d in ("gsw-BE", "gsw-ZH") for i in range(70)]
    folds = dialect_text.writer_folds(rows)
    by_writer = {}
    for r, f in zip(rows, folds):
        by_writer.setdefault(r["writer"], set()).add(f)
    assert all(len(fs) == 1 for fs in by_writer.values()) and len(set(folds)) == dialect_id.FOLDS


def test_wikitext_is_stripped_to_running_text():
    raw = ("{{Dialekt|Berndeutsch|Bärndütsch|Bärndütsch}}'''Bärn''' isch d [[Bundesstadt|Houptstadt]] "
           "<ref>x</ref>vor [[Schwyz]].\n== Gschicht ==\n[[Kategorie:Stadt]]")
    assert dialect_text.strip_wikitext(raw) == "Bärn isch d Houptstadt vor Schwyz."


def test_chunks_follow_sentences_and_are_capped():
    import random

    text = " ".join(f"Das isch dr Satz nummer {w} mit es paar Wörter." for w in "abcdefghijklmnopqrstuvwxyz")
    out = dialect_text.chunks(text, random.Random(0), limit=3)
    assert len(out) == 3 and all(dialect_text.CHUNK_WORDS[0] <= len(c.split()) <= dialect_text.CHUNK_WORDS[1]
                                 for c in out)


def test_the_committed_model_loads_and_passes_its_own_gate_rules():
    m = dialect_text.TextDialectModel.load()
    assert m is not None, "models/dialect_text.npz is committed"
    assert STD in m.tags and set(m.validated_regions) <= set(m.regions)
    for t in m.validated_regions:  # every reported region passed on held-out writers
        r = m.metrics["regions"][t]
        assert r["confident"] >= dialect_id.MIN_CONFIDENT and r["confident_precision"] >= dialect_id.MIN_PRECISION
        assert m.metrics["writers"][t] >= dialect_id.MIN_SPEAKERS


# ---------- Speech-in ----------


def test_a_confident_validated_region_from_the_text_drives_the_voice(build):
    body = build(toy_model(), "Er hät nöd gwüsst, was er hät").process(AUDIO).to_response()
    d = body["dialect"]
    assert body["locale"] == "gsw-ZH" and d["source"] == "text" and d["use_for_voice"] and d["confirm"]
    assert d["text"]["locale"] == "gsw-ZH" and d["text"]["region_validated"] and d["suggested"] is None
    assert "dialect_text" in body["timings_ms"]


def test_an_unvalidated_region_is_only_a_suggestion(build):
    body = build(toy_model(validated=["gsw-ZH"]), "u dr Ma isch aube süber cho").process(AUDIO).to_response()
    d = body["dialect"]
    assert body["locale"] == UNKNOWN and d["source"] == "none" and not d["use_for_voice"] and not d["confirm"]
    assert d["suggested"]["locale"] == "gsw-BE" and d["suggested"]["source"] == "text"
    assert d["suggested"]["label"] == locales.get("gsw-BE").label and d["suggested"]["id"] == locales.get("gsw-BE").id


def test_low_confidence_stays_region_unknown_with_a_suggestion(build):
    body = build(toy_model(temperature=50.0), "er hät nöd gwüsst").process(AUDIO).to_response()
    assert body["locale"] == UNKNOWN and body["dialect"]["suggested"]["locale"] == "gsw-ZH"
    assert body["dialect"]["suggested"]["confidence"] < dialect_id.DIALECT_MIN_CONF


def test_the_picker_wins_over_the_text(build):
    body = build(toy_model(), "er hät nöd gwüsst").process(AUDIO, dialect_hint="Bern").to_response()
    assert body["locale"] == "gsw-BE" and body["dialect"]["source"] == "picker" and body["dialect"]["text"] is None


def test_french_is_not_read_for_a_region(build, monkeypatch):
    s = build(toy_model())
    monkeypatch.setattr(scribe_client.ScribeClient, "_post", lambda self, d, lang, filename="a.wav":
                        scribe_body("Qu'est-ce que la franchise ?", "fra"))
    body = s.process(AUDIO).to_response()
    assert body["locale"] == "fr-CH" and body["dialect"]["text"] is None and body["dialect"]["suggested"] is None


def test_a_usable_audio_classifier_comes_before_the_text(build):
    class Encoder:
        def embed(self, audio):
            return np.ones(4, np.float32)

    tags = ["gsw-BE", "gsw-BS", "gsw-VS"]
    logits = np.log(np.array([0.05, 0.9, 0.05], np.float32))
    head = dialect_id.DialectClassifier(tags, np.zeros((4, 3), np.float32), logits, np.zeros(4, np.float32),
                                        np.ones(4, np.float32), 1.0, {"validated": True, "encoder": "whisper-small"})
    body = build(toy_model(), "er hät nöd gwüsst", classifier=head, encoder=Encoder()).process(AUDIO).to_response()
    assert body["locale"] == "gsw-BS" and body["dialect"]["source"] == "classifier"
    assert body["dialect"]["text"]["locale"] == "gsw-ZH"  # still reported, for the trace


def test_without_a_text_model_nothing_changes(build):
    body = build(None, "er hät nöd gwüsst").process(AUDIO).to_response()
    assert body["locale"] == UNKNOWN and body["dialect"]["text"] is None and body["dialect"]["suggested"] is None


def test_dialect_text_off_does_not_load_the_model(monkeypatch, tmp_path):
    monkeypatch.setenv("STT_BACKEND", "scribe-only")
    monkeypatch.setenv("DIALECT_TEXT", "off")
    monkeypatch.setenv("DIALECT_HEAD", str(tmp_path / "no-head.npz"))
    monkeypatch.setattr(scribe_client, "api_key", lambda: "k")
    assert speech_in.SpeechIn(dialect_classifier=False).text_dialects is None
