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
- A process that cannot work on this machine is not started, with one line saying what is missing (skip_reason):
  knowledge-api without `knowledge-api/.env` (it needs the SSH tunnel to the corpus) or when answer-engine's
  KNOWLEDGE_API_URL points elsewhere (the hosted knowledge-api); Speech-in without an ElevenLabs key.
- One process exiting (crash, or stopped on purpose to see the failure handling) is logged and the others keep
  running; start it again with `python3 scripts/dev.py <name>` in another terminal. No automatic restart: a
  service that is down stays visibly down.
- Each process gets its own process group; Ctrl-C (or SIGTERM) stops exactly the processes started here, never a
  process that was already running.
- "ready" is logged once a process's health URL answers 2xx (or the first answer it gives).
- Every process started here also writes its output to `logs/<name>.log` (the previous run's file becomes
  `<name>.log.1`; a file over `--log-max-mb` is rotated the same way), with the runner's own lines about it
  (started, ready, exited) as timestamped lines: devdash's Logs and Errors views read them. The services log masked
  text only; nothing is added here.
- Each runner records what it started (pid and process start time) in `.run/runner-<pid>.json`, so `make down`
  (scripts/up.py down) stops exactly those processes, and nothing else, from another terminal.

`make up` (scripts/up.py) runs this same runner, plus `make doctor` first, a status table and the dashboards.

Standard library only, so `make dev` needs nothing installed beyond uv and pnpm.
"""

from __future__ import annotations

import argparse
import json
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
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
PROCFILE = ROOT / "Procfile"
COLORS = ("36", "33", "32", "35", "34", "31", "96", "93", "92", "95")
READY_TIMEOUT_S = 180
STOP_GRACE_S = 8
LOG_DIR = ROOT / "logs"
LOG_MAX_BYTES = 10 * 1024 * 1024
STATE_DIR = ROOT / ".run"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

_print_lock = threading.Lock()
_state_lock = threading.Lock()


class LogFile:
    """`<dir>/<name>.log` of one process: the previous file moves to `<name>.log.1` at start, and again whenever the
    file passes `max_bytes`, so a service never holds more than about twice the cap on disk. Colour codes are
    stripped; lines are written as the process printed them (devdash parses the common formats)."""

    def __init__(self, directory: Path, name: str, max_bytes: int = LOG_MAX_BYTES) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"{name}.log"
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._rotate()

    def _rotate(self) -> None:
        if self.path.exists():
            self.path.replace(self.path.with_name(self.path.name + ".1"))
        self._file = self.path.open("a", encoding="utf-8")
        self._size = 0

    def write(self, text: str) -> None:
        line = ANSI.sub("", text).rstrip("\r\n") + "\n"
        with self._lock:
            if self._file.closed:
                return
            if self._size and self._size + len(line.encode()) > self.max_bytes:
                self._file.close()
                self._rotate()
            self._file.write(line)
            self._file.flush()
            self._size += len(line.encode())

    def event(self, text: str, level: str = "INFO") -> None:
        """A line of the runner about this process, in a format devdash reads (time, level, message)."""
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        self.write(f"{stamp} {level} [dev] {text}")

    def close(self) -> None:
        with self._lock:
            self._file.close()


@dataclass
class Proc:
    name: str
    command: str
    health: str | None = None
    opens: list[tuple[str, str]] = field(default_factory=list)  # (url, label): dashboards `make up` opens
    color: str = ""
    state: str = ""  # started, running (left alone), skipped, port-taken, ready, not-ready, exited
    note: str = ""  # why skipped, the HTTP status when ready, the exit code
    popen: subprocess.Popen[bytes] | None = field(default=None, repr=False)
    logfile: LogFile | None = field(default=None, repr=False)


def parse_procfile(text: str) -> list[Proc]:
    """`name: command` lines. Comment lines above a process belong to it: `#@ health <url>` (its health URL) and
    `#@ open <url> <label>` (a page `make up` opens in the browser once the process answers; repeatable)."""
    procs: list[Proc] = []
    health: str | None = None
    opens: list[tuple[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#@"):
            if match := re.match(r"#@\s*health\s+(\S+)", line):
                health = match.group(1)
            elif match := re.match(r"#@\s*open\s+(\S+)\s+(.+)$", line):
                opens.append((match.group(1), match.group(2).strip()))
            continue
        if line.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.+)$", line)
        if not match:
            raise ValueError(f"Procfile: cannot read line {raw!r}")
        procs.append(Proc(match.group(1), match.group(2), health, opens))
        health, opens = None, []
    return procs


def select(procs: list[Proc], names: list[str], skip: list[str]) -> list[Proc]:
    """The processes named (all when none), minus `skip`. ValueError names an unknown one."""
    known = {p.name for p in procs}
    unknown = [n for n in [*names, *skip] if n not in known]
    if unknown:
        raise ValueError(f"unknown process(es): {', '.join(unknown)}; Procfile has: {', '.join(sorted(known))}")
    return [p for p in procs if (not names or p.name in names) and p.name not in skip]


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

    def event(self, proc: Proc, text: str, level: str = "INFO") -> None:
        """A runner line about `proc`: on the console, and in its log file when it was started here."""
        self.line(proc, text)
        if proc.logfile is not None:
            proc.logfile.event(text, level)

    def block(self, text: str) -> None:
        """Lines printed as they are (a table), never interleaved with a process's output."""
        with _print_lock:
            sys.stdout.write(text.rstrip("\n") + "\n")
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
        text = raw.decode("utf-8", errors="replace").rstrip()
        log.line(proc, text)
        if proc.logfile is not None:
            proc.logfile.write(text)
    proc.popen.stdout.close()


