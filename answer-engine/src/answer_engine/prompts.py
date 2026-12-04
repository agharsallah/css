"""Prompts: small Jinja2 sections in prompts/, put together per step by prompts/manifest.yaml.

    lib = PromptLibrary.load(Path("prompts/manifest.yaml"))
    text, version = lib.render("compose", behaviour="calculate", written_locale="de-CH", ...)

A manifest entry is a file name, or {file: ..., fallback: ...}; file names may hold {placeholders} filled from
the render context (e.g. "locales/{written_locale}.md"). A missing optional file is skipped. Every rendered step
gets a version: the manifest version plus a short hash of the section files used, recorded in the trace.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined


@dataclass
class PromptLibrary:
    root: Path
    version: str
    steps: dict[str, list[Any]]
    fallbacks: dict[str, Any] = field(default_factory=dict)
    fewshot: list[dict[str, Any]] = field(default_factory=list)
    calc_result: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, manifest: Path, fewshot_file: Path | None = None) -> PromptLibrary:
        data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        root = manifest.parent
        fallbacks = yaml.safe_load((root / data.get("fallbacks", "fallbacks.yaml")).read_text(encoding="utf-8"))
        calc_result = yaml.safe_load((root / data.get("calc_result", "calc_result.yaml")).read_text(encoding="utf-8"))
        lib = cls(root=root, version=str(data["version"]), steps=data["steps"], fallbacks=fallbacks,
                  calc_result=calc_result)
        if fewshot_file and fewshot_file.is_file():
            if fewshot_file.name == "eval.jsonl":  # the held-out split must never reach a prompt
                raise ValueError("few-shot examples may not come from eval.jsonl")
            lib.fewshot = [json.loads(line) for line in fewshot_file.read_text(encoding="utf-8").splitlines()
                           if line.strip()]
            if any(c.get("split") not in (None, "fewshot") for c in lib.fewshot):
                raise ValueError(f"{fewshot_file}: contains cases that are not in the fewshot split")
        lib._env = Environment(loader=FileSystemLoader(str(root)), undefined=StrictUndefined,
                               keep_trailing_newline=False, trim_blocks=True, lstrip_blocks=True)
        return lib

    def files(self, step: str, context: dict[str, Any]) -> list[str]:
        """The section files a step uses with this context (placeholders filled, missing optional ones left out)."""
        out = []
        for entry in self.steps[step]:
            spec = entry if isinstance(entry, dict) else {"file": entry}
            candidates = [spec["file"], *([spec["fallback"]] if spec.get("fallback") else [])]
            for candidate in candidates:
                name = candidate.format(**context)
                if (self.root / name).is_file():
                    out.append(name)
                    break
            else:
                if not spec.get("optional", "{" in spec["file"]):
                    raise FileNotFoundError(f"prompt section {spec['file']} for step {step} not found")
        return out

    def render(self, step: str, **context: Any) -> tuple[str, str]:
        """The step's system prompt and its version string."""
        names = self.files(step, context)
        parts, digest = [], hashlib.sha1()
        for name in names:
            source = (self.root / name).read_text(encoding="utf-8")
            digest.update(name.encode() + b"\0" + source.encode())
            parts.append(self._env.get_template(name).render(**context).strip())
        return "\n\n".join(p for p in parts if p), f"{self.version}+{digest.hexdigest()[:8]}"

    def fallback(self, key: str, language: str) -> dict[str, Any]:
        """A localized templated message (fallbacks.yaml): {display, speech, next_step}."""
        entry = self.fallbacks.get(key) or self.fallbacks["error"]
        return entry.get(language) or entry["de"]

    def examples(self, behaviour: str, language: str, n: int = 1) -> list[dict[str, str]]:
        """Few-shot answers from Evals/fewshot.jsonl for one behaviour, same answer language first."""
        found = []
        for case in self.fewshot:
            for turn in case.get("turns", []):
                if turn.get("behaviour") == behaviour and turn.get("reference"):
                    same = case.get("answer_lang") == language
                    found.append((not same, case["id"], {"question": turn.get("std_de") or turn["user"],
                                                          "answer": turn["reference"]}))
                    break
        found.sort(key=lambda x: (x[0], x[1]))
        return [f[2] for f in found[:n]]

    def slot_examples(self, n: int = 3) -> list[dict[str, Any]]:
        """Understand-step examples: fewshot turns with calculator inputs, as question -> slots."""
        rename = {"franchise_used": "franchise_already_paid", "sb_used": "co_payment_already_paid",
                  "generic_rate": "generic_medicine"}
        out = []
        for case in self.fewshot:
            for turn in case.get("turns", []):
                calc = turn.get("calc")
                if not calc or len(case.get("turns", [])) > 1:
                    continue
                slots = {rename.get(k, k): v for k, v in calc.items() if k != "child"}
                if calc.get("child"):
                    slots["age_group"] = "child"
                out.append({"question": turn.get("std_de") or turn["user"], "behaviour": turn["behaviour"],
                            "slots": slots})
        return out[:n]
