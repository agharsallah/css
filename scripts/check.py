#!/usr/bin/env python3
"""`make check`: every module's tests and lints, offline, in parallel; exit 1 if any fails.

    python3 scripts/check.py                 # everything
    python3 scripts/check.py orchestrator web   # only these jobs
    python3 scripts/check.py --list          # the jobs and their commands
    python3 scripts/check.py --jobs 2        # fewer at once (default: 4)

One job per module; a job runs its commands in order and stops at the first that fails. Jobs run side by side,
each into its own log file; a summary table follows, with the tail of every failed log. Standard library only.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PYTEST = "uv run pytest -q"
RUFF = "uv run ruff check src tests"

# detection-transcription has no uv project: requirements.txt pins CUDA wheels, so its tests run with exactly what
# they import (technical_report.md, "Reproducibility").
SPEECH_IN_TESTS = (
    "uv run --no-project --python 3.12 --with faster-whisper==1.2.1 --with ctranslate2==4.9.1 --with av==19.0.2 "
    "--with 'numpy<2.6' --with starlette==1.10.0 --with python-multipart --with pytest --with-editable ../config "
    "python -m pytest tests -q")


@dataclass(frozen=True)
class Job:
    name: str
    cwd: str
    commands: tuple[str, ...]
    needs_pnpm_install: bool = False


JOBS: tuple[Job, ...] = (
    Job("config", "config", (PYTEST, RUFF)),
    Job("apertus-client", "apertus-client", (PYTEST, RUFF)),
    Job("tts-api", "tts-api", (PYTEST, RUFF)),
    Job("privacy-filter", "privacy-filter", (f'{PYTEST} -m "not llm"', RUFF)),
    Job("guardrails", "guardrails", (PYTEST, RUFF)),
    Job("guardrails-eval", "guardrails-eval", (PYTEST, RUFF)),
    Job("knowledge-api", "knowledge-api", (PYTEST, RUFF)),
    Job("answer-engine", "answer-engine", (PYTEST, RUFF)),
    Job("orchestrator", "orchestrator", (PYTEST, RUFF)),
    Job("mcp-server", "mcp-server", (PYTEST, RUFF)),
    Job("extra-generation", "extra_generation", (PYTEST, RUFF)),
    Job("sign-api", "sign-language/backend", (PYTEST, RUFF)),
    Job("devdash", "devdash/server", (PYTEST, RUFF)),
    Job("speech-in", "detection-transcription", (SPEECH_IN_TESTS,)),
    Job("evals", ".", ("python3 Evals/build.py --check",)),
    Job("scripts", ".", ("python3 -m unittest discover -s scripts/tests -q",)),
    Job("web", "web", ("pnpm build", "pnpm test:e2e"), needs_pnpm_install=True),
    Job("sign-frontend", "sign-language/frontend", ("pnpm build",), needs_pnpm_install=True),
    Job("devdash-web", "devdash/web", ("pnpm build",), needs_pnpm_install=True),
    Job("extra-generation-web", "extra_generation/web", ("pnpm build", "pnpm check:examples"), needs_pnpm_install=True),
)


@dataclass
class Outcome:
    job: Job
    ok: bool
    seconds: float
    log: Path
    failed_command: str | None = None


def run_job(job: Job, log_dir: Path) -> Outcome:
    log = log_dir / f"{job.name}.log"
    started = time.perf_counter()
    env = {**os.environ, "FORCE_COLOR": "0", "NO_COLOR": "1"}
    with log.open("w", encoding="utf-8") as out:
        for command in job.commands:
            out.write(f"$ (cd {job.cwd} && {command})\n")
            out.flush()
            code = subprocess.call(command, shell=True, cwd=ROOT / job.cwd, stdout=out, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, env=env)
            if code != 0:
                out.write(f"\n[exit {code}]\n")
                return Outcome(job, False, time.perf_counter() - started, log, command)
    return Outcome(job, True, time.perf_counter() - started, log)


def tail(path: Path, lines: int) -> str:
    text = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(text[-lines:])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check", description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", help="only these jobs (default: all)")
    parser.add_argument("--jobs", type=int, default=4, help="jobs at once (default 4)")
    parser.add_argument("--list", action="store_true", help="print the jobs and their commands, run nothing")
    parser.add_argument("--tail", type=int, default=40, help="lines of a failed job's log to print (default 40)")
    args = parser.parse_args(argv)

    by_name = {j.name: j for j in JOBS}
    unknown = [n for n in args.names if n not in by_name]
    if unknown:
        parser.error(f"unknown job(s): {', '.join(unknown)}; known: {', '.join(by_name)}")
    jobs = [by_name[n] for n in args.names] if args.names else list(JOBS)
    width = max(16, *(len(j.name) for j in JOBS))
    if args.list:
        for job in jobs:
            print(f"{job.name:{width}} (cd {job.cwd} && {' && '.join(job.commands)})")
        return 0

    log_dir = Path(tempfile.mkdtemp(prefix="css-check-"))
    started = time.perf_counter()
    if any(j.needs_pnpm_install for j in jobs):  # once, before the node jobs share node_modules
        print("pnpm install --frozen-lockfile ...", flush=True)
        if subprocess.call("pnpm install --frozen-lockfile --prefer-offline --reporter=silent", shell=True,
                           cwd=ROOT, stdin=subprocess.DEVNULL) != 0:
            print("FAIL pnpm install", file=sys.stderr)
            return 1

    outcomes: list[Outcome] = []
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futures = [pool.submit(run_job, job, log_dir) for job in jobs]
        for future in as_completed(futures):
            outcome = future.result()
            outcomes.append(outcome)
            print(f"{'PASS' if outcome.ok else 'FAIL'}  {outcome.job.name:{width}} {outcome.seconds:6.1f} s", flush=True)

    failed = [o for o in outcomes if not o.ok]
    for o in failed:
        print(f"\n---- {o.job.name}: `{o.failed_command}` failed (cd {o.job.cwd}); last {args.tail} lines of {o.log}")
        print(tail(o.log, args.tail))
    order = {j.name: i for i, j in enumerate(JOBS)}
    print(f"\n{'job':{width}} result  seconds")
    for o in sorted(outcomes, key=lambda o: order[o.job.name]):
        print(f"{o.job.name:{width}} {'pass' if o.ok else 'FAIL':6} {o.seconds:8.1f}")
    total = time.perf_counter() - started
    print(f"\n{len(outcomes) - len(failed)}/{len(outcomes)} jobs passed in {total:.0f} s; logs: {log_dir}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