def wait_ready(proc: Proc, log: Log, started: float, timeout: float = READY_TIMEOUT_S) -> None:
    assert proc.health is not None
    while proc.popen is not None and proc.popen.poll() is None and time.monotonic() - started < timeout:
        status = probe(proc.health)
        if status is not None:
            took = time.monotonic() - started
            proc.state, proc.note = "ready", f"{took:.0f} s" + ("" if 200 <= status < 300 else f", HTTP {status}")
            log.event(proc, f"ready: {proc.health} answered {status} after {took:.1f} s"
                      + ("" if 200 <= status < 300 else " (not 2xx: see its /health)"))
            return
        time.sleep(0.5)
    if proc.popen is not None and proc.popen.poll() is None:
        proc.state, proc.note = "not-ready", f"no answer after {timeout:.0f} s"
        log.event(proc, f"not ready after {timeout:.0f} s: {proc.health} does not answer", "WARNING")
    elif proc.popen is not None:
        mark_exited(proc, log, proc.popen.wait())


def mark_exited(proc: Proc, log: Log, code: int) -> None:
    """Log an exit once (the readiness thread and the watch loop can both see it)."""
    with _state_lock:
        if proc.state == "exited":
            return
        proc.state, proc.note = "exited", f"code {code}"
    log.event(proc, f"exited with code {code}; the others keep running. Start it again with "
                    f"`python3 scripts/dev.py {proc.name}`", "ERROR" if code else "WARNING")


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines of a .env file (comments, `export`, quotes and ` # ...` after a value are handled).
    The values are for checks only: never print one."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        value = value.strip()
        if value[:1] in ("'", '"') and value[0] in value[1:]:
            value = value[1:value.index(value[0], 1)]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        values[key.strip()] = value
    return values


def setting(name: str, *files: Path) -> str:
    """A variable from the environment, else from the first of `files` that sets it (non-empty), else ""."""
    if os.environ.get(name):
        return os.environ[name]
    for f in files:
        if value := read_env_file(f).get(name):
            return value
    return ""


DEFAULT_KNOWLEDGE_URL = "http://127.0.0.1:8030"


def knowledge_url(root: Path | None = None) -> str:
    """Where answer-engine sends its searches: KNOWLEDGE_API_URL (environment, then answer-engine/.env)."""
    root = root or ROOT
    return setting("KNOWLEDGE_API_URL", root / "answer-engine" / ".env") or DEFAULT_KNOWLEDGE_URL


def same_endpoint(a: str, b: str) -> bool:
    """Same host (any loopback name counts as one) and port."""
    local = {"127.0.0.1", "localhost", "::1", "0.0.0.0"}
    pa, pb = urlsplit(a), urlsplit(b)
    host_a, host_b = (pa.hostname or "").lower(), (pb.hostname or "").lower()
    same_host = host_a == host_b or (host_a in local and host_b in local)
    default = {"http": 80, "https": 443}
    return same_host and (pa.port or default.get(pa.scheme, 80)) == (pb.port or default.get(pb.scheme, 80))


