from sign_api import segment
from sign_api.features import clip_features
from sign_api.settings import SegmentationSettings

from synth import hold_frames, rest_frames, sign_frames

CFG = SegmentationSettings()


def test_sentence_mode_cuts_at_hands_down():
    frames = rest_frames(12) + sign_frames("CIRCLE", seed=1) + rest_frames(12) + sign_frames("SWIPE", seed=2) \
        + rest_frames(12)
    spans = segment.signs(clip_features(frames), CFG)
    assert len(spans) == 2
    assert spans[0][0] >= 8 and spans[1][1] <= len(frames) - 8


def test_a_long_hold_stays_inside_the_sign_by_default():
    frames = sign_frames("SWIPE", seed=1) + hold_frames("open", 25, at=(0.8, 0.0)) + sign_frames("UPDOWN", seed=2)
    assert len(segment.signs(clip_features(frames), CFG)) == 1


def test_split_on_still_cuts_at_a_held_pause():
    frames = sign_frames("SWIPE", seed=1) + hold_frames("open", 14, at=(0.8, 0.0)) + sign_frames("UPDOWN", seed=2)
    cfg = SegmentationSettings(split_on_still=True)
    assert len(segment.signs(clip_features(frames), cfg)) == 2


def test_hands_resting_low_in_view_count_as_a_pause():
    low = hold_frames("open", 12, at=(0.0, 2.5))  # wrist on the lap, still tracked
    frames = sign_frames("SWIPE", seed=1) + low + sign_frames("UPDOWN", seed=2)
    assert len(segment.signs(clip_features(frames), CFG)) == 2


def test_spell_mode_finds_the_held_letters():
    frames = hold_frames("open", 12, at=(0, -0.2)) + sign_frames("SWIPE", n=8) + hold_frames("fist", 12, at=(0.8, 0))
    assert len(segment.holds(clip_features(frames), CFG)) == 2


def test_no_hands_no_segments():
    assert segment.signs(clip_features(rest_frames(20)), CFG) == []
    assert segment.whole(clip_features(rest_frames(20)), CFG) == []


def test_a_short_hold_or_tracking_dropout_does_not_split_a_sign():
    frames = sign_frames("SWIPE", seed=1) + hold_frames("open", 5, at=(0.8, 0.0)) + sign_frames("UPDOWN", seed=2)
    for f in frames[8:11]:
        f.right_hand = None  # tracking lost for 3 frames
    assert len(segment.signs(clip_features(frames), CFG)) == 1


def test_short_hand_dropouts_are_interpolated():
    from sign_api.features import RIGHT_HAND, fill_dropouts

    feats = clip_features(sign_frames("SWIPE"))
    gappy = feats.copy()
    gappy[5:8, RIGHT_HAND] = 0
    filled = fill_dropouts(gappy)
    assert (filled[5:8, RIGHT_HAND.start] == 1).all()
    assert abs(filled[6, RIGHT_HAND.start + 1] - feats[6, RIGHT_HAND.start + 1]) < 0.05
