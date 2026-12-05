#!/usr/bin/env python3
"""`make health`: the orchestrator's `GET /health` as a table (every service, its status, time and breaker).

    python3 scripts/health.py [--url http://127.0.0.1:8060] [--json]

Exit 0 when the orchestrator answers (status ok or degraded), 1 when it is down or does not answer.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def fetch(url: str, timeout: float) -> dict:
    try:
        with urllib.request.urlopen(f"{url.rstrip('/')}/health", timeout=timeout) as response:  # noqa: S310
            return json.load(response)
    except urllib.error.HTTPError as exc:  # a 503 still carries the report
        return json.load(exc)


def render(report: dict) -> str:
    rows = [("service", "status", "ms", "breaker", "detail")]
    for name, h in sorted(report.get("services", {}).items()):
        breaker = h.get("breaker") or {}
        state = breaker.get("state", "-")
        if state != "closed" and breaker:
            state += f" ({breaker.get('failures', 0)} failures, retry in {breaker.get('retry_in_s', 0)} s)"
        detail = ", ".join(f"{k}={v}" for k, v in (h.get("detail") or {}).items())
        rows.append((name, h.get("status", "?"), str(h.get("ms", "")), state, detail[:70]))
    widths = [max(len(r[i]) for r in rows) for i in range(4)]
    lines = [f"orchestrator: {report.get('status', '?')}"]
    lines += ["  ".join(r[i].ljust(widths[i]) for i in range(4)) + "  " + r[4] for r in rows]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="health", description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=os.environ.get("ORCHESTRATOR_URL", "http://127.0.0.1:8060"))
    parser.add_argument("--json", action="store_true", help="print the raw JSON")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args(argv)
    try:
        report = fetch(args.url, args.timeout)
    except (OSError, ValueError) as exc:
        print(f"orchestrator does not answer at {args.url}/health ({exc.__class__.__name__}); `make dev` starts it",
              file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2) if args.json else render(report))
    return 0 if report.get("status") in ("ok", "degraded") else 1


if __name__ == "__main__":
    sys.exit(main())
