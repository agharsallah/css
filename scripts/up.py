#!/usr/bin/env python3
"""`make up`: the whole system with one command: doctor, every process, a status table, the dashboards.

    python3 scripts/up.py                       # `make up`, `./run.sh`: everything in the Procfile
    python3 scripts/up.py --no-open             # no browser (`make up NO_OPEN=1`)
    python3 scripts/up.py orchestrator web      # only these; `--skip speech_in` for all but these
    python3 scripts/up.py down                  # `make down`: stop what `make up` / `make dev` started
    python3 scripts/up.py open                  # `make open`: open the dashboards of what answers now

1. `make doctor` (scripts/doctor.py), its problems in one line each. Only a missing uv or pnpm stops here; a missing
   key, an unreachable knowledge-api or a taken port is reported and the rest starts anyway.
2. Every process of the Procfile, with the runner of `make dev` (scripts/dev.py): a running one is left alone, one
   that cannot work here is skipped with its reason, one stopping does not stop the others, output goes to the
   console with a prefix and to `logs/<name>.log`.
3. Waits until every process it started answers its health URL (or gives up after 180 s, or it exits).
4. One table: name, URL, status (skipped ones say why). Then the pages of the `#@ open` lines of the processes that
   answer, as tabs (`open` on macOS, `xdg-open` on Linux).
5. Keeps running: Ctrl-C stops exactly what it started. From another terminal, `make down` does the same.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Callable, Sequence
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dev  # noqa: E402  (the process runner: one implementation)
import doctor  # noqa: E402

REQUIRED_TOOLS = ("uv", "pnpm")  # without them nothing starts: the only doctor failures that stop `make up`
DONE_STATES = ("ready", "not-ready", "exited")
Opener = Callable[[Sequence[str]], object]


# ---------------------------------------------------------------- 1. doctor


def doctor_summary(rows: list[doctor.Row]) -> tuple[list[str], bool]:
    """One line per problem (ok rows left out), and whether `make up` must stop (a required tool is missing)."""
    lines = []
    for r in rows:
        if r.status == doctor.OK:
            continue
        line = f"  {r.status:<4}  {r.check}: {r.detail}"
        lines.append(line + (f" -> {r.fix}" if r.fix else ""))
    fatal = any(r.status == doctor.FAIL and r.check in REQUIRED_TOOLS for r in rows)
    return lines, fatal


def run_doctor(procfile: Path) -> bool:
    """Print the doctor's problems; False when `make up` cannot go on."""
    print("make doctor ...", flush=True)
    rows = doctor.run_checks(dev.ROOT, procfile)
    lines, fatal = doctor_summary(rows)
    failed = sum(r.status == doctor.FAIL for r in rows)
    warned = sum(r.status == doctor.WARN for r in rows)
    print(f"doctor: {failed} failed, {warned} warning(s)" + (":" if lines else ", all good"))
    for line in lines:
        print(line)
    if fatal:
        print(f"up: {' and '.join(REQUIRED_TOOLS)} are needed to start anything; install the missing one (SETUP.md)")
    elif lines:
        print("up: starting anyway; what these affect is skipped or degraded (details: `make doctor`)")
    print(flush=True)
    return not fatal


# ---------------------------------------------------------------- 3. wait, 4. table and browser


def wait_all(started: list[dev.Proc], stopping: threading.Event, poll_s: float = 0.5) -> None:
    """Until every process started here is ready, given up on or exited (the runner's threads set the states)."""
    while not stopping.is_set():
        for p in started:
            if p.health is None and p.state == "started":  # nothing to wait for (exits are the runner's job)
                p.state, p.note = "ready", "no health URL"
        if all(p.state in DONE_STATES for p in started):
            return
        stopping.wait(poll_s)


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def status_text(proc: dev.Proc, log_dir: Path | None) -> str:
    log = f" (logs/{proc.name}.log)" if log_dir is not None and proc.logfile is not None else ""
    return {
        "ready": f"ready, started here ({proc.note})",
        "running": f"running already, left alone ({proc.note})",
        "skipped": f"skipped: {proc.note}",
        "port-taken": f"not started: {proc.note}",
        "not-ready": f"started, {proc.note}{log}",
        "exited": f"exited ({proc.note}){log}",
        "started": "starting",
    }.get(proc.state, proc.state or "not tried")


