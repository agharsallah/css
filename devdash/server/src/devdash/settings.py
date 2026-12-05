"""Settings from the environment (prefix DEVDASH_). Every path is relative to DEVDASH_REPO_ROOT unless absolute.

The dashboard only reads: files under the repo root and GET /health of the services. It never writes anywhere.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]  # devdash/server/src/devdash/settings.py -> the repo


class ServiceSpec(BaseModel):
    """One service of the architecture: where its health endpoint is and what it is."""

    url: str
    health_path: str = "/health"
    label: str = ""
    port: int | None = None
    role: str = ""


def default_services() -> dict[str, ServiceSpec]:
    """The ports of the README's module table (E2E_PLAN.md *Decisions*)."""
    s = ServiceSpec
    return {
        "orchestrator": s(url="http://127.0.0.1:8060", label="orchestrator", port=8060, role="chain, traces"),
        "privacy": s(url="http://127.0.0.1:8010", label="privacy-filter", port=8010, role="masks personal data"),
        "guardrails": s(url="http://127.0.0.1:8020", label="guardrails", port=8020, role="input gate"),
        "answer": s(url="http://127.0.0.1:8040", label="answer-engine", port=8040, role="grounded answers"),
        "knowledge": s(url="http://127.0.0.1:8030", label="knowledge-api", port=8030, role="hybrid search"),
        "speech_in": s(url="http://127.0.0.1:8001", label="Speech-in", port=8001, role="STT + dialect"),
        "tts": s(url="http://127.0.0.1:8000", health_path="/healthz", label="tts-api", port=8000, role="speech out"),
        "sign": s(url="http://127.0.0.1:8050", label="sign-api", port=8050, role="sign language in"),
        "web": s(url="http://127.0.0.1:5180", health_path="/", label="web app", port=5180, role="the voicebot UI"),
        "mcp": s(url="http://127.0.0.1:8090", label="mcp-server", port=8090, role="MCP clients (Claude)"),
    }


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DEVDASH_", env_nested_delimiter="__", extra="ignore")

    host: str = "127.0.0.1"
    port: int = 8070
    repo_root: Path = REPO_ROOT
    trace_dir: Path = Path("orchestrator/traces")
    eval_dir: Path = Path("orchestrator/eval_runs")
    log_dir: Path = Path("logs")
    guard_eval_dir: Path = Path("guardrails-eval/runs")
    knowledge_eval_dir: Path = Path("knowledge-api/eval/results")
    plan_file: Path = Path("E2E_PLAN.md")
    orchestrator_url: str = "http://127.0.0.1:8060"
    services: dict[str, ServiceSpec] = Field(default_factory=default_services)

    # traces: bounded memory
    trace_max_rows: int = Field(50_000, description="trace summaries kept in memory; the oldest go first")
    trace_poll_s: float = 1.0
    # logs
    log_max_lines: int = Field(20_000, description="log lines kept in memory over all files")
    log_initial_bytes: int = Field(512 * 1024, description="what is read of an existing log file at start")
    log_poll_s: float = 1.0
    # health
    health_poll_s: float = 5.0
    health_timeout_s: float = 1.5
    health_history: int = 120
    # evals
    eval_poll_s: float = 10.0
    # cost proxy: CHF per 1000 Apertus tokens (0 = show tokens only)
    cost_per_1k_tokens: float = 0.0
    # background loops (tests switch them off and call refresh() themselves)
    background: bool = True

    def path(self, p: Path) -> Path:
        return p if p.is_absolute() else self.repo_root / p

    def service_specs(self) -> dict[str, ServiceSpec]:
        """The services, each URL overridable alone: DEVDASH_<NAME>_URL (DEVDASH_ORCHESTRATOR_URL, DEVDASH_TTS_URL...).
        DEVDASH_SERVICES='{"name": {"url": ..., "health_path": ...}}' replaces the whole list."""
        specs = dict(self.services)
        for name, spec in specs.items():
            url = self.orchestrator_url if name == "orchestrator" else os.environ.get(f"DEVDASH_{name.upper()}_URL")
            if name == "knowledge" and not url:
                url = self.knowledge_url()
            if url:
                specs[name] = spec.model_copy(update={"url": url.rstrip("/")})
                if name == "knowledge" and not _is_local(url):
                    specs[name] = specs[name].model_copy(update={"label": "knowledge-api (hosted)", "port": None})
        return specs

    def knowledge_url(self) -> str | None:
        """The knowledge-api answer-engine really calls: KNOWLEDGE_API_URL from the environment, else from
        answer-engine/.env (only that one line is read; never a key). Without the tunnel it is the hosted one."""
        if url := os.environ.get("KNOWLEDGE_API_URL"):
            return url
        env = self.repo_root / "answer-engine" / ".env"
        try:
            lines = env.read_text(encoding="utf-8").splitlines()
        except OSError:
            return None
        for line in lines:
            key, sep, value = line.strip().removeprefix("export ").partition("=")
            if sep and key.strip() == "KNOWLEDGE_API_URL":
                value = value.split(" #", 1)[0].strip().strip("'\"")
                return value or None
        return None


def _is_local(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "::1", "0.0.0.0"}