def skip_reason(proc: Proc, root: Path | None = None) -> str | None:
    """Why this process cannot work on this machine (one line, names only, never a value), else None."""
    root = root or ROOT  # read at call time: tests point ROOT at a temporary repo
    if proc.name == "knowledge":
        url = knowledge_url(root)
        if proc.health and not same_endpoint(url, proc.health):
            parts = urlsplit(url)
            return (f"not started: answer-engine uses {parts.scheme}://{parts.netloc} (KNOWLEDGE_API_URL), no local "
                    f"knowledge-api needed")
        if not (root / "knowledge-api" / ".env").is_file():
            return ("not started: no knowledge-api/.env (a local knowledge-api needs the SSH tunnel to the corpus). "
                    "Teammates: set KNOWLEDGE_API_URL/KEY in answer-engine/.env to the hosted one (SETUP.md); "
                    "without it answer-engine answers from the fact sheet")
    if proc.name == "qdrant_ui":
        import qdrant_ui  # here, not at the top: it imports this module

        if not qdrant_ui.api_key(root):
            return ("not started: no QDRANT_UI_API_KEY (environment) or BAGCORPUS_QDRANT_API_KEY in "
                    "scrapping-pipeline/.env.server; the Qdrant dashboard would ask for the key")
    if proc.name == "speech_in":
        files = (root / "detection-transcription" / ".env", root / "tts-api" / ".env")
        if not setting("ELEVENLABS_API_KEY", *files):
            return ("not started: no ELEVENLABS_API_KEY (environment, detection-transcription/.env or tts-api/.env); "
                    "voice input needs it, typed turns work without it")
    return None


def start(proc: Proc, log: Log, log_dir: Path | None = None, log_max_bytes: int = LOG_MAX_BYTES) -> bool:
    """Start `proc` unless it already answers, cannot work here, or its port is taken. `log_dir`: also write its
    output to `<log_dir>/<name>.log`. Sets proc.state/note either way (the `make up` table reads them)."""
    if proc.health:
        status = probe(proc.health)
        if status is not None:
            proc.state, proc.note = "running", f"HTTP {status}"
            log.line(proc, f"already running ({proc.health} answered {status}): not started, left alone")
            return False
    reason = skip_reason(proc)
    if reason:
        proc.state, proc.note = "skipped", reason.removeprefix("not started: ")
        log.line(proc, reason)
        return False
    if proc.health and port_taken(proc.health):
        proc.state, proc.note = "port-taken", f"port {urlsplit(proc.health).port} is used by another program"
        log.line(proc, f"port of {proc.health} is taken by something that does not answer it: not started")
        return False
    if log_dir is not None:
        proc.logfile = LogFile(log_dir, proc.name, log_max_bytes)
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    proc.popen = subprocess.Popen(["/bin/sh", "-c", proc.command], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    proc.state, proc.note = "started", ""
    log.event(proc, f"started (pid {proc.popen.pid}): {proc.command}")
    threading.Thread(target=pump, args=(proc, log), daemon=True).start()
    if proc.health:
        threading.Thread(target=wait_ready, args=(proc, log, time.monotonic()), daemon=True).start()
    return True


# ---------------------------------------------------------------- what this runner started (for `make down`)


def process_start(pid: int) -> str | None:
    """When process `pid` started (`ps -o lstart`), None when there is no such process (or only its zombie). A pid
    and its start time together name one process: a pid reused by another program has another start time."""
    try:
        out = subprocess.run(["ps", "-o", "stat=,lstart=", "-p", str(pid)], capture_output=True, text=True,
                             timeout=5, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    stat, _, start = out.partition(" ")
    return None if not out or stat.startswith("Z") else " ".join(start.split()) or None


class State:
    """`<dir>/runner-<pid>.json`: this runner and every process it started, each with its start time."""

    def __init__(self, directory: Path) -> None:
        self.path = directory / f"runner-{os.getpid()}.json"
        self.runner = {"pid": os.getpid(), "start": process_start(os.getpid()), "argv": sys.argv}
        self.procs: list[dict[str, object]] = []

    def add(self, proc: Proc) -> None:
        assert proc.popen is not None
        self.procs.append({"name": proc.name, "pid": proc.popen.pid, "start": process_start(proc.popen.pid),
                           "command": proc.command})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"runner": self.runner, "procs": self.procs}, indent=2), encoding="utf-8")

    def remove(self) -> None:
        self.path.unlink(missing_ok=True)


