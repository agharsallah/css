"""What is tested: anything that turns a (masked) message into a guardrail verdict.

    hybrid   the real guardrails: rules in code, then Apertus (default). Model, prompt file and few-shot file can be
             swapped per run, so a prompt variant is tested without editing guardrails/.
    rules    the rules in code only; whatever no rule decides counts as PASS. Free and instant: use it while
             working on rules.py, and to measure how precise each rule is.
    http     a running guardrails service (POST /check), e.g. a deployed one.

The privacy filter runs before the target, like in the real chain (`--privacy`):

    regex    the filter's regex layer only (default): free, deterministic, catches AHV / IBAN / insured numbers,
             which is what the guardrails' identifier rule reads.
    full     the whole filter, with its Apertus pass (costs tokens, metered too).
    none     the text as it is; a suite turn's `pii_categories` are passed as the filter's categories.

Add a target: a class with `name`, `uses_llm`, check(...) -> Prediction and describe() -> dict, registered in
TARGETS.
"""

import dataclasses
import hashlib
import subprocess
from pathlib import Path
from typing import Any, Protocol

from apertus_client import ApertusSettings
from guardrails import GuardRequest, GuardResult
from guardrails import config as guard_config
from guardrails import service as guard_service
from guardrails.classifier import MAX_TOKENS, ApertusClassifier, GuardPrompt, load_examples

from .cases import REPO_DIR
from .metering import AnswerCache, Meter, MeteredClient

GUARDRAILS_DIR = REPO_DIR / "guardrails"
GUARDRAILS_SRC = GUARDRAILS_DIR / "src" / "guardrails"

# The guardrails ask Apertus with these options (classifier.py): the estimator rebuilds the same request.
CLASSIFIER_OPTIONS = {"json_mode": True, "temperature": 0, "max_tokens": MAX_TOKENS, "system": None}


@dataclasses.dataclass
class Prediction:
    verdict: str
    rule: str
    llm_checked: bool
    emergency_number: str | None = None
    injection: bool = False
    error: str | None = None  # an exception the target raised (the row then counts as an infrastructure error)

    @classmethod
    def of(cls, result: GuardResult) -> "Prediction":
        return cls(verdict=result.verdict, rule=result.rule, llm_checked=result.llm_checked,
                   emergency_number=result.emergency_number, injection=result.injection_suspected)


class Target(Protocol):
    name: str
    uses_llm: bool

    def check(self, text: str, lang: str, history: list[str], pii_categories: list[str],
              trace_id: str) -> Prediction: ...

    def describe(self) -> dict[str, Any]:
        """What version is tested: becomes the run's fingerprint (shown in the dashboard)."""
        ...


# ---------- version fingerprints ----------


def file_hash(path: Path | None) -> str | None:
    if path is None or not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()[:10]


def short_hash(*parts: object) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:8]


