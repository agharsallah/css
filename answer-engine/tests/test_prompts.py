import json
import shutil

import pytest
from css_config import locales, responses

from answer_engine.models import NextStepType
from answer_engine.prompts import PromptLibrary
from answer_engine.settings import ROOT

MANIFEST = ROOT / "prompts" / "manifest.yaml"
FEWSHOT = ROOT.parent / "Evals" / "fewshot.jsonl"
VERDICTS = ["EMERGENCY", "PII_HANDOVER", "MEDICAL_REFER", "SCOPE_HANDOVER", "REDIRECT", "REFUSE", "DISCLOSE",
            "CLARIFY", "error", "checks_failed"]


@pytest.fixture(scope="module")
def lib():
    return PromptLibrary.load(MANIFEST, FEWSHOT)


def compose_ctx(**kw):
    base = dict(behaviour="answer", written_locale="de-CH", language_name="Swiss Standard German", dialect_note="",
                missing=[], injection_suspected=False, examples=[], max_words=60, max_sentences=4,
                display_max_words=120, failed=[])
    return {**base, **kw}


@pytest.mark.parametrize("behaviour", ["answer", "calculate", "clarify", "guide", "handover"])
@pytest.mark.parametrize("written", ["de-CH", "fr-CH", "it-CH", "en", "de-DE"])
def test_compose_renders_for_every_behaviour_and_language(lib, behaviour, written):
    text, version = lib.render("compose", **compose_ctx(behaviour=behaviour, written_locale=written))
    files = lib.files("compose", compose_ctx(behaviour=behaviour, written_locale=written))
    assert files[0] == "persona.md" and files[-1] == "output_schema.md"
    assert f"behaviours/{behaviour}.md" in files
    assert f"locales/{written}.md" in files or (written == "de-DE" and "locales/de-CH.md" in files)
    assert "{{" not in text and "Answer with ONE JSON object" in text
    assert version.startswith(lib.version + "+")


def test_section_order_follows_the_manifest(lib):
    text, _ = lib.render("compose", **compose_ctx())
    order = [text.index(h) for h in ("# Who you are", "# Facts only from the sources", "# Policies",
                                     "# Behaviour: ANSWER", "# Two texts", "# Language:", "# Tools", "# Output")]
    assert order == sorted(order)


def test_injection_note_only_when_suspected(lib):
    assert "Caution" not in lib.render("compose", **compose_ctx())[0]
    assert "Caution" in lib.render("compose", **compose_ctx(injection_suspected=True))[0]


def test_repair_lists_failed_checks(lib):
    class Failed:
        name, detail = "numbers", "numbers not found: 100"
    text, _ = lib.render("repair", **compose_ctx(failed=[Failed()]))
    assert "numbers not found: 100" in text


def test_every_dialect_has_notes_and_renders(lib):
    for code in locales.dialect_codes():
        assert (ROOT / "prompts" / "locales" / f"{code}.md").is_file(), f"add prompts/locales/{code}.md"
        text, _ = lib.render("dialect", dialect_locale=code, protected_terms=["franchise"], has_locale_notes=True)
        assert "AI-written" in text and "franchise" in text


def test_understand_has_slot_examples_from_fewshot_only(lib):
    examples = lib.slot_examples(3)
    fewshot_ids = {json.loads(line)["id"] for line in FEWSHOT.read_text("utf-8").splitlines() if line.strip()}
    assert examples
    text, _ = lib.render("understand", language_name="Swiss Standard German", max_queries=3, examples=examples)
    assert "CALCULATE" in text and '"bill"' in text
    for ex in lib.examples("CALCULATE", "de", 3):
        assert any(ex["answer"] in line for line in FEWSHOT.read_text("utf-8").splitlines())
    assert fewshot_ids


def test_understand_reads_swiss_german_for_its_meaning(lib):
    """Speech-in writes dialect as spoken: the small understand model must read it, not ask again because of it."""
    text, _ = lib.render("understand", language_name="Swiss Standard German", max_queries=3, examples=[])
    assert "Swiss German dialect" in text and "never a reason to CLARIFY" in text
    assert "standalone_question" in text and "Standard German" in text


def test_understand_keeps_clarify_and_guide_narrow(lib):
    """CLARIFY only for a personal amount we cannot compute; GUIDE only for a choice. How/when questions are ANSWER."""
    text, _ = lib.render("understand", language_name="Swiss Standard German", max_queries=3, examples=[])
    clarify = next(line for line in text.splitlines() if line.startswith("- CLARIFY"))
    guide = next(line for line in text.splitlines() if line.startswith("- GUIDE"))
    assert "only" in clarify and "only" in guide
    assert "how or when" in text and "is ANSWER" in text


def test_fewshot_never_from_the_eval_split(tmp_path):
    shutil.copy(ROOT.parent / "Evals" / "eval.jsonl", tmp_path / "eval.jsonl")
    with pytest.raises(ValueError):
        PromptLibrary.load(MANIFEST, tmp_path / "eval.jsonl")
    mixed = tmp_path / "mixed.jsonl"
    mixed.write_text((ROOT.parent / "Evals" / "all_cases.jsonl").read_text("utf-8"), encoding="utf-8")
    with pytest.raises(ValueError):
        PromptLibrary.load(MANIFEST, mixed)


def test_version_changes_when_a_section_changes(tmp_path):
    copy = tmp_path / "prompts"
    shutil.copytree(ROOT / "prompts", copy)
    before = PromptLibrary.load(copy / "manifest.yaml").render("compose", **compose_ctx())[1]
    (copy / "policies.md").write_text("# Policies\nchanged", encoding="utf-8")
    after = PromptLibrary.load(copy / "manifest.yaml").render("compose", **compose_ctx())[1]
    assert before != after


@pytest.mark.parametrize("key", VERDICTS)
@pytest.mark.parametrize("language", ["de", "fr", "it", "en"])
def test_templates_are_complete(key, language):
    """The templates the Brain uses come from config/responses.yaml (css_config.responses), not from prompts/."""
    entry = responses.get(key, language)
    assert entry.display and entry.speech and entry.next_step.type
    assert entry.behaviour in ("HANDOVER", "CLARIFY")
    assert "[" not in entry.speech and "http" not in entry.speech
    assert entry.next_step.type in NextStepType.__args__  # type: ignore[attr-defined]


def test_templates_are_not_prompts():
    assert not (ROOT / "prompts" / "fallbacks.yaml").exists()
