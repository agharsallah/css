"""Command line: orchestrator serve | eval. Run `orchestrator <command> --help`."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    from .api import create_app
    from .settings import Settings

    settings = Settings()
    uvicorn.run(create_app(settings), host=args.host or settings.host, port=args.port or settings.port)


def cmd_eval(args: argparse.Namespace) -> None:
    from .eval import EvalOptions, run_eval

    options = EvalOptions(data=Path(args.data).resolve(), split=args.split, sample_per_type=args.sample_per_type,
                          limit=args.limit, ids=args.ids, max_failures=args.max_failures,
                          concurrency=args.concurrency, name=args.name, audio=args.audio,
                          speech_out=args.speech_out,
                          **({"audio_dir": Path(args.audio_dir).resolve()} if args.audio_dir else {}))
    out = asyncio.run(run_eval(options))
    print(out["report"])
    print(f"saved: {out['run_dir']}")


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    from .eval import DEFAULT_DATA

    parser = argparse.ArgumentParser(prog="orchestrator", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("serve", help="run the HTTP API (default 127.0.0.1:8060)")
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("eval", help="run Evals cases through the chain, score per layer, save the run")
    p.add_argument("--data", default=str(DEFAULT_DATA), help="eval cases (JSONL); never fewshot.jsonl")
    p.add_argument("--split", choices=["dev", "holdout", "all"], default="all",
                   help="fixed 70/30 cut by case-id hash; holdout: once per step, scores only")
    p.add_argument("--sample-per-type", type=int, help="first K cases of each type, in each split")
    p.add_argument("--limit", type=int, help="at most N cases (round-robin over split and type)")
    p.add_argument("--ids", nargs="*", help="exactly these case ids")
    p.add_argument("--max-failures", type=int, default=5,
                   help="stop when this many turns failed in the chain (a service is down); 0 = never")
    p.add_argument("--concurrency", type=int, default=4, help="cases in flight at once")
    p.add_argument("--name", default="run", help="suffix of the run folder: eval_runs/<timestamp>-<name>")
    p.add_argument("--audio", action="store_true",
                   help="layer Speech-in: the evals50 clips through /v1/transcribe's code, then the chain "
                        "(the selection options pick cases; both voices of each)")
    p.add_argument("--audio-dir", help="clips <variety>_<case id>_<m|f>.wav (default: "
                                       "research/synthetic-dialects/audio/evals50)")
    p.add_argument("--speech-out", type=int, metavar="K",
                   help="layer Speech-out: round trip (tts-api -> Speech-in) on K answers per split "
                        "(default: 10 with --audio, else 0)")
    p.set_defaults(func=cmd_eval)

    args = parser.parse_args(argv)
    try:
        args.func(args)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
