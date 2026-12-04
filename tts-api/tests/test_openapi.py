import pytest


@pytest.fixture
def spec(make_client) -> dict:
    return make_client().get("/openapi.json").json()


def test_both_speech_paths_are_documented_under_the_speech_tag(spec):
    assert spec["paths"]["/v1/speech"]["post"]["tags"] == ["Speech"]
    assert spec["paths"]["/v1/speech/stream"]["post"]["tags"] == ["Speech"]


def test_speech_request_schema_ships_examples(spec):
    schema = spec["components"]["schemas"]["SpeechRequest"]

    assert {ex["locale"] for ex in schema["examples"]} == {"gsw-BE", "gsw-BS", "fr-CH"}
    assert schema["required"] == ["text"]


def test_tags_are_declared_with_descriptions(spec):
    assert [t["name"] for t in spec["tags"]] == ["Speech", "Catalog", "Health"]
    assert all(t["description"] for t in spec["tags"])


@pytest.mark.parametrize("path", ["/v1/speech", "/v1/speech/stream"])
def test_speech_success_is_binary_audio(spec, path):
    content = spec["paths"][path]["post"]["responses"]["200"]["content"]

    assert set(content) == {"audio/mpeg", "audio/wav"}
    assert {media["schema"]["format"] for media in content.values()} == {"binary"}


PROBLEM_STATUSES = ["401", "422", "429", "502", "503"]


@pytest.mark.parametrize("status", PROBLEM_STATUSES)
def test_speech_errors_document_the_problem_schema(spec, status):
    content = spec["paths"]["/v1/speech"]["post"]["responses"][status]["content"]

    assert {"$ref": "#/components/schemas/Problem"} in [m.get("schema") for m in content.values()]
    assert set(spec["components"]["schemas"]["Problem"]["required"]) >= {"type", "title", "status", "detail"}


@pytest.mark.parametrize("status", PROBLEM_STATUSES)
def test_speech_errors_attach_the_problem_schema_to_problem_json(spec, status):
    content = spec["paths"]["/v1/speech"]["post"]["responses"][status]["content"]

    assert content == {"application/problem+json": {"schema": {"$ref": "#/components/schemas/Problem"}}}
