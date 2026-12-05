#!/usr/bin/env python3
"""`make doctor`: is this machine ready for `make up` (or `make dev`)? One table, with how to fix each problem.

    python3 scripts/doctor.py [--procfile Procfile] [--offline] [--timeout 10]

Checks: the keys a teammate needs are set (names only: a value is never printed), the knowledge-api that
answer-engine uses answers /health and one authenticated tiny search, Apertus answers GET /models, the ports of
the Procfile are free or already ours, and uv and pnpm are installed. `--offline` skips the network checks.
Exit 0 when nothing failed (warnings allowed), 1 otherwise. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dev  # noqa: E402  (Procfile parsing, .env reading, the knowledge URL rule: one implementation)

ROOT = dev.ROOT
OK, WARN, FAIL = "ok", "warn", "FAIL"
DEFAULT_LLM_URL = "https://gateway.keera.ch/api/v1"
MIN_UV = (0, 5)
MIN_PNPM = (9, 0)  # pnpm-lock.yaml is lockfile v9


@dataclass
class Row:
    check: str
    status: str
    detail: str
    fix: str = ""


def _files(root: Path, *names: str) -> tuple[Path, ...]:
    return tuple(root / n for n in names)


def llm_files(root: Path) -> tuple[Path, ...]:
    """Where apertus-client looks for LLM_* (after the environment): the repo-root .env, then apertus-client/.env."""
    return _files(root, ".env", "apertus-client/.env")


def elevenlabs_files(root: Path) -> tuple[Path, ...]:
    return _files(root, "tts-api/.env", "detection-transcription/.env")


def knowledge_is_local(root: Path, procs: list[dev.Proc]) -> bool:
    url = dev.knowledge_url(root)
    health = next((p.health for p in procs if p.name == "knowledge" and p.health), dev.DEFAULT_KNOWLEDGE_URL + "/")
    return dev.same_endpoint(url, health)


# ---------------------------------------------------------------- keys


def check_keys(root: Path, procs: list[dev.Proc]) -> list[Row]:
    rows = []
    if dev.setting("LLM_API_KEY", *llm_files(root)):
        rows.append(Row("key LLM_API_KEY", OK, "set (Apertus)"))
    else:
        rows.append(Row("key LLM_API_KEY", FAIL, "missing: every answer needs Apertus",
                        "cp apertus-client/.env.example apertus-client/.env and fill in LLM_API_KEY"))
    if dev.setting("ELEVENLABS_API_KEY", *elevenlabs_files(root)):
        rows.append(Row("key ELEVENLABS_API_KEY", OK, "set (speech out, Speech-in)"))
    else:
        rows.append(Row("key ELEVENLABS_API_KEY", WARN, "missing: no voice in or out (typed turns still work)",
                        "fill in ELEVENLABS_API_KEY in tts-api/.env (Speech-in reads it from there too)"))
    if knowledge_is_local(root, procs):
        if dev.read_env_file(root / "knowledge-api" / ".env").get("KNOWLEDGE_DATABASE_URL"):
            rows.append(Row("key KNOWLEDGE_DATABASE_URL", OK, "set: local knowledge-api (needs `make tunnel`)"))
        else:
            rows.append(Row("knowledge-api", WARN, "answer-engine points at a local knowledge-api that cannot run "
                            "(no knowledge-api/.env): answers come from the fact sheet",
                            "teammates: set KNOWLEDGE_API_URL and KNOWLEDGE_API_KEY in answer-engine/.env "
                            "(answer-engine/.env.example)"))
    elif dev.setting("KNOWLEDGE_API_KEY", root / "answer-engine" / ".env"):
        rows.append(Row("key KNOWLEDGE_API_KEY", OK, "set (hosted knowledge-api)"))
    else:
        rows.append(Row("key KNOWLEDGE_API_KEY", FAIL, "missing: the hosted knowledge-api answers 401, answers "
                        "come from the fact sheet", "put the key you were given in answer-engine/.env"))
    return rows


# ---------------------------------------------------------------- network


def http(method: str, url: str, *, headers: dict[str, str] | None = None, body: dict | None = None,
         timeout: float = 10.0) -> tuple[int | None, object, str]:
    """(status, parsed JSON or None, error kind). Never raises; never returns a header value."""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Accept": "application/json", "User-Agent": "css-voicebot-doctor",
        **({"Content-Type": "application/json"} if data else {}), **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (configured URLs)
            raw = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code, None, ""
    except (OSError, ValueError) as exc:
        return None, None, type(exc).__name__
    try:
        return status, json.loads(raw or b"null"), ""
    except ValueError:
        return status, None, "not JSON"


def check_knowledge(root: Path, procs: list[dev.Proc], timeout: float) -> list[Row]:
    url = dev.knowledge_url(root).rstrip("/")
    where = f"{urlsplit(url).scheme}://{urlsplit(url).netloc}"
    local = knowledge_is_local(root, procs)
    if local and not (root / "knowledge-api" / ".env").is_file():
        return []  # reported by check_keys: nothing to reach
    status, data, err = http("GET", f"{url}/health", timeout=timeout)
    if status != 200:
        fix = ("start it (`make up`, with `make tunnel` open)" if local else
               "check your network; ask the team whether the hosted knowledge-api is up")
        return [Row("knowledge-api /health", FAIL, f"{where}: {err or f'HTTP {status}'}", fix)]
    health = data if isinstance(data, dict) else {}
    rows = [Row("knowledge-api /health", OK if health.get("status") == "ok" else WARN,
                f"{where}: {health.get('status', '?')} (postgres={health.get('postgres')}, "
                f"qdrant={health.get('qdrant')})",
                "" if health.get("status") == "ok" else "degraded: keyword search only; tell the team")]
    key = dev.setting("KNOWLEDGE_API_KEY", root / "answer-engine" / ".env")
    status, data, err = http("POST", f"{url}/v1/search", timeout=timeout + 20,
                             headers={"X-API-Key": key} if key else {},
                             body={"query": "Franchise", "lang": "de", "top_k": 1, "max_chars": 500})
    if status == 200 and isinstance(data, dict):
        n = len(data.get("results") or [])
        rows.append(Row("knowledge-api search", OK if n else WARN, f"authenticated search: {n} result(s)",
                        "" if n else "the corpus answered nothing for 'Franchise': tell the team"))
    elif status in (401, 403):
        rows.append(Row("knowledge-api search", FAIL, f"HTTP {status}: the key is missing or wrong",
                        "copy KNOWLEDGE_API_KEY again into answer-engine/.env (no quotes, no spaces)"))
    else:
        rows.append(Row("knowledge-api search", FAIL, err or f"HTTP {status}", "retry; then tell the team"))
    return rows


def check_apertus(root: Path, timeout: float) -> list[Row]:
    key = dev.setting("LLM_API_KEY", *llm_files(root))
    if not key:
        return []  # reported by check_keys
    base = (dev.setting("LLM_BASE_URL", *llm_files(root)) or DEFAULT_LLM_URL).rstrip("/")
    status, data, err = http("GET", f"{base}/models", headers={"Authorization": f"Bearer {key}"}, timeout=timeout)
    host = urlsplit(base).netloc
    if status == 200:
        models = [m.get("id") for m in (data or {}).get("data", []) if isinstance(m, dict)] \
            if isinstance(data, dict) else []
        return [Row("Apertus /models", OK, f"{host}: {len(models)} model(s)")]
    if status in (401, 403):
        return [Row("Apertus /models", FAIL, f"{host}: HTTP {status}, the key is refused",
                    "check LLM_API_KEY in apertus-client/.env")]
    return [Row("Apertus /models", FAIL, f"{host}: {err or f'HTTP {status}'}",
                "check LLM_BASE_URL and your network")]


# ---------------------------------------------------------------- ports and tools


def check_ports(root: Path, procs: list[dev.Proc]) -> list[Row]:
    rows = []
    for p in procs:
        if not p.health:
            continue
        port = urlsplit(p.health).port
        reason = dev.skip_reason(p, root)
        status = dev.probe(p.health)
        if status is not None:
            rows.append(Row(f"port {port} ({p.name})", OK, f"ours: already running (/health {status})"))
        elif dev.port_taken(p.health):
            rows.append(Row(f"port {port} ({p.name})", FAIL, "taken by a program that is not this service",
                            f"stop it (lsof -nP -iTCP:{port} -sTCP:LISTEN), or `make up SKIP={p.name}`"))
        elif reason:
            rows.append(Row(f"port {port} ({p.name})", OK, "free; `make up` will skip it: "
                            + reason.removeprefix("not started: ").split(";")[0]))
        else:
            rows.append(Row(f"port {port} ({p.name})", OK, "free"))
    return rows


def version_of(tool: str) -> tuple[str, tuple[int, ...]] | None:
    path = shutil.which(tool)
    if not path:
        return None
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=15, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", out)
    if not match:
        return out.strip()[:40], ()
    return match.group(0), tuple(int(g) for g in match.groups() if g is not None)


def check_tools() -> list[Row]:
    rows = []
    for tool, minimum, fix in (
        ("uv", MIN_UV, "install uv: curl -LsSf https://astral.sh/uv/install.sh | sh"),
        ("pnpm", MIN_PNPM, "install pnpm: corepack enable pnpm (or npm i -g pnpm)"),
    ):
        found = version_of(tool)
        want = ".".join(map(str, minimum))
        if found is None:
            rows.append(Row(tool, FAIL, "not installed", fix))
        elif found[1] and found[1] < minimum:
            rows.append(Row(tool, FAIL, f"{found[0]} (need {want}+)", fix.replace("install", "upgrade", 1)))
        else:
            rows.append(Row(tool, OK, found[0]))
    return rows


# ---------------------------------------------------------------- report


def render(rows: list[Row]) -> str:
    table = [("check", "status", "detail", "how to fix")] + [(r.check, r.status, r.detail, r.fix) for r in rows]
    widths = [max(len(r[i]) for r in table) for i in range(3)]
    return "\n".join("  ".join(r[i].ljust(widths[i]) for i in range(3)) + "  " + r[3] for r in table).rstrip()


def run_checks(root: Path, procfile: Path, *, offline: bool = False, timeout: float = 10.0) -> list[Row]:
    procs = dev.parse_procfile(procfile.read_text(encoding="utf-8"))
    rows = check_keys(root, procs)
    if not offline:
        rows += check_knowledge(root, procs, timeout) + check_apertus(root, timeout)
    return rows + check_ports(root, procs) + check_tools()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="doctor", description=__doc__.splitlines()[0])
    parser.add_argument("--procfile", default=str(dev.PROCFILE))
    parser.add_argument("--offline", action="store_true", help="skip knowledge-api and Apertus")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args(argv)
    rows = run_checks(ROOT, Path(args.procfile), offline=args.offline, timeout=args.timeout)
    print(render(rows))
    failed = [r for r in rows if r.status == FAIL]
    warned = [r for r in rows if r.status == WARN]
    print(f"\n{len(failed)} failed, {len(warned)} warning(s)" + ("" if failed else ": ready for `make up`"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
