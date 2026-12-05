"""Plan: E2E_PLAN.md parsed (read-only): the status boxes, the loop limits, the run log, the decisions and each
step's goal and notes. Re-read when the file changes.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter

from .base import Context, Source
from .eval_common import MtimeCache

BOX = re.compile(r"^- \[( |x|!)\] Step (\d+): (.+)$")
STEP = re.compile(r"^## Step (\d+): (.+)$")
STATES = {" ": "open", "x": "done", "!": "blocked"}


def table(lines: list[str]) -> list[dict[str, str]]:
    """A markdown table (first row = header) as dicts."""
    rows = [ln for ln in lines if ln.strip().startswith("|")]
    if len(rows) < 2:
        return []

    def cells(ln: str) -> list[str]:
        return [c.strip() for c in ln.strip().strip("|").split("|")]

    head = cells(rows[0])
    return [dict(zip(head, cells(r), strict=False)) for r in rows[2:]]


def section(lines: list[str], heading: str) -> list[str]:
    """The lines under a heading (any level) up to the next heading of the same or a higher level."""
    level = None
    out: list[str] = []
    for ln in lines:
        m = re.match(r"^(#+) (.*)$", ln)
        if level is None:
            if m and m.group(2).strip().startswith(heading):
                level = len(m.group(1))
            continue
        if m and len(m.group(1)) <= level:
            break
        out.append(ln)
    return out


def bullets(lines: list[str]) -> list[str]:
    out: list[str] = []
    for ln in lines:
        if ln.startswith("- "):
            out.append(ln[2:].strip())
        elif ln.startswith("  ") and out and ln.strip():
            out[-1] += " " + ln.strip()
    return out


def parse_plan(text: str) -> dict[str, Any]:
    lines = text.splitlines()
    status = []
    for ln in section(lines, "Status"):
        if m := BOX.match(ln.strip()):
            status.append({"step": int(m.group(2)), "title": m.group(3), "state": STATES[m.group(1)]})
    limits: dict[str, Any] = {}
    block = "\n".join(section(lines, "Loop limits"))
    if m := re.search(r"```yaml\n(.*?)```", block, re.S):
        try:
            limits = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError:
            limits = {}
    steps = []
    for i, ln in enumerate(lines):
        if m := STEP.match(ln):
            body = section(lines[i:], f"Step {m.group(1)}:")
            goal = next((b.split("**Goal:**", 1)[1].strip() for b in body if b.startswith("**Goal:**")), None)
            notes: list[str] = []
            if "**Notes**" in body:
                after = body[body.index("**Notes**") + 1:]
                stop = next((k for k, b in enumerate(after) if b.strip() == "---"), len(after))
                notes = bullets(after[:stop])
            steps.append({"step": int(m.group(1)), "title": m.group(2), "goal": goal, "notes": notes,
                          "state": next((s["state"] for s in status if s["step"] == int(m.group(1))), None)})
    title = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), "Plan")
    return {"title": title, "status": status, "limits": limits, "run_log": table(section(lines, "Run log")),
            "decisions": table(section(lines, "Decisions")), "steps": steps}


class PlanSource(Source):
    name = "plan"

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.path: Path = ctx.settings.path(ctx.settings.plan_file)
        self.cache = MtimeCache()

    def routes(self, router: APIRouter) -> None:
        router.get("")(self.get)

    def info(self) -> dict[str, Any]:
        return {"file": str(self.path), "exists": self.path.is_file()}

    async def get(self) -> dict[str, Any]:
        if not self.path.is_file():
            return {"title": None, "status": [], "limits": {}, "run_log": [], "decisions": [], "steps": [],
                    "missing": str(self.path)}
        return self.cache.get("plan", [self.path], lambda: parse_plan(self.path.read_text(encoding="utf-8")))
