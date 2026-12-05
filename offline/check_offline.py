"""Sovereignty check for the air-gapped variant: every endpoint the voicebot is configured with must be on this
machine (or a private network), no cloud key may be set, and no model may be downloaded at runtime.

    python offline/check_offline.py                    # reads offline/.env (else offline.env.example) + environment
    python offline/check_offline.py --env my.env --probe   # also calls each local service's health route

Exit code 0 = air-gapped as configured, 1 = something points outside or a rule is broken. Standard library only.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent

# variable -> health route to probe (None: only the address is checked)
ENDPOINTS: dict[str, str | None] = {
    "LLM_BASE_URL": "/models",
    "SPEECH_IN_URL": "/health",
    "TTS_API_URL": "/healthz",
    "KNOWLEDGE_API_URL": "/health",
    "ANSWER_ENGINE_URL": "/health",
    "KNOWLEDGE_DATABASE_URL": None,
    "KNOWLEDGE_QDRANT_URL": None,
    "TTS_ELEVENLABS_BASE_URL": None,
}
CLOUD_KEYS = ("TTS_ELEVENLABS_API_KEY", "ELEVENLABS_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "HF_TOKEN")
REQUIRED = {"STT_BACKEND": "whisper", "HF_HUB_OFFLINE": "1"}


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split(" #", 1)[0].strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip("'\"")
    return values


def is_local(url: str) -> bool:
    """Loopback, a private/link-local address, or a single-label host name (a container on the same network)."""
    host = urlparse(url if "://" in url else f"//{url}").hostname or ""
    if host in ("localhost", "host.docker.internal") or ("." not in host and host):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host.endswith((".local", ".internal", ".lan"))
    return ip.is_loopback or ip.is_private or ip.is_link_local


def check(env: dict[str, str]) -> list[tuple[str, bool, str]]:
    rows: list[tuple[str, bool, str]] = []
    for var in ENDPOINTS:
        url = env.get(var, "")
        if url:
            rows.append((var, is_local(url), urlparse(url).hostname or url))
    for var in CLOUD_KEYS:
        if env.get(var):
            rows.append((var, False, "a cloud key is set: leave it empty offline"))
    for var, want in REQUIRED.items():
        rows.append((var, env.get(var) == want, f"{env.get(var) or '(unset)'} (needs {want})"))
    if env.get("STT_BACKEND") == "nemotron":
        rows.append(("STT_BACKEND", False, "nemotron runs as an HF Job, not offline"))
    return rows


def probe(env: dict[str, str]) -> list[tuple[str, bool, str]]:
    rows = []
    for var, route in ENDPOINTS.items():
        if route is None or not env.get(var):
            continue
        url = env[var].rstrip("/") + route
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {env.get('LLM_API_KEY', 'local')}"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:  # noqa: S310 (local URL, checked above)
                body = r.read(2000).decode("utf-8", "replace")
            detail = f"{r.status}"
            if var == "LLM_BASE_URL":
                detail += " models: " + ", ".join(m.get("id", "?") for m in json.loads(body).get("data", []))
            rows.append((f"{var} reachable", True, detail))
        except Exception as exc:  # noqa: BLE001 (report, do not crash)
            rows.append((f"{var} reachable", False, f"{url}: {exc}"))
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--env", type=Path, help="env file (default offline/.env, else offline/offline.env.example)")
    ap.add_argument("--probe", action="store_true", help="also call the local services' health routes")
    args = ap.parse_args(argv)
    path = args.env or next((p for p in (HERE / ".env", HERE / "offline.env.example") if p.is_file()))
    env = {**read_env(path), **{k: v for k, v in os.environ.items() if k in {*ENDPOINTS, *CLOUD_KEYS, *REQUIRED}}}
    rows = check(env) + (probe(env) if args.probe else [])
    print(f"air-gap check ({path.name})")
    for name, ok, detail in rows:
        print(f"  {'OK  ' if ok else 'FAIL'} {name:28} {detail}")
    failed = [r for r in rows if not r[1]]
    print("air-gapped as configured" if not failed else f"{len(failed)} problem(s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