def is_up(proc: dev.Proc) -> bool:
    return proc.state in ("ready", "running")


def render_table(procs: list[dev.Proc], log_dir: Path | None = None) -> str:
    rows = [("name", "url", "status")]
    rows += [(p.name, origin(p.health) if p.health else "-", status_text(p, log_dir)) for p in procs]
    widths = [max(len(r[i]) for r in rows) for i in range(2)]
    lines = ["  ".join((r[0].ljust(widths[0]), r[1].ljust(widths[1]), r[2])).rstrip() for r in rows]
    up = sum(is_up(p) for p in procs)
    lines.append(f"{up}/{len(procs)} up")
    return "\n".join(lines)


def dashboards(procs: list[dev.Proc], only_up: bool = True) -> list[tuple[str, str]]:
    """(label, url) of the `#@ open` lines, in Procfile order; only of processes that answer unless only_up=False."""
    return [(label, url) for p in procs if is_up(p) or not only_up for url, label in p.opens]


def open_urls(urls: Sequence[str], platform: str = sys.platform,
              run: Callable[..., object] = subprocess.run) -> list[list[str]]:
    """Open every URL once, as tabs of the default browser where the platform allows it. Returns the commands."""
    if not urls:
        return []
    if platform == "darwin":
        commands = [["open", *urls]]  # one call: tabs of the same window
    elif platform.startswith("linux"):
        commands = [["xdg-open", url] for url in urls]
    else:
        for url in urls:
            webbrowser.open_new_tab(url)
        return []
    for command in commands:
        try:
            run(command, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"up: could not run {command[0]} ({exc.__class__.__name__}); open the URLs above by hand")
            break
    return commands


def report(procs: list[dev.Proc], log: dev.Log, *, log_dir: Path | None, open_browser: bool,
           opener: Opener | None = None) -> list[tuple[str, str]]:
    """The table, the dashboards, and the browser (unless open_browser is False). Returns the dashboards."""
    pages = dashboards(procs)
    text = ["", render_table(procs, log_dir), ""]
    if pages:
        width = max(len(label) for label, _ in pages)
        text.append("dashboards" + (":" if open_browser else " (not opened: --no-open; `make open` opens them):"))
        text += [f"  {label.ljust(width)}  {url}" for label, url in pages]
    missing = [label for label, _ in dashboards(procs, only_up=False) if label not in {lb for lb, _ in pages}]
    if missing:
        text.append(f"  not up, not opened: {', '.join(missing)}")
    if log_dir is not None:
        text.append(f"logs: {log_dir}/<name>.log · stop: Ctrl-C here, or `make down` in another terminal")
    log.block("\n".join(text) + "\n")
    if open_browser and pages:
        (opener or open_urls)([url for _, url in pages])
    return pages


# ---------------------------------------------------------------- make down


def _alive(pid: int, start: object) -> bool:
    return bool(start) and dev.process_start(pid) == start


