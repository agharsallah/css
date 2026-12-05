"""Async speech jobs and the audio cache."""

from conftest import FailingProvider, FakeProvider


def test_a_job_returns_at_once_then_the_audio(make_client):
    client = make_client()
    r = client.post("/v1/speech/jobs", json={"text": "Grüezi", "locale": "de-CH", "format": "wav"})
    assert r.status_code == 202 and r.headers["location"] == f"/v1/speech/jobs/{r.json()['id']}"
    job = client.get(r.headers["location"]).json()
    assert job["status"] == "done" and not job["cached"]
    audio = client.get(job["audio_url"])
    assert audio.status_code == 200 and audio.headers["content-type"] == "audio/wav"
    assert audio.headers["x-tts-locale-spoken"] == "de-CH"


def test_the_same_text_is_served_from_the_cache(make_client):
    el = FakeProvider("elevenlabs")
    client = make_client(providers={"elevenlabs": el, "piper": FakeProvider("piper", enabled=False)})
    body = {"text": "Die Franchise ist der Betrag, den Sie zuerst selbst bezahlen.", "locale": "de-CH"}
    client.post("/v1/speech/jobs", json=body)
    calls = len(el.jobs)
    second = client.post("/v1/speech/jobs", json=body).json()
    assert second["status"] == "done" and second["cached"] and len(el.jobs) == calls
    other = client.post("/v1/speech/jobs", json={**body, "gender": "male"}).json()
    assert not other["cached"]  # another voice setting is other audio


def test_a_failed_job_reports_the_error(make_client):
    client = make_client(providers={"elevenlabs": FailingProvider("elevenlabs"),
                                    "piper": FakeProvider("piper", enabled=False)})
    job_id = client.post("/v1/speech/jobs", json={"text": "Grüezi"}).json()["id"]
    job = client.get(f"/v1/speech/jobs/{job_id}").json()
    assert job["status"] == "error" and job["error"] and job["audio_url"] is None
    assert client.get(f"/v1/speech/jobs/{job_id}/audio").status_code == 404


def test_unknown_job_and_invalid_request(make_client):
    client = make_client()
    assert client.get("/v1/speech/jobs/nope").status_code == 404
    assert client.post("/v1/speech/jobs", json={"text": "x", "locale": "xx-YY"}).status_code == 422


def test_polling_does_not_use_up_the_rate_limit(make_client, make_settings):
    client = make_client(settings=make_settings(rate_limit_per_minute=2))
    job = client.post("/v1/speech/jobs", json={"text": "Grüezi", "locale": "de-CH"}).json()
    for _ in range(10):  # status and audio are free; only starting a job (synthesis) counts
        assert client.get(f"/v1/speech/jobs/{job['id']}").status_code == 200
    assert client.get(f"/v1/speech/jobs/{job['id']}/audio").status_code == 200
    assert client.post("/v1/speech/jobs", json={"text": "Hoi", "locale": "de-CH"}).status_code == 202
    assert client.post("/v1/speech/jobs", json={"text": "Salü", "locale": "de-CH"}).status_code == 429


def test_polling_still_needs_the_key(make_client, make_settings):
    client = make_client(settings=make_settings(auth_enabled=True, api_keys=["k" * 32]))
    job = client.post("/v1/speech/jobs", json={"text": "Grüezi"}, headers={"X-API-Key": "k" * 32}).json()
    assert client.get(f"/v1/speech/jobs/{job['id']}").status_code == 401
