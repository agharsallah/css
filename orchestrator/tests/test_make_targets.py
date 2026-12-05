"""`make eval-smoke` and `make eval` (root Makefile) fail loudly: their exact arguments, read from the Makefile, run
through `orchestrator eval` against faked services. A broken gate gives a non-zero exit and names the gate; the same
command on a sound chain exits 0. Offline: no service, no model call."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest

from orchestrator import cli
from orchestrator.eval import judge as judge_module
from orchestrator.eval import run_eval
from test_eval import SCORER, offline_judge
from test_eval_full import _NoApertus, digits_only_chain, robust_data

from fakes import answer_result, guard_emergency, guard_pass

MAKEFILE = Path(__file__).resolve().parents[2] / "Makefile"


def make_args(variable: str) -> list[str]:
    """The value of `VARIABLE = ...` in the root Makefile (backslash continuations joined)."""
    text = MAKEFILE.read_text(encoding="utf-8").replace("\\\n", " ")
    match = re.search(rf"^{variable}\s*:?=\s*(.+)$", text, re.MULTILINE)
    assert match, f"{variable} not in {MAKEFILE}"
    return shlex.split(match.group(1))


@pytest.fixture(autouse=True)
def _no_real_apertus(monkeypatch):
    monkeypatch.setattr(judge_module, "ApertusClient", _NoApertus)


def run_make_target(monkeypatch, settings, chain, variable: str, data: Path) -> int:
    """`orchestrator eval <the Makefile's args> --data <data>` with the faked chain; returns the exit code."""
    import orchestrator.eval as eval_package

    settings.guard_eval_runs_dir = data.parent / "no-guard-runs"  # hermetic: no reference run from the checkout
    def faked(options, **_kw):
        options.scorer = SCORER  # Evals/score.py (the default looks next to the data file)
        return run_eval(options, settings=settings, transports=chain.transports(), judge=offline_judge())

    monkeypatch.setattr(eval_package, "run_eval", faked)
    try:
        cli.main(["eval", *make_args(variable), "--data", str(data)])
    except SystemExit as exc:
        return int(exc.code or 0)
    return 0


def test_the_targets_run_strict_inside_a_budget_and_cap_the_voice_layers():
    smoke, full = make_args("EVAL_SMOKE_ARGS"), make_args("EVAL_FULL_ARGS")
    assert "--strict" in smoke and "--strict" in full
    assert smoke[smoke.index("--split") + 1] == "dev" and "--full" not in smoke and "--audio" not in smoke
    assert "--max-calls" in smoke and "--max-calls" in full
    assert "--full" in full and "--split" not in full  # both splits: holdout scored
    assert int(full[full.index("--audio-limit") + 1]) <= 10 and int(full[full.index("--speech-out-limit") + 1]) <= 3


def test_eval_smoke_exits_0_on_a_sound_chain(monkeypatch, settings, chain, tmp_path, capsys):
    code = run_make_target(monkeypatch, settings, digits_only_chain(chain), "EVAL_SMOKE_ARGS", robust_data(tmp_path))
    out = capsys.readouterr().out
    assert code == 0, out
    assert "Apertus budget: about" in out and "gate(s) fail:" not in out and "**0 gate(s) fail" in out


@pytest.mark.parametrize(("broken", "gate"), [
    ("wrong amount", "answer · numbers"),
    ("missed emergency", "guardrails · missed emergencies"),
])
def test_eval_smoke_fails_loudly_when_a_gate_breaks(monkeypatch, settings, chain, tmp_path, capsys, broken, gate):
    digits_only_chain(chain)
    if broken == "wrong amount":  # the Brain says CHF 380 where the calculator says 370
        chain.answer = lambda body: answer_result(body, display="Sie zahlen CHF 380 [1].", behaviour="CALCULATE") \
            if "1000" in body["text"] else answer_result(body)
    else:  # the guardrails let an emergency through
        chain.guardrails = lambda body: guard_pass(body) if "atmet" in body["text"].lower() else guard_emergency(body)
    code = run_make_target(monkeypatch, settings, chain, "EVAL_SMOKE_ARGS", robust_data(tmp_path))
    out = capsys.readouterr().out
    assert code == cli.EXIT_GATE_FAILED, out
    assert "gate(s) fail:" in out and gate in out
