"""The prompt: Markdown + Jinja2 sections in prompts/, put together per requested form by prompts/manifest.yaml.

    lib = PromptLibrary.load()
    system_text, version = lib.system("donut", ctx)     # role + rules + the donut form + the output shape
    user_text = lib.user(ctx)                            # the answer, the question, the DATA, what to make
    repair_text = lib.repair(errors, has_data=True, form="auto")  # "the renderer rejected your JSON: ..."

`{{ example("bar") }}` in a section inserts the reference file the manifest names for that form, from examples/
(without its `sources`: the model must not write any). The version is the manifest's plus a short hash of every
file used, so a result's trace says exactly which prompt produced it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parents[2]  # the extra_generation/ folder
PROMPTS = ROOT / "prompts"
EXAMPLES = ROOT / "examples"


@dataclass
class PromptLibrary:
    root: Path
    examples_dir: Path
    version: str
    system_steps: dict[str, list[str]]
    user_file: str
    repair_file: str
    examples: dict[str, str]
    _env: Environment = field(init=False, repr=False)
    _example_texts: set[str] | None = field(default=None, init=False, repr=False)

    @classmethod
    def load(cls, root: Path = PROMPTS, examples_dir: Path = EXAMPLES) -> PromptLibrary:
        data = yaml.safe_load((root / "manifest.yaml").read_text(encoding="utf-8"))
        lib = cls(root=root, examples_dir=examples_dir, version=str(data["version"]), system_steps=data["system"],
                  user_file=data["user"], repair_file=data["repair"], examples=data.get("examples") or {})
        lib._env = Environment(loader=FileSystemLoader(str(root)), undefined=StrictUndefined,
                               keep_trailing_newline=False, trim_blocks=True, lstrip_blocks=True)
        lib._env.globals["example"] = lib.example
        for form, files in lib.system_steps.items():  # fail at start-up, not on the first request
            for name in files:
                if not (root / name).is_file():
                    raise FileNotFoundError(f"prompt section {name} (form {form}) not found in {root}")
        return lib

    @property
    def forms(self) -> list[str]:
        return list(self.system_steps)

    def example(self, form: str) -> str:
        """The reference JSON for a form, compact, without `sources`."""
        visual = json.loads((self.examples_dir / f"{self.examples[form]}.json").read_text(encoding="utf-8"))
        visual.pop("sources", None)
        return json.dumps(visual, ensure_ascii=False, indent=1)

    def example_texts(self) -> set[str]:
        """Every sentence of the reference examples, normalised (generator.copied_errors)."""
        if self._example_texts is None:
            from .generator import _norm, _texts

            found: set[str] = set()
            for name in self.examples.values():
                visual = json.loads((self.examples_dir / f"{name}.json").read_text(encoding="utf-8"))
                found |= {_norm(t) for _, t in _texts(visual)}
            self._example_texts = found
        return self._example_texts

    def _render(self, name: str, context: dict[str, Any]) -> str:
        return self._env.get_template(name).render(**context).strip()

    def system(self, form: str, context: dict[str, Any]) -> tuple[str, str]:
        """The system prompt for a form, and its version string (manifest version + hash of the files used)."""
        if form not in self.system_steps:
            raise KeyError(f"no prompt for form {form!r}; known: {', '.join(self.system_steps)}")
        names = self.system_steps[form]
        digest = hashlib.sha1()
        for name in [*names, self.user_file, self.repair_file]:
            digest.update(name.encode() + b"\0" + (self.root / name).read_bytes())
        for example in self.examples.values():
            digest.update((self.examples_dir / f"{example}.json").read_bytes())
        text = "\n\n".join(part for part in (self._render(n, context) for n in names) if part)
        return text, f"{self.version}+{digest.hexdigest()[:8]}"

    def user(self, context: dict[str, Any]) -> str:
        return self._render(self.user_file, context)

    def repair(self, errors: list[str], *, has_data: bool, form: str = "auto") -> str:
        return self._render(self.repair_file, {"errors": errors, "has_data": has_data, "form": form})
