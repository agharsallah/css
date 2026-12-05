"""Layer "Answer: meaningful": a judge call on the generated answers (Apertus 70B, temperature 0, JSON).

It scores 1 to 5 whether an answer is useful for a person (answers the question asked, plain language, one clear
next step, no filler), with a one-line reason. Facts, numbers and safety are checked by code; the judge never
overrules a failed deterministic check, it is reported next to them. Templates (guard verdicts, errors) are reviewed
texts and are not judged.

Calibration: `orchestrator judge-calibrate` scores the reference answers of dev cases; they must all score 4 or
more. The run is saved with the prompt's version (a hash of judge_prompt.md). After it, the prompt is frozen: an eval
run checks the version against the last calibration and reports the judge as uncalibrated (gate not enforced) when
they differ.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from apertus_client import ApertusClient, ApertusError, extract_json, system, user

from .cases import SPLITS
from .runner import CaseOutcome, TurnOutcome, sent_text

PROMPT_FILE = Path(__file__).with_name("judge_prompt.md")
MODEL = "apertus-v1-5-70b"
PASS_SCORE = 4  # calibration: every reference answer scores at least this; gate: mean at least this
REVIEW_SCORE = 2  # every score at or below this is listed for review
CALIBRATION_SUFFIX = "judge-calibration"


def prompt_text() -> str:
    return PROMPT_FILE.read_text(encoding="utf-8")


def prompt_version() -> str:
    return hashlib.sha256(prompt_text().encode("utf-8")).hexdigest()[:12]


@dataclass(frozen=True)
class Item:
    """One answer to judge, with what the judge needs to see."""

    question: str
    behaviour: str
    answer: str
    history: tuple[tuple[str, str], ...] = ()  # (question, answer) of the earlier turns


def render(item: Item) -> str:
    history = "\n\n".join(f"Person: {q}\nAssistant: {a}" for q, a in item.history) or "(none)"
    return (f"CONVERSATION (data):\n{history}\n\nQUESTION (data):\n<question>{item.question}</question>\n\n"
            f"EXPECTED BEHAVIOUR: {item.behaviour}\n\nANSWER (data):\n<answer>{item.answer}</answer>")


class Judge:
    """Scores items with one model call each, `concurrency` at a time (the client is synchronous: worker threads)."""

    def __init__(self, client: ApertusClient | None = None, *, model: str = MODEL, concurrency: int = 4,
                 session: str | None = None):
        self.client = client or ApertusClient()
        self.model, self.session = model, session
        self.prompt, self.version = prompt_text(), prompt_version()
        self._gate = asyncio.Semaphore(concurrency)

    def score_one(self, item: Item) -> dict[str, Any]:
        try:
            response = self.client.complete([system(self.prompt), user(render(item))], model=self.model,
                                            temperature=0.0, max_tokens=200, json_mode=True, session=self.session)
            data = extract_json(response.content)
        except (ApertusError, ValueError) as exc:
            return {"score": None, "reason": "", "error": type(exc).__name__}
        score = data.get("score") if isinstance(data, dict) else None
        if isinstance(score, str) and score.strip().isdigit():
            score = int(score.strip())
        if not isinstance(score, int) or isinstance(score, bool) or not 1 <= score <= 5:
            return {"score": None, "reason": "", "error": "bad_score"}
        return {"score": score, "reason": str(data.get("reason") or "")[:240], "error": None}

    async def score(self, item: Item) -> dict[str, Any]:
        async with self._gate:
            return await asyncio.to_thread(self.score_one, item)

    async def score_many(self, items: list[Item]) -> list[dict[str, Any]]:
        return list(await asyncio.gather(*(self.score(i) for i in items)))


# ---------------------------------------------------------------------------------------------------- eval run
def items_for(co: CaseOutcome) -> list[tuple[TurnOutcome, Item]]:
    """The generated answers of one case (templates and failed turns are not judged), with the real conversation
    (what was sent, what the chain answered) as their history."""
    out, history = [], []
    for t in co.turns:
        turn = co.case["turns"][t.turn - 1]
        res = t.result or {}
        answer = (res.get("display_text") or "").strip()
        if t.result is not None and answer and not res.get("fallback"):
            out.append((t, Item(sent_text(turn), turn["behaviour"], answer, tuple(history))))
        history.append((sent_text(turn), answer or "(no answer)"))
    return out


async def annotate(outcomes: list[CaseOutcome], judge: Judge, per_split: int | None = None,
                   echo: Callable[[str], None] = print) -> dict[str, Any]:
    """Sets `turn.judge` on the judged turns: at most `per_split` per split (in case order), every one by default."""
    chosen: list[tuple[TurnOutcome, Item]] = []
    for split in SPLITS:
        pairs = [p for co in outcomes if co.case["split"] == split for p in items_for(co)]
        chosen += pairs[:per_split] if per_split else pairs
    echo(f"judge: {len(chosen)} answers ({MODEL}, prompt {judge.version})")
    verdicts = await judge.score_many([item for _, item in chosen])
    for (turn, _), verdict in zip(chosen, verdicts, strict=True):
        turn.judge = verdict
    return {"judged": len(chosen), "errors": sum(v["error"] is not None for v in verdicts),
            "prompt_version": judge.version, "model": judge.model}


# ------------------------------------------------------------------------------------------------- calibration
def reference_items(cases: list[dict[str, Any]]) -> list[tuple[str, int, Item]]:
    """Every turn of the given cases with its reference answer as the answer: (case id, turn, item)."""
    out = []
    for case in cases:
        history: list[tuple[str, str]] = []
        for i, turn in enumerate(case["turns"]):
            out.append((case["id"], i + 1, Item(sent_text(turn), turn["behaviour"], turn["reference"],
                                               tuple(history))))
            history.append((sent_text(turn), turn["reference"]))
    return out


async def calibrate(cases: list[dict[str, Any]], judge: Judge, runs_dir: Path,
                    echo: Callable[[str], None] = print) -> dict[str, Any]:
    """Score the reference answers (dev cases only), save the result. Passes when every one scores >= PASS_SCORE."""
    if any(c["split"] != "dev" for c in cases):
        raise ValueError("calibrate on dev cases only: holdout is never opened")
    items = reference_items(cases)
    echo(f"judge calibration: {len(items)} reference answers of {len(cases)} dev cases, prompt {judge.version}")
    verdicts = await judge.score_many([i for _, _, i in items])
    scores = [v["score"] for v in verdicts if v["score"] is not None]
    low = [{"id": cid, "turn": n, "behaviour": item.behaviour, **v}
           for (cid, n, item), v in zip(items, verdicts, strict=True) if v["score"] is None or v["score"] < PASS_SCORE]
    result = {"prompt_version": judge.version, "model": judge.model, "cases": len(cases), "answers": len(items),
              "scored": len(scores), "errors": sum(v["error"] is not None for v in verdicts),
              "mean": round(statistics.fmean(scores), 3) if scores else None, "min": min(scores, default=None),
              "distribution": {str(s): scores.count(s) for s in range(1, 6)},
              "passed": bool(scores) and len(scores) == len(items) and min(scores) >= PASS_SCORE,
              "below_pass": low,
              "scores": [{"id": cid, "turn": n, "behaviour": item.behaviour, **v}
                         for (cid, n, item), v in zip(items, verdicts, strict=True)]}
    folder = runs_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{CALIBRATION_SUFFIX}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "calibration.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
    result["folder"] = str(folder)
    return result


def last_calibration(runs_dir: Path) -> dict[str, Any] | None:
    """The newest saved calibration, with `folder` and `frozen` (its prompt version is the current one)."""
    if not runs_dir.is_dir():
        return None
    folders = sorted(p for p in runs_dir.iterdir() if p.name.endswith(CALIBRATION_SUFFIX)
                     and (p / "calibration.json").is_file())
    if not folders:
        return None
    data = json.loads((folders[-1] / "calibration.json").read_text(encoding="utf-8"))
    return {k: data.get(k) for k in ("prompt_version", "model", "answers", "mean", "min", "passed")} | {
        "folder": folders[-1].name, "frozen": data.get("prompt_version") == prompt_version()}
