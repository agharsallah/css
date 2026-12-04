from sign_api.features import clip_features
from sign_api.recognizers import Example, create
from sign_api.settings import RecognizerSettings

from synth import PATHS, sign_frames


def _examples(seeds):
    return [Example(gloss=p, features=clip_features(sign_frames(p, seed=s, n=18 + s % 5)))
            for p in PATHS for s in seeds]


def test_dtw_knn_recognises_unseen_repetitions_at_another_speed_and_place():
    rec = create(RecognizerSettings())
    rec.fit(_examples(range(4)))
    for path in PATHS:
        query = clip_features(sign_frames(path, seed=99, n=30, cx=0.35, width=0.2))
        pred = rec.predict(query)
        assert pred.candidates[0].gloss == path
        assert pred.candidates[0].confidence > 0.5


def test_allowed_restricts_the_candidates():
    rec = create(RecognizerSettings())
    rec.fit(_examples(range(2)))
    pred = rec.predict(clip_features(sign_frames("CIRCLE", seed=5)), allowed={"SWIPE"})
    assert [c.gloss for c in pred.candidates] == ["SWIPE"]


def test_untrained_recognizer_returns_nothing():
    rec = create(RecognizerSettings())
    rec.fit([])
    assert rec.predict(clip_features(sign_frames("CIRCLE"))).candidates == []


def test_unknown_recognizer_name_is_a_clear_error():
    import pytest

    with pytest.raises(ValueError, match="dtw_knn"):
        create(RecognizerSettings(name="nope"))
