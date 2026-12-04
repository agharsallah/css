"""Start and stop the crawler's systemd jobs from the dashboard (the server runs runs manually for now).

Each job is a oneshot unit ``bagcorpus-<name>.service``; a polkit rule lets the dashboard's user start and stop
exactly those units, nothing else. Without BAGCORPUS_CONTROL_JOBS (a laptop) the panel is not shown.
"""

from __future__ import annotations

import re
import subprocess

_NAME = re.compile(r"^[a-z][a-z0-9-]{0,30}$")


def unit(job: str) -> str:
    return f"bagcorpus-{job}.service"


def state(job: str) -> dict:
    return {"job": job, **state_of(unit(job))}


def state_of(name: str) -> dict:
    """active / activating (running) / inactive / failed, and when the current or last run started."""
    try:
        out = subprocess.run(
            ["systemctl", "show", name, "-p", "ActiveState", "-p", "Result",
             "-p", "ExecMainStartTimestamp", "-p", "ExecMainExitTimestamp"],
            capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"state": "unknown", "error": str(exc)}
    props = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    active = props.get("ActiveState", "unknown")
    return {"state": active, "running": active in ("active", "activating", "deactivating"),
            "result": props.get("Result", ""), "started": props.get("ExecMainStartTimestamp", ""),
            "ended": props.get("ExecMainExitTimestamp", "")}


CHOOSABLE = ("pages", "press_releases", "css_pages", "documents", "export", "index")


def run_unit(steps: list[str]) -> str:
    """bagcorpus-run@pages-export-index.service: the steps in pipeline order, '-' separated."""
    return f"bagcorpus-run@{'-'.join(s for s in CHOOSABLE if s in steps)}.service"


def manual_runs() -> list[dict]:
    """Every loaded bagcorpus-run@… unit: running ones and the last finished ones."""
    try:
        out = subprocess.run(["systemctl", "list-units", "--all", "--plain", "--no-legend", "bagcorpus-run@*"],
                             capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    runs = []
    for line in out.splitlines():
        parts = line.split()
        if parts and parts[0].startswith("bagcorpus-run@"):
            name = parts[0]
            runs.append({"unit": name, "steps": name.split("@", 1)[1].removesuffix(".service").replace("-", ", "),
                         **state_of(name)})
    return runs


def start_steps(steps: list[str]) -> tuple[bool, str]:
    if not steps or any(s not in CHOOSABLE for s in steps):
        return False, "choose at least one step"
    return _systemctl("start", run_unit(steps))


def stop_unit(name: str) -> tuple[bool, str]:
    if not re.match(r"^bagcorpus-run@[a-z_-]+\.service$", name):
        return False, "unknown unit"
    return _systemctl("stop", name)


def _systemctl(action: str, name: str) -> tuple[bool, str]:
    try:
        r = subprocess.run(["systemctl", action, "--no-block", name], capture_output=True, text=True,
                           timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def act(job: str, action: str) -> tuple[bool, str]:
    if action not in ("start", "stop") or not _NAME.match(job):
        return False, "unknown action"
    try:
        r = subprocess.run(["systemctl", action, "--no-block", unit(job)],
                           capture_output=True, text=True, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stderr or r.stdout).strip()