def down(state_dir: Path, grace_s: float = dev.STOP_GRACE_S + 4, out: Callable[[str], None] = print) -> int:
    """Stop what the runners recorded in `state_dir` started: the runner first (it stops its own processes), then
    any recorded process still alive. A pid is only signalled when its start time is the recorded one, so a process
    this repo did not start is never touched. Returns how many processes were stopped."""
    files = sorted(state_dir.glob("runner-*.json")) if state_dir.is_dir() else []
    if not files:
        out("down: nothing to stop (no runner recorded in .run/)")
        return 0
    stopped = 0
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out(f"down: {path.name} unreadable, removed")
            path.unlink(missing_ok=True)
            continue
        runner = data.get("runner") or {}
        procs = [p for p in data.get("procs") or [] if isinstance(p.get("pid"), int)]
        ours = [p for p in procs if _alive(p["pid"], p.get("start"))]  # what is still ours before anything is sent
        if isinstance(runner.get("pid"), int) and runner["pid"] != os.getpid() and _alive(runner["pid"],
                                                                                        runner.get("start")):
            out(f"down: stopping runner {runner['pid']} and the {len(procs)} process(es) it started")
            os.kill(runner["pid"], signal.SIGTERM)
            deadline = time.monotonic() + grace_s
            while time.monotonic() < deadline and _alive(runner["pid"], runner.get("start")):
                time.sleep(0.2)
        alive = [p for p in procs if _alive(p["pid"], p.get("start"))]
        for p in alive:
            try:
                os.killpg(p["pid"], signal.SIGTERM)  # its own process group (start_new_session)
            except (ProcessLookupError, PermissionError):
                pass
        deadline = time.monotonic() + dev.STOP_GRACE_S
        while time.monotonic() < deadline and any(_alive(p["pid"], p.get("start")) for p in alive):
            time.sleep(0.2)
        for p in alive:
            if _alive(p["pid"], p.get("start")):
                out(f"down: {p['name']} (pid {p['pid']}) still running after {dev.STOP_GRACE_S} s: killed")
                try:
                    os.killpg(p["pid"], signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
        done = [p["name"] for p in ours if not _alive(p["pid"], p.get("start"))]
        idle = [p["name"] for p in procs if p not in ours]
        stopped += len(done)
        out(f"down: {path.name}: stopped {', '.join(done) or 'none'}"
            + (f"; not running any more (left alone): {', '.join(idle)}" if idle else ""))
        path.unlink(missing_ok=True)
    return stopped


# ---------------------------------------------------------------- make open


def open_now(procs: list[dev.Proc], open_browser: bool = True, opener: Opener | None = None,
             out: Callable[[str], None] = print) -> list[tuple[str, str]]:
    """The dashboards of the processes whose health URL answers now; opens them."""
    for p in procs:
        if p.opens and p.health and dev.probe(p.health) is not None:
            p.state = "running"
    pages = dashboards(procs)
    for label, url in pages:
        out(f"  {label:<28} {url}")
    missing = [label for label, _ in dashboards(procs, only_up=False) if label not in {lb for lb, _ in pages}]
    if missing:
        out(f"  not up: {', '.join(missing)} (`make up` starts them)")
    if not pages:
        out("open: nothing answers; `make up` first")
    elif open_browser:
        (opener or open_urls)([url for _, url in pages])
    return pages


# ---------------------------------------------------------------- main


def main(argv: list[str] | None = None, opener: Opener | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["down"]:
        down(dev.STATE_DIR)
        return 0
    parser = argparse.ArgumentParser(prog="up", description=__doc__.splitlines()[0])
    if argv[:1] == ["open"]:
        parser.add_argument("cmd")
        parser.add_argument("--procfile", default=str(dev.PROCFILE))
        args = parser.parse_args(argv)
        procs = dev.parse_procfile(Path(args.procfile).read_text(encoding="utf-8"))
        return 0 if open_now(procs, opener=opener) else 1
    dev.add_runner_args(parser)
    parser.add_argument("--no-open", action="store_true", help="do not open the dashboards in the browser")
    parser.add_argument("--no-doctor", action="store_true", help="skip `make doctor` (it takes a few seconds)")
    args = parser.parse_args(argv)
    procs, log = dev.prepare(parser, args)
    if not args.no_doctor and not run_doctor(Path(args.procfile)):
        return 1
    log_dir = None if args.no_log_files else Path(args.log_dir)

    def after_start(all_procs: list[dev.Proc], started: list[dev.Proc], stopping: threading.Event) -> None:
        if started:
            log.line(None, f"waiting for {len(started)} process(es) to answer their health URL "
                           f"(the first run installs each module's environment: a few minutes)")
        wait_all(started, stopping)
        if not stopping.is_set():
            report(all_procs, log, log_dir=log_dir, open_browser=not args.no_open, opener=opener)

    return dev.run(procs, log, dev.stop_on_signals(), log_dir=log_dir,
                   log_max_bytes=int(args.log_max_mb * 1024 * 1024), state_dir=dev.STATE_DIR, on_started=after_start)


if __name__ == "__main__":
    sys.exit(main())
