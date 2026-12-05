import copy

import pytest
import yaml

from css_config import responses
from css_config._files import config_file
from css_config.responses import BEHAVIOURS, Responses

LANGUAGES = ("de", "fr", "it", "en")
VERDICT_KEYS = ("EMERGENCY", "PII_HANDOVER", "MEDICAL_REFER", "SCOPE_HANDOVER", "REDIRECT", "REFUSE", "DISCLOSE",
                "CLARIFY")
FAILURE_KEYS = ("error", "checks_failed", "service_unavailable", "speech_in_unavailable", "not_understood",
                "tts_unavailable")


@pytest.fixture
def data() -> dict:
    return yaml.safe_load(config_file("responses.yaml").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch):
    monkeypatch.delenv(responses.ENV_OVERLAY, raising=False)
    responses.load.cache_clear()
    yield
    responses.load.cache_clear()


@pytest.mark.parametrize("key", VERDICT_KEYS + FAILURE_KEYS)
@pytest.mark.parametrize("language", LANGUAGES)
def test_every_entry_is_complete_in_every_language(key, language):
    r = responses.get(key, language)
    assert r.key == key and r.language == language
    assert r.display and r.speech and r.next_step.type
    assert r.behaviour in BEHAVIOURS
    assert "{" not in r.display + r.speech + r.next_step.label  # every placeholder filled
    assert "[" not in r.speech and "http" not in r.speech


def test_emergency_number_is_filled_with_its_default_or_the_given_one():
    assert "144" in responses.get("EMERGENCY", "de").display
    r = responses.get("EMERGENCY", "fr", emergency_number="145")
    assert "145" in r.display and "145" in r.speech and r.next_step.label == "Urgence 145"
    assert "144" in responses.get("EMERGENCY", "it", emergency_number=None).display  # None = the default


def test_styles_follow_the_avatar_table_and_safety():
    emergency = responses.get("EMERGENCY", "de")
    assert (emergency.tts.tone, emergency.tts.safe_mode) == ("serious", True)
    assert (emergency.avatar.mood, emergency.avatar.gesture) == ("neutral", "handup")
    assert emergency.style.as_dict() == {"tts": {"tone": "serious", "professionalism": "professional",
                                                 "safe_mode": True},
                                         "avatar": {"mood": "neutral", "gesture": "handup"}}
    for key in ("PII_HANDOVER", "MEDICAL_REFER", "SCOPE_HANDOVER"):
        assert responses.get(key, "de").avatar.gesture == "side" and responses.get(key, "de").tts.safe_mode
    assert responses.get("REDIRECT", "de").avatar.mood == "happy"


def test_generated_answers_have_a_style_per_behaviour():
    for behaviour in BEHAVIOURS:
        assert responses.behaviour_style(behaviour).tts.tone
    assert responses.behaviour_style("ANSWER").avatar.gesture == "index"
    assert responses.behaviour_style("UNKNOWN") == responses.behaviour_style("HANDOVER")


def test_a_verdict_without_its_own_entry_gets_the_fallback():
    assert responses.key_for("EMERGENCY") == "EMERGENCY"
    assert responses.key_for("HANDOVER") == "error" and responses.key_for("SOMETHING_NEW") == "error"


def test_unknown_language_falls_back_to_the_default_language():
    r = responses.get("REFUSE", "pt")
    assert r.language == "de" and r.display == responses.get("REFUSE", "de").display


def test_unknown_key_and_unknown_placeholder_are_errors():
    with pytest.raises(KeyError):
        responses.get("NOT_A_KEY", "de")
    with pytest.raises(ValueError, match="unknown placeholders"):
        responses.get("EMERGENCY", "de", emergnecy_number="145")


def test_load_is_cached():
    assert responses.load() is responses.load()


# --- validation at load -------------------------------------------------------------------------------------
def test_a_missing_language_fails_at_load(data):
    del data["responses"]["REFUSE"]["it"]
    with pytest.raises(ValueError, match=r"REFUSE: no 'it' text"):
        Responses(data)


def test_an_unknown_placeholder_fails_at_load(data):
    data["responses"]["REFUSE"]["fr"]["display"] = "Appelez le {phone}."
    with pytest.raises(ValueError, match=r"REFUSE\.fr\.display: unknown placeholders \['phone'\]"):
        Responses(data)


@pytest.mark.parametrize(("path", "value", "message"), [
    (("REFUSE", "tts", "tone"), "angry", "tts.tone"),
    (("REFUSE", "tts", "safe_mode"), "yes", "safe_mode"),
    (("REFUSE", "avatar", "gesture"), "wave", "avatar.gesture"),
    (("REFUSE", "behaviour"), "BLOCK", "behaviour"),
    (("REFUSE", "de", "next_step", "type"), "phone", "next_step"),
    (("REFUSE", "de", "speech"), "Siehe [1] auf https://css.ch", "no brackets, no URLs"),
    (("REFUSE", "de", "display"), "", "non-empty"),
])
def test_bad_values_fail_at_load(data, path, value, message):
    node = data["responses"]
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value
    with pytest.raises(ValueError, match=message):
        Responses(data)


def test_a_missing_behaviour_style_or_fallback_fails_at_load(data):
    broken = copy.deepcopy(data)
    del broken["behaviours"]["CALCULATE"]
    with pytest.raises(ValueError, match="no style for"):
        Responses(broken)
    data["fallback"] = "nothing"
    with pytest.raises(ValueError, match="fallback"):
        Responses(data)


# --- overlay (scenarios) ------------------------------------------------------------------------------------
def test_an_overlay_file_changes_one_text_and_keeps_the_rest(tmp_path, monkeypatch):
    overlay = tmp_path / "formal.yaml"
    overlay.write_text(yaml.safe_dump({"version": "formal", "responses": {
        "REFUSE": {"tts": {"professionalism": "casual"}, "de": {"display": "Dabei darf ich Ihnen nicht helfen."}}}},
        allow_unicode=True), encoding="utf-8")
    base = responses.get("REFUSE", "de")
    monkeypatch.setenv(responses.ENV_OVERLAY, str(overlay))
    responses.load.cache_clear()
    changed = responses.get("REFUSE", "de")
    assert changed.display == "Dabei darf ich Ihnen nicht helfen."
    assert changed.speech == base.speech and changed.next_step == base.next_step  # only the named field
    assert changed.tts.professionalism == "casual" and changed.tts.tone == base.tts.tone
    assert responses.get("REFUSE", "fr").display == Responses.from_file().get("REFUSE", "fr").display
    assert responses.load().version.endswith("+formal")


def test_an_overlay_is_validated_like_the_base_file(tmp_path):
    overlay = tmp_path / "bad.yaml"
    overlay.write_text("responses:\n  EMERGENCY:\n    de:\n      display: 'Call {number}'\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown placeholders"):
        Responses.from_file(overlay=overlay)
    overlay.write_text("languages: [de]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="an overlay may only change"):
        Responses.from_file(overlay=overlay)
