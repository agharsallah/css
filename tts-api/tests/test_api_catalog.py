"""Discovery endpoints and health."""

import pytest

from conftest import FakeProvider


def provider_set(elevenlabs: bool, piper: bool) -> dict:
    return {"elevenlabs": FakeProvider("elevenlabs", enabled=elevenlabs),
            "piper": FakeProvider("piper", enabled=piper)}


def voice_ids(response) -> list[str]:
    return [v["id"] for v in response.json()]


def test_locales_list_every_catalog_locale_with_available_voice_counts(make_client, catalog):
    r = make_client().get("/v1/locales")

    by_code = {loc["code"]: loc for loc in r.json()}
    assert list(by_code) == list(catalog.locales)
    assert by_code["gsw-BE"] == {
        "code": "gsw-BE", "label": "Bern", "id": "Bern-gsw-BE",
        "name": "Bärndütsch (Bern)", "language": "de", "kind": "dialect",
        "providers": ["elevenlabs", "piper"], "safe_fallback": "de-CH", "available_voices": 3,
    }


def test_locale_voice_counts_follow_provider_status_and_licence_policy(make_settings, make_client):
    client = make_client(make_settings(allow_non_commercial_voices=True), provider_set(False, True))

    counts = {loc["code"]: loc["available_voices"] for loc in client.get("/v1/locales").json()}

    assert (counts["gsw-LU"], counts["de-CH"]) == (1, 0)


LU_VOICES = ["el-sims-ch", "el-heidi-ki-ch", "el-lea-ch", "el-joel-ch", "el-mia-ch", "el-heidi-ch", "el-simon-ch",
             "piper-lu"]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("locale=gsw-LU", LU_VOICES),
        ("locale=gsw-LU&gender=male", ["el-sims-ch", "el-joel-ch", "el-simon-ch", "piper-lu"]),
        ("locale=gsw-LU&gender=any", LU_VOICES),
        ("locale=gsw-LU&professionalism=professional", ["el-heidi-ki-ch", "el-joel-ch", "el-heidi-ch"]),
        ("locale=en&gender=female&professionalism=casual", ["el-jessica-en"]),
        ("locale=xx-YY", []),
    ],
)
def test_voices_can_be_filtered(make_client, query, expected):
    assert voice_ids(make_client().get(f"/v1/voices?{query}")) == expected


def test_available_only_excludes_disabled_providers_and_disallowed_licences(make_settings, make_client):
    nc_allowed = make_client(make_settings(allow_non_commercial_voices=True), provider_set(False, True))
    nc_forbidden = make_client(make_settings(allow_non_commercial_voices=False), provider_set(False, True))

    assert voice_ids(nc_allowed.get("/v1/voices?locale=gsw-LU&available_only=true")) == ["piper-lu"]
    assert voice_ids(nc_forbidden.get("/v1/voices?locale=gsw-LU&available_only=true")) == []


def test_voice_entries_describe_licence_and_availability(make_client):
    voices = {v["id"]: v for v in make_client().get("/v1/voices?locale=gsw-BS").json()}

    assert voices["piper-bs"] == {
        "id": "piper-bs", "name": "SwissDial Basel", "provider": "piper", "gender": "female",
        "registers": ["casual", "standard"], "locales": ["gsw-BS"], "licence": "CC-BY-NC-4.0",
        "commercial_use": False, "gain_db": 0.0, "available": False,
    }
    assert voices["el-mia-ch"]["available"] is True
    assert voices["el-lea-ch"]["gain_db"] == 17.2


def test_styles_list_every_tone_and_professionalism_level(make_client, catalog):
    body = make_client().get("/v1/styles").json()

    assert body == {
        "tones": {t.value: s.description for t, s in catalog.tones.items()},
        "professionalism": {p.value: s.description for p, s in catalog.professionalism.items()},
    }
    assert set(body["tones"]) == {"neutral", "warm", "calm", "cheerful", "empathetic", "serious"}


def test_health_reports_provider_status_and_catalog_version(make_client, catalog):
    r = make_client(providers=provider_set(True, False)).get("/healthz")

    assert r.json() == {"status": "ok", "version": r.json()["version"], "catalog_version": catalog.catalog_version,
                        "providers": {"elevenlabs": True, "piper": False}}


def test_health_is_degraded_when_no_provider_is_enabled(make_client):
    assert make_client(providers=provider_set(False, False)).get("/healthz").json()["status"] == "degraded"


def test_health_needs_no_api_key_even_when_auth_is_enabled(make_settings, make_client):
    client = make_client(make_settings(auth_enabled=True, api_keys=["secret"]))

    assert client.get("/healthz").status_code == 200