def stop_all(procs: list[Proc], log: Log) -> None:
    alive = [p for p in procs if p.popen is not None and p.popen.poll() is None]
    for p in alive:
        log.event(p, "stopping")
        try:
            os.killpg(p.popen.pid, signal.SIGTERM)  # type: ignore[union-attr]
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + STOP_GRACE_S
    for p in alive:
        try:
            p.popen.wait(max(0.1, deadline - time.monotonic()))  # type: ignore[union-attr]
        except subprocess.TimeoutExpired:
            log.event(p, f"still running after {STOP_GRACE_S} s: killed", "WARNING")
            try:
                os.killpg(p.popen.pid, signal.SIGKILL)  # type: ignore[union-attr]
            except ProcessLookupError:
                pass
    for p in procs:
        if p.logfile is not None:
            p.logfile.close()


def add_runner_args(parser: argparse.ArgumentParser) -> None:
    """The options `make dev` and `make up` share."""
    parser.add_argument("names", nargs="*", help="only these processes (default: all)")
    parser.add_argument("--skip", nargs="*", default=[], help="all but these")
    parser.add_argument("--procfile", default=str(PROCFILE))
    parser.add_argument("--log-dir", default=str(LOG_DIR), help="where <name>.log files go (default: logs/)")
    parser.add_argument("--log-max-mb", type=float, default=LOG_MAX_BYTES / 1024 / 1024,
                        help="size at which a log file is rotated to <name>.log.1 (default 10)")
    parser.add_argument("--no-log-files", action="store_true", help="console only, no logs/<name>.log")


def prepare(parser: argparse.ArgumentParser, args: argparse.Namespace) -> tuple[list[Proc], Log]:
    """The selected processes, coloured, and the console log."""
    try:
        procs = select(parse_procfile(Path(args.procfile).read_text(encoding="utf-8")), args.names, args.skip)
    except ValueError as exc:
        parser.error(str(exc))
    for i, p in enumerate(procs):
        p.color = COLORS[i % len(COLORS)]
    return procs, Log(max(len(p.name) for p in [*procs, Proc("dev", "")]), sys.stdout.isatty())


def stop_on_signals() -> threading.Event:
    stopping = threading.Event()

    def on_signal(signum: int, _frame: object) -> None:
        stopping.set()

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    return stopping


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dev", description=__doc__.splitlines()[0])
    add_runner_args(parser)
    args = parser.parse_args(argv)
    procs, log = prepare(parser, args)
    return run(procs, log, stop_on_signals(), log_dir=None if args.no_log_files else Path(args.log_dir),
               log_max_bytes=int(args.log_max_mb * 1024 * 1024), state_dir=STATE_DIR)


def run(procs: list[Proc], log: Log, stopping: threading.Event, *, log_dir: Path | None = None,
        log_max_bytes: int = LOG_MAX_BYTES, state_dir: Path | None = None,
        on_started: Callable[[list[Proc], list[Proc], threading.Event], None] | None = None) -> int:
    """Start what is not running yet, watch it until `stopping` is set (then stop it), log every exit.
    `on_started(procs, started, stopping)` runs once every start was tried (`make up`: wait, table, browser)."""
    state = State(state_dir) if state_dir is not None else None
    started: list[Proc] = []
    try:
        for p in procs:
            if stopping.is_set():
                break
            if start(p, log, log_dir, log_max_bytes):
                started.append(p)
                if state is not None:
                    state.add(p)
        if on_started is not None and not stopping.is_set():
            on_started(procs, started, stopping)
        if not started:
            log.line(None, "nothing to start: every process is already running or skipped (see above)")
            return 0
        log.line(None, f"{len(started)} started, {len(procs) - len(started)} not started (running already or "
                       f"skipped, see above); Ctrl-C stops the {len(started)} started here")
        while not stopping.is_set():
            for p in started:
                code = p.popen.poll() if p.popen else None
                if code is not None:
                    mark_exited(p, log, code)
            if all(p.state == "exited" for p in started):
                log.line(None, "every process started here has exited")
                return 1
            stopping.wait(0.5)
    finally:
        stop_all(started, log)
        if state is not None:
            state.remove()
    return 0


if __name__ == "__main__":
    sys.exit(main())
