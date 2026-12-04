import numpy as np

from sign_api.features import FEATURE_SIZE, clip_features, hand_speed, hands_present, resample

from synth import rest_frames, sign_frames


def test_features_do_not_depend_on_where_the_signer_sits_or_their_size():
    near = clip_features(sign_frames("CIRCLE", cx=0.5, cy=0.45, width=0.3, seed=1))
    far = clip_features(sign_frames("CIRCLE", cx=0.3, cy=0.6, width=0.15, seed=1))
    assert near.shape == (20, FEATURE_SIZE)
    assert np.abs(near - far).max() < 0.15


def test_missing_hand_is_flagged_not_guessed():
    feats = clip_features(rest_frames(3))
    assert not hands_present(feats).any()


def test_left_handed_mirrors_onto_the_right_hand():
    frames = sign_frames("SWIPE")
    for f in frames:
        f.left_hand, f.right_hand = f.right_hand, None
    feats = clip_features(frames, left_handed=True)
    assert (feats[:, 10] == 1).all()  # dominant-hand slot is filled


def test_hand_speed_is_zero_when_still_and_positive_when_moving():
    moving = hand_speed(clip_features(sign_frames("SWIPE")))
    assert moving[1:].mean() > 0.03
    assert hand_speed(clip_features(rest_frames(5))).max() == 0


def test_resample_keeps_ends():
    seq = np.arange(10, dtype=float).reshape(5, 2)
    out = resample(seq, 9)
    assert out.shape == (9, 2)
    assert np.allclose(out[0], seq[0]) and np.allclose(out[-1], seq[-1])
