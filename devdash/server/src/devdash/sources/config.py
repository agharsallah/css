"""Config & versions: services and ports, prompt versions (answer-engine's manifest + live version from its health),
the judge prompt's version and its calibration, the guardrails prompt hash, locales and the responses catalogue
(through css_config), and feature flags read from the health endpoints (STT backend, models, TTS providers) and the
orchestrator's GET /v1/config. No .env file is read; settings that could hold a secret are not shown.
"""

from __future__ import annotations

import contextlib
import hashlib
import time
from pathlib import Path
from typing import Any

import yaml
from css_config import locales as css_locales
from css_config import responses as css_responses
from fastapi import APIRouter

from .base import Context, Source

JUDGE_PROMPT = Path("orchestrator/src/orchestrator/eval/judge_prompt.md")
MANIFEST = Path("answer-engine/prompts/manifest.yaml")
GUARD_PROMPT = Path("guardrails/prompt.toml")


def file_hash(path: Path, n: int = 12) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:n]
    except OSError:
        return None


class ConfigSource(Source):
    name = "config"
    poll_s = 0.0

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self._orch_config: tuple[float, Any] | None = None

    def routes(self, router: APIRouter) -> None:
        router.get("")(self.get)

    def prompts(self) -> dict[str, Any]:
        root = self.ctx.settings.repo_root
        manifest_path = root / MANIFEST
        manifest: dict[str, Any] = {}
        with contextlib.suppress(OSError, yaml.YAMLError):
            manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
        steps = {}
        for step, parts in (manifest.get("steps") or {}).items():
            files = []
            for part in parts or []:
                name = part if isinstance(part, str) else (part or {}).get("file", "")
                fixed = "{" not in name
                files.append({"file": name, "hash": file_hash(manifest_path.parent / name, 10) if fixed else None,
                              "templated": not fixed})
            steps[step] = files
        health = self.ctx.source("health")
        live = None
        if health is not None:
            live = ((health.current.get("answer") or {}).get("detail") or {}).get("prompt_version")
        return {"answer_engine": {"version": manifest.get("version"), "live_version": live, "steps": steps,
                                  "file": str(MANIFEST)},
                "guardrails": {"file": str(GUARD_PROMPT), "hash": file_hash(root / GUARD_PROMPT, 10)},
                "judge": self.judge()}

    def judge(self) -> dict[str, Any]:
        version = file_hash(self.ctx.settings.repo_root / JUDGE_PROMPT, 12)
        calibration = None
        evals = self.ctx.source("evals")
        if evals is not None:
            cals = [r for r in evals.list_runs() if r["kind"] == "calibration"]
            match = [r for r in cals if r.get("prompt_version") == version]
            pick = (match or cals or [None])[0]
            if pick:
                calibration = {"id": pick["id"], "prompt_version": pick.get("prompt_version"),
                               "passed": pick.get("passed"), "mean": pick["headline"]["mean"]["value"],
                               "matches_current": pick.get("prompt_version") == version}
        return {"file": str(JUDGE_PROMPT), "version": version, "calibration": calibration}

    def locales(self) -> list[dict[str, Any]]:
        out = []
        for loc in css_locales.load():
            loc = css_locales.get(loc) if isinstance(loc, str) else loc
            out.append({"code": loc.code, "id": loc.id, "label": loc.label, "name": loc.name,
                        "language": loc.language, "kind": loc.kind, "safe_fallback": loc.safe_fallback})
        return out

    def responses(self) -> dict[str, Any]:
        cat = css_responses.load()
        entries = []
        keys: list[str] = cat.keys()
        for key in keys:
            entry = cat.entry(key)
            entries.append({"key": key, "behaviour": getattr(entry, "behaviour", None)})
        return {"version": cat.version, "languages": list(cat.languages), "default_language": cat.default_language,
                "fallback": cat.fallback, "placeholders": sorted(cat.placeholders), "entries": entries}

    def features(self) -> dict[str, Any]:
        health = self.ctx.source("health")
        cur = health.current if health is not None else {}

        def d(name: str) -> dict[str, Any]:
            return (cur.get(name) or {}).get("detail") or {}

        sp, ans, tts, kn, sign = d("speech_in"), d("answer"), d("tts"), d("knowledge"), d("sign")
        return {
            "stt_backend": sp.get("stt_backend"), "stt_model": sp.get("model"),
            "dialect_classifier": sp.get("dialect_classifier"),
            "dialect_classifier_validated": sp.get("dialect_classifier_validated"),
            "answer_models": ans.get("models"), "memory": ans.get("memory"),
            "tts_providers": tts.get("providers"), "tts_catalog_version": tts.get("catalog_version"),
            "tts_version": tts.get("version"), "embedder": kn.get("embedder"), "reranker": kn.get("reranker"),
            "corpus": {"postgres": kn.get("postgres"), "qdrant": kn.get("qdrant")},
            "sign_composer": sign.get("composer"), "sign_recognizer": sign.get("recognizer"),
            "guard_verdicts": d("guardrails").get("verdicts"),
            "llm_configured": {n: d(n).get("llm_configured") for n in ("privacy", "guardrails", "answer")},
        }

    async def orchestrator_config(self) -> Any:
        """GET /v1/config of the orchestrator (locales, default locale, features), cached 30 s."""
        if self._orch_config and time.time() - self._orch_config[0] < 30:
            return self._orch_config[1]
        try:
            resp = await self.ctx.http.get(self.ctx.settings.orchestrator_url + "/v1/config",
                                           timeout=self.ctx.settings.health_timeout_s * 2)
            data = resp.json() if resp.status_code == 200 else None
        except Exception:  # down or not JSON: shown as unavailable
            data = None
        value = {k: data.get(k) for k in ("default_locale", "features", "services")} if isinstance(data, dict) \
            else None
        self._orch_config = (time.time(), value)
        return value

    async def get(self) -> dict[str, Any]:
        s = self.ctx.settings
        return {
            "services": [{"name": n, **spec.model_dump()} for n, spec in s.service_specs().items()],
            "prompts": self.prompts(), "locales": self.locales(), "responses": self.responses(),
            "features": self.features(), "orchestrator": await self.orchestrator_config(),
            "devdash": {"repo_root": str(s.repo_root), "trace_dir": str(s.path(s.trace_dir)),
                        "eval_dir": str(s.path(s.eval_dir)), "log_dir": str(s.path(s.log_dir)),
                        "guard_eval_dir": str(s.path(s.guard_eval_dir)),
                        "knowledge_eval_dir": str(s.path(s.knowledge_eval_dir)), "port": s.port,
                        "trace_max_rows": s.trace_max_rows, "log_max_lines": s.log_max_lines,
                        "health_poll_s": s.health_poll_s, "cost_per_1k_tokens": s.cost_per_1k_tokens},
            "sources": [src.status() for src in self.ctx.sources.values()],
        }
