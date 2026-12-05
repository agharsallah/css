#!/usr/bin/env python3
"""`make dev`: start every process of the root `Procfile`, with one prefixed log stream.

    python3 scripts/dev.py                    # everything in the Procfile
    python3 scripts/dev.py privacy guardrails # only these (e.g. to bring one service back)
    python3 scripts/dev.py --skip speech_in   # all but these

Why not `uvx honcho start` (it reads the same Procfile and still works): a Procfile runner stops everything when
one process exits, and it starts a second copy of a service that is already running. Here:

- A process whose `/health` already answers (the `#@ health <url>` line above it in the Procfile) is left alone,
  with a log line: a knowledge-api or sign-api someone started by hand keeps running and is used as it is.
- A port that is taken by something that does not answer its health URL: the process is not started (log line).
- One process exiting (crash, or stopped on purpose to see the failure handling) is logged and the others keep
  running; start it again with `python3 scripts/dev.py <name>` in another terminal. No automatic restart: a
  service that is down stays visibly down.
- Each process gets its own process group; Ctrl-C (or SIGTERM) stops exactly the processes started here, never a
  process that was already running.
- "ready" is logged once a process's health URL answers 2xx (or the first answer it gives).

Standard library only, so `make dev` needs nothing installed beyond uv and pnpm.
"""

from __future__ import annotations

import argparse
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
PROCFILE = ROOT / "Procfile"
COLORS = ("36", "33", "32", "35", "34", "31", "96", "93", "92", "95")
READY_TIMEOUT_S = 180
STOP_GRACE_S = 8

_print_lock = threading.Lock()


@dataclass
class Proc:
    name: str
    command: str
    health: str | None = None
    color: str = ""
    popen: subprocess.Popen[bytes] | None = field(default=None, repr=False)


def parse_procfile(text: str) -> list[Proc]:
    """`name: command` lines; a `#@ health <url>` comment line applies to the next process line."""
    procs: list[Proc] = []
    health: str | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#@"):
            match = re.match(r"#@\s*health\s+(\S+)", line)
            if match:
                health = match.group(1)
            continue
        if line.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.+)$", line)
        if not match:
            raise ValueError(f"Procfile: cannot read line {raw!r}")
        procs.append(Proc(match.group(1), match.group(2), health))
        health = None
    return procs


class Log:
    def __init__(self, width: int, color: bool) -> None:
        self.width = width
        self.color = color

    def line(self, proc: Proc | None, text: str) -> None:
        name = proc.name if proc else "dev"
        stamp = time.strftime("%H:%M:%S")
        prefix = f"{stamp} {name:<{self.width}} |"
        if self.color:
            code = proc.color if proc else "1"
            prefix = f"\033[{code}m{prefix}\033[0m"
        with _print_lock:
            sys.stdout.write(f"{prefix} {text}\n")
            sys.stdout.flush()


def probe(url: str, timeout: float = 1.0) -> int | None:
    """The HTTP status the URL answers with, None when nothing answers."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 (local URLs from the Procfile)
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except (OSError, ValueError):
        return None


def port_taken(url: str) -> bool:
    parts = urlsplit(url)
    try:
        with socket.create_connection((parts.hostname or "127.0.0.1", parts.port or 80), timeout=0.5):
            return True
    except OSError:
        return False


def pump(proc: Proc, log: Log) -> None:
    assert proc.popen is not None and proc.popen.stdout is not None
    for raw in iter(proc.popen.stdout.readline, b""):
        log.line(proc, raw.decode("utf-8", errors="replace").rstrip())


def wait_ready(proc: Proc, log: Log, started: float) -> None:
    assert proc.health is not None
    while proc.popen is not None and proc.popen.poll() is None and time.monotonic() - started < READY_TIMEOUT_S:
        status = probe(proc.health)
        if status is not None:
            took = time.monotonic() - started
            log.line(proc, f"ready: {proc.health} answered {status} after {took:.1f} s"
                     + ("" if 200 <= status < 300 else " (not 2xx: see its /health)"))
            return
        time.sleep(0.5)
    if proc.popen is not None and proc.popen.poll() is None:
        log.line(proc, f"not ready after {READY_TIMEOUT_S} s: {proc.health} does not answer")


def start(proc: Proc, log: Log) -> bool:
    if proc.health:
        status = probe(proc.health)
        if status is not None:
            log.line(proc, f"already running ({proc.health} answered {status}): not started, left alone")
            return False
        if port_taken(proc.health):
            log.line(proc, f"port of {proc.health} is taken by something that does not answer it: not started")
            return False
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    proc.popen = subprocess.Popen(["/bin/sh", "-c", proc.command], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    log.line(proc, f"started (pid {proc.popen.pid}): {proc.command}")
    threading.Thread(target=pump, args=(proc, log), daemon=True).start()
    if proc.health:
        threading.Thread(target=wait_ready, args=(proc, log, time.monotonic()), daemon=True).start()
    return True


def stop_all(procs: list[Proc], log: Log) -> None:
    alive = [p for p in procs if p.popen is not None and p.popen.poll() is None]
    for p in alive:
        log.line(p, "stopping")
        try:
            os.killpg(p.popen.pid, signal.SIGTERM)  # type: ignore[union-attr]
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + STOP_GRACE_S
    for p in alive:
        try:
            p.popen.wait(max(0.1, deadline - time.monotonic()))  # type: ignore[union-attr]
        except subprocess.TimeoutExpired:
            log.line(p, f"still running after {STOP_GRACE_S} s: killed")
            try:
                os.killpg(p.popen.pid, signal.SIGKILL)  # type: ignore[union-attr]
            except ProcessLookupError:
                pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dev", description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", help="only these processes (default: all)")
    parser.add_argument("--skip", nargs="*", default=[], help="all but these")
    parser.add_argument("--procfile", default=str(PROCFILE))
    args = parser.parse_args(argv)

    procs = parse_procfile(Path(args.procfile).read_text(encoding="utf-8"))
    known = {p.name for p in procs}
    unknown = [n for n in [*args.names, *args.skip] if n not in known]
    if unknown:
        parser.error(f"unknown process(es): {', '.join(unknown)}; Procfile has: {', '.join(sorted(known))}")
    procs = [p for p in procs if (not args.names or p.name in args.names) and p.name not in args.skip]
    for i, p in enumerate(procs):
        p.color = COLORS[i % len(COLORS)]
    log = Log(max(len(p.name) for p in [*procs, Proc("dev", "")]), sys.stdout.isatty())

    stopping = threading.Event()

    def on_signal(signum: int, _frame: object) -> None:
        stopping.set()

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    return run(procs, log, stopping)


def run(procs: list[Proc], log: Log, stopping: threading.Event) -> int:
    """Start what is not running yet, watch it until `stopping` is set (then stop it), log every exit."""
    started = [p for p in procs if start(p, log)]
    if not started:
        log.line(None, "nothing to start: every process is already running")
        return 0
    log.line(None, f"{len(started)} started, {len(procs) - len(started)} left alone; Ctrl-C stops the "
                   f"{len(started)} started here")
    reported: set[str] = set()
    try:
        while not stopping.is_set():
            for p in started:
                code = p.popen.poll() if p.popen else None
                if code is not None and p.name not in reported:
                    reported.add(p.name)
                    log.line(p, f"exited with code {code}; the others keep running. Start it again with "
                                f"`python3 scripts/dev.py {p.name}`")
            if len(reported) == len(started):
                log.line(None, "every process started here has exited")
                return 1
            stopping.wait(0.5)
    finally:
        stop_all(started, log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
