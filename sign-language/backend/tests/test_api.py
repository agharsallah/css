import pytest
from fastapi.testclient import TestClient

from sign_api.api import create_app

from synth import hold_frames, rest_frames, sign_frames, to_json

TRAIN = {"FRANCHISE": "CIRCLE", "WECHSELN": "SWIPE", "WANN": "UPDOWN"}


@pytest.fixture
def client(service):
    return TestClient(create_app(service))


def _train(client, signers=("s1", "s2")):
    for gloss, path in TRAIN.items():
        for i, signer in enumerate(signers * 2):
            frames = rest_frames(4) + sign_frames(path, seed=10 * i + len(gloss), n=18 + i) + rest_frames(4)
            r = client.post("/v1/samples", json={"gloss": gloss, "signer": signer, "frames": to_json(frames)})
            assert r.status_code == 201, r.text
    for gloss, shape in (("A", "open"), ("B", "fist")):
        for i in range(3):
            r = client.post("/v1/samples", json={"gloss": gloss, "frames": to_json(hold_frames(shape, seed=i))})
            assert r.status_code == 201


def test_end_to_end_sentence(client):
    _train(client)
    clip = (rest_frames(6) + sign_frames("CIRCLE", seed=77, n=22) + rest_frames(12)
            + sign_frames("SWIPE", seed=78, n=20) + rest_frames(12) + sign_frames("UPDOWN", seed=79, n=24)
            + rest_frames(6))
    r = client.post("/v1/sign-in", json={"locale": "DSGS", "frames": to_json(clip)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["locale"] == "sgg-CH"
    assert body["glosses"] == ["FRANCHISE", "WECHSELN", "WANN"]
    assert body["text_de"] == "Franchise wechseln wann?"
    assert body["needs_confirmation"] is True
    assert body["signs"][0]["alternatives"]


def test_spell_mode_only_matches_letters(client):
    _train(client)
    clip = hold_frames("fist", 14, seed=40) + sign_frames("SWIPE", n=8) + hold_frames("open", 14, seed=41, at=(0.8, 0))
    body = client.post("/v1/sign-in", json={"mode": "spell", "frames": to_json(clip)}).json()
    assert body["glosses"] == ["B", "A"]
    assert body["text_de"] == "Ba."


def test_without_samples_the_api_says_so(client):
    body = client.post("/v1/sign-in", json={"frames": to_json(sign_frames("CIRCLE"))}).json()
    assert any("no training samples" in w for w in body["warnings"])


def test_rejects_spoken_locales_and_unknown_glosses(client):
    frames = to_json(sign_frames("CIRCLE"))
    assert client.post("/v1/sign-in", json={"locale": "gsw-BE", "frames": frames}).status_code == 422
    assert client.post("/v1/samples", json={"gloss": "NOPE", "frames": frames}).status_code == 422
    assert client.post("/v1/samples", json={"gloss": "../x", "frames": frames}).status_code == 422


def test_rejects_malformed_landmarks(client):
    bad = [{"t": 0, "right_hand": [[0, 0, 0]] * 5}]
    assert client.post("/v1/sign-in", json={"frames": bad}).status_code == 422


def test_vocabulary_samples_delete_and_eval(client):
    _train(client)
    vocab = client.get("/v1/vocabulary").json()
    assert vocab["trained_glosses"] == 5 and vocab["total_samples"] == 18
    samples = client.get("/v1/samples", params={"gloss": "WANN"}).json()
    assert len(samples) == 4
    assert client.delete(f"/v1/samples/{samples[0]['id']}").status_code == 204
    assert client.delete(f"/v1/samples/{samples[0]['id']}").status_code == 404
    assert client.get("/v1/vocabulary").json()["total_samples"] == 17
    ev = client.post("/v1/eval").json()
    assert ev["method"] == "leave-one-signer-out"
    assert ev["accuracy"] >= 0.8


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["locale"] == "sgg-CH"


def test_sample_detail_replays_a_saved_sign(client):
    frames = rest_frames(6) + sign_frames("CIRCLE", seed=3) + rest_frames(6)
    sid = client.post("/v1/samples", json={"gloss": "FRANCHISE", "frames": to_json(frames), "aspect": 1.5,
                                            "source": "signsuisse:125129"}).json()["id"]
    listed = client.get("/v1/samples").json()[0]
    assert listed["source"] == "signsuisse:125129"
    assert listed["reference_url"] == "https://signsuisse.sgb-fss.ch/lexikon/125129"
    d = client.get(f"/v1/samples/{sid}").json()
    assert d["gloss"] == "FRANCHISE" and d["text"] == "Franchise" and d["aspect"] == 1.5
    assert len(d["clip"]) == len(frames)
    assert 6 <= d["start"] < d["end"] <= 6 + 20  # the sign, not the rest around it
    assert client.get("/v1/samples/000000000000").status_code == 404
    assert client.get("/v1/samples/../etc").status_code == 404


def test_word_list_limits_the_choices_and_top_n_the_alternatives(client):
    _train(client)
    clip = rest_frames(4) + sign_frames("CIRCLE", seed=91, n=20) + rest_frames(4)
    body = client.post("/v1/sign-in", json={"mode": "single", "frames": to_json(clip), "compose": False,
                                            "glosses": ["WECHSELN", "WANN"], "top_n": 5}).json()
    assert body["glosses"][0] in {"WECHSELN", "WANN", "?"}
    assert {a["gloss"] for a in body["signs"][0]["alternatives"]} <= {"WECHSELN", "WANN"}
    wide = client.post("/v1/sign-in", json={"mode": "single", "frames": to_json(clip), "compose": False,
                                            "top_n": 5}).json()
    assert wide["glosses"] == ["FRANCHISE"]
    assert len(wide["signs"][0]["alternatives"]) == 5  # FRANCHISE, WECHSELN, WANN, A, B
    bad = client.post("/v1/sign-in", json={"frames": to_json(clip), "glosses": ["NOPE"]})
    assert bad.status_code == 422


def test_compose_from_picked_glosses(client):
    r = client.post("/v1/compose", json={"glosses": ["FRANCHISE", "WECHSELN", "WANN"], "locale": "DSGS"})
    assert r.status_code == 200, r.text
    assert r.json()["text_de"] == "Franchise wechseln wann?"
    assert r.json()["locale"] == "sgg-CH"
    assert client.post("/v1/compose", json={"glosses": ["NOPE"]}).status_code == 422
    assert client.post("/v1/compose", json={"glosses": []}).status_code == 422