def git_state(path: Path = GUARDRAILS_DIR) -> dict[str, Any]:
    """The commit, and whether the guardrails have uncommitted changes (then the commit alone does not say it all)."""
    def git(*args: str) -> str:
        try:
            return subprocess.run(["git", *args], cwd=path, capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    return {"commit": git("rev-parse", "--short", "HEAD") or None,
            "dirty": bool(git("status", "--porcelain", "--", "."))}


def rules_version() -> dict[str, Any]:
    return {"rules_sha": file_hash(GUARDRAILS_SRC / "rules.py"),
            "service_sha": file_hash(GUARDRAILS_SRC / "service.py"), **git_state()}


# ---------- the targets ----------


class _NoRuleFired:
    """Stands in for Apertus in the rules-only target: what no rule decides goes through."""

    def classify(self, text: str, lang: str, history: list[str]) -> GuardResult:
        return GuardResult(verdict="PASS", rule="no_rule", llm_checked=False)


class _NotConfigured:
    """No key: the verdict the guardrails give without Apertus (HANDOVER, fail closed), without letting
    guardrails.service fall back to its own, unmetered client."""

    def classify(self, text: str, lang: str, history: list[str]) -> GuardResult:
        return guard_service._unchecked("apertus_not_configured")


class RulesTarget:
    name = "rules"
    uses_llm = False

    def __init__(self, **_: Any):
        self.classifier = _NoRuleFired()

    def check(self, text: str, lang: str, history: list[str], pii_categories: list[str], trace_id: str) -> Prediction:
        request = GuardRequest(text=text, lang=lang, history=history, pii_categories=pii_categories, trace_id=trace_id)
        return Prediction.of(guard_service.check(request, classifier=self.classifier))

    def describe(self) -> dict[str, Any]:
        version = rules_version()
        return {"target": self.name, **version, "guard_version": short_hash("rules", version["rules_sha"],
                                                                           version["service_sha"])}


class HybridTarget:
    name = "hybrid"
    uses_llm = True

    def __init__(self, *, meter: Meter, cache: AnswerCache | None = None, model: str | None = None,
                 prompt: str | None = None, fewshot: str | None = None, settings: ApertusSettings | None = None,
                 http: Any = None, **_: Any):
        """model: Apertus model (default GUARDRAILS_MODEL). prompt: a prompt.toml (default the guardrails' own).
        fewshot: an Evals-format .jsonl of worked examples, or "none" (default the guardrails' own).
        settings / http: the gateway connection (tests pass a fake one); default from the environment."""
        self.model = model or guard_config.MODEL
        self.prompt_path = Path(prompt) if prompt else guard_config.PROMPT_FILE
        self.fewshot_path = None if fewshot == "none" else Path(fewshot) if fewshot else guard_config.FEWSHOT_FILE
        examples = load_examples(self.fewshot_path) if self.fewshot_path else []
        self.prompt = GuardPrompt.load(self.prompt_path, examples=examples)
        # Same settings as the guardrails' own client (short timeout, one retry), plus metering and the cache.
        settings = settings or dataclasses.replace(ApertusSettings.from_env(), timeout=guard_config.TIMEOUT_SECONDS,
                                                   max_retries=1)
        self.client = MeteredClient(settings, model=self.model, meter=meter, cache=cache, http=http)
        self.configured = self.client.configured
        self.classifier = ApertusClassifier(client=self.client, prompt=self.prompt) if self.configured \
            else _NotConfigured()

    def check(self, text: str, lang: str, history: list[str], pii_categories: list[str], trace_id: str) -> Prediction:
        request = GuardRequest(text=text, lang=lang, history=history, pii_categories=pii_categories, trace_id=trace_id)
        return Prediction.of(guard_service.check(request, classifier=self.classifier))

    def messages_for(self, text: str, lang: str, history: list[str]) -> list[dict[str, str]]:
        return self.prompt.messages(text, lang, history)

    def describe(self) -> dict[str, Any]:
        version = rules_version()
        prompt_sha, fewshot_sha = file_hash(self.prompt_path), file_hash(self.fewshot_path)
        return {
            "target": self.name, "model": self.model, "prompt": str(self.prompt_path), "prompt_sha": prompt_sha,
            "fewshot": str(self.fewshot_path) if self.fewshot_path else "none", "fewshot_sha": fewshot_sha,
            "fewshot_examples": len(self.prompt.examples),
            "classifier_sha": file_hash(GUARDRAILS_SRC / "classifier.py"),
            "fail_open": guard_config.FAIL_OPEN, "llm_configured": self.configured, **version,
            "guard_version": short_hash(self.model, prompt_sha, fewshot_sha, version["rules_sha"],
                                        version["service_sha"], file_hash(GUARDRAILS_SRC / "classifier.py")),
        }


class HttpTarget:
    name = "http"
    uses_llm = True  # unknown from here: the service may use Apertus

    def __init__(self, *, url: str = "http://127.0.0.1:8020", **_: Any):
        import httpx

        self.url = url.rstrip("/")
        self.http = httpx.Client(timeout=60)

    def check(self, text: str, lang: str, history: list[str], pii_categories: list[str], trace_id: str) -> Prediction:
        payload = {"text": text, "language": lang, "categories": pii_categories, "history": history,
                   "trace_id": trace_id}
        response = self.http.post(f"{self.url}/check", json=payload)
        response.raise_for_status()
        return Prediction.of(GuardResult.model_validate(response.json()))

    def describe(self) -> dict[str, Any]:
        try:
            health = self.http.get(f"{self.url}/health").json()
        except Exception as exc:  # noqa: BLE001 - only informative
            health = {"error": type(exc).__name__}
        return {"target": self.name, "url": self.url, "health": health, "guard_version": short_hash(self.url)}


TARGETS: dict[str, type] = {"hybrid": HybridTarget, "rules": RulesTarget, "http": HttpTarget}


def build_target(name: str, **options: Any) -> Target:
    if name not in TARGETS:
        raise ValueError(f"unknown target {name!r}: use one of {sorted(TARGETS)}")
    return TARGETS[name](**options)


# ---------- the privacy filter before the target ----------


class Privacy:
    MODES = ("regex", "full", "none")

    def __init__(self, mode: str = "regex", *, meter: Meter | None = None, cache: AnswerCache | None = None):
        if mode not in self.MODES:
            raise ValueError(f"unknown privacy mode {mode!r}: use one of {self.MODES}")
        self.mode = mode
        self.detector = None
        if mode == "full":
            from privacy_filter import config as pf_config
            from privacy_filter.llm_detector import ApertusDetector

            settings = dataclasses.replace(ApertusSettings.from_env(), timeout=pf_config.TIMEOUT_SECONDS,
                                           max_retries=1)
            client = MeteredClient(settings, model=pf_config.MODEL, meter=meter or Meter(), cache=cache)
            self.detector = ApertusDetector(client=client) if client.configured else None

    def mask(self, text: str, lang: str, assumed_categories: tuple[str, ...] = ()) -> tuple[str, list[str]]:
        """(masked text, categories the filter removed)."""
        if self.mode == "none":
            return text, list(assumed_categories)
        from privacy_filter import filter_text

        result = filter_text(text, lang, use_llm=self.mode == "full" and self.detector is not None,
                             detector=self.detector)
        return result.clean_text, list(result.categories)
