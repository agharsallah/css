import json

import numpy as np
import yaml

from sign_api.demo import build_clip, write_demo_clips
from sign_api.features import clip_features
from sign_api.importers.signsuisse import Signsuisse, headword
from sign_api.models import SampleIn, SignInRequest

from synth import rest_frames, sign_frames


def test_headword_drops_the_variant_number():
    assert headword("WECHSELN 2") == "WECHSELN"
    assert headword("Prämie") == "PRÄMIE"


def test_signsuisse_matches_text_variants_and_overrides(tmp_path, service):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "index_de.json").write_text(json.dumps([
        {"uid": "1", "name": "FRANCHISE", "link": "x/1"},
        {"uid": "2", "name": "WECHSELN 1", "link": "x/2"},
        {"uid": "3", "name": "WECHSELN 2", "link": "x/3"},
        {"uid": "4", "name": "WECHSELSTUBE", "link": "x/4"},
        {"uid": "5", "name": "WANN 3", "link": "x/5"},
    ]), encoding="utf-8")
    cfg = tmp_path / "ss.yaml"
    cfg.write_text(yaml.safe_dump({"names": {"WANN": ["WANN"]}, "skip": ["A", "B"], "max_variants": 4}))
    matches, missing = Signsuisse(cfg, cache).match(service)
    found = {m.gloss: [e.name for e in m.entries] for m in matches}
    assert found == {"FRANCHISE": ["FRANCHISE"], "WECHSELN": ["WECHSELN 1", "WECHSELN 2"], "WANN": ["WANN 3"]}
    assert missing == []  # A and B are skipped, not missing


def test_signsuisse_takes_the_sign_video_not_the_example(tmp_path):
    cfg = tmp_path / "ss.yaml"
    cfg.write_text(yaml.safe_dump({"site_url": "https://example.org"}))
    ss = Signsuisse(cfg, tmp_path)
    ss._get = lambda url: (b'<source src="/u/9_B.mp4#t=0.1" type="video/mp4">'
                           b'<source src="/u/9.mp4#t=0.1" type="video/mp4">')
    from sign_api.importers.signsuisse import Entry

    assert ss.video_url(Entry("9", "X", "page")) == "https://example.org/u/9.mp4"


def test_aspect_keeps_shapes_square(service):
    frames = sign_frames("CIRCLE")
    a = clip_features(frames, aspect=1.0)
    b = clip_features(frames, aspect=16 / 9)
    assert not np.allclose(a, b)  # x is scaled before normalising


def _record(service, gloss, path, signer="signsuisse", seed=0):
    service.store.add(SampleIn(gloss=gloss, signer=signer, aspect=4 / 3,
                               frames=rest_frames(5) + sign_frames(path, seed=seed) + rest_frames(5)))


def test_demo_clip_is_recognised_end_to_end(service, tmp_path):
    for gloss, path in (("FRANCHISE", "CIRCLE"), ("WECHSELN", "SWIPE"), ("WANN", "UPDOWN")):
        _record(service, gloss, path)
    service.refit()
    frames, aspect, missing = build_clip(service, ["FRANCHISE", "WECHSELN", "WANN"], jitter=0.002)
    assert missing == [] and aspect == 4 / 3
    assert all(b.t > a.t for a, b in zip(frames, frames[1:], strict=False))
    res = service.recognize(SignInRequest(frames=frames, aspect=aspect))
    assert res.glosses == ["FRANCHISE", "WECHSELN", "WANN"]


def test_write_demo_clips_reports_missing_signs(service, tmp_path):
    _record(service, "FRANCHISE", "CIRCLE")
    scenarios = tmp_path / "demo.yaml"
    scenarios.write_text(yaml.safe_dump({"scenarios": [
        {"id": "ok", "title": "ok", "glosses": ["FRANCHISE"], "german": "Franchise."},
        {"id": "gap", "title": "gap", "glosses": ["FRANCHISE", "WANN"]},
    ]}))
    index = write_demo_clips(service, scenarios, tmp_path / "out")
    assert [e["missing"] for e in index] == [[], ["WANN"]]
    assert (tmp_path / "out" / "ok.json").exists() and not (tmp_path / "out" / "gap.json").exists()


def test_demo_variant_pins_the_sample_and_reports_its_reference(service):
    _record(service, "WANN", "CIRCLE", signer="signsuisse")
    service.store.add(SampleIn(gloss="WANN", signer="signsuisse", source="signsuisse:42", aspect=4 / 3,
                               frames=rest_frames(5) + sign_frames("UPDOWN") + rest_frames(5)))
    service.refit()
    used: list[dict] = []
    frames, aspect, _ = build_clip(service, ["WANN"], variants={"WANN": "signsuisse:42"}, used=used)
    assert [(u["gloss"], u["source"], u["url"], u["text"]) for u in used] == [
        ("WANN", "signsuisse:42", "https://signsuisse.sgb-fss.ch/lexikon/42", "wann")]
    start, end = used[0]["start"], used[0]["end"]
    assert 0 < start < end <= len(frames)
    assert all(f.right_hand for f in frames[start:end])  # the segment is the sign, not the rest around it
    assert service.recognize(SignInRequest(frames=frames, aspect=aspect)).glosses == ["WANN"]
