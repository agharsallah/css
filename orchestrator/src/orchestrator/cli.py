"""Command line: orchestrator serve | eval | judge-calibrate | dialects. Run `orchestrator <command> --help`."""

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
                          concurrency=args.concurrency, name=args.name, judge=not args.no_judge,
                          judge_sample=args.judge_sample,
                          compare_to=Path(args.compare_to).resolve() if args.compare_to else None,
                          audio=args.audio, speech_out=args.speech_out,
                          **({"audio_dir": Path(args.audio_dir).resolve()} if args.audio_dir else {}))
    if args.knowledge_url:
        options.knowledge_url = args.knowledge_url
    out = asyncio.run(run_eval(options))
    print(out["report"])
    print(f"saved: {out['run_dir']}")


def cmd_judge_calibrate(args: argparse.Namespace) -> None:
    import json

    from .eval import calibrate_judge

    result = asyncio.run(calibrate_judge(Path(args.data).resolve(), args.sample_per_type))
    summary = {k: result[k] for k in ("prompt_version", "model", "cases", "answers", "scored", "errors", "mean",
                                      "min", "distribution", "passed")}
    print(json.dumps(summary, indent=2))
    for row in result["below_pass"]:
        print(f"below {row['id']} t{row['turn']} ({row['behaviour']}): {row['score']} {row['reason']}")
    print(f"saved: {result['folder']}")
    if not result["passed"]:
        sys.exit(1)


def cmd_traces_prune(args: argparse.Namespace) -> None:
    from .settings import Settings
    from .trace_files import prune

    directory = Path(args.dir).resolve() if args.dir else Settings().traces_dir
    result = prune(directory, args.days, dry_run=args.dry_run)
    verb = "would remove" if args.dry_run else "removed"
    for f in result.removed:
        print(f"{verb} {f.path}")
    print(f"{verb} {len(result.removed)} file(s), {result.bytes_removed / 1e6:.1f} MB, days before "
          f"{result.cutoff.isoformat()}; kept {len(result.kept)} in {directory}")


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
    p.add_argument("--knowledge-url", help="knowledge-api for the Retrieval layer (default: $KNOWLEDGE_API_URL "
                                           "or http://127.0.0.1:8030)")
    p.add_argument("--no-judge", action="store_true", help="skip the Answer: meaningful layer (no judge calls)")
    p.add_argument("--judge-sample", type=int, help="judge at most N generated answers per split")
    p.add_argument("--compare-to", help="run folder to compare every layer metric with (default: the last run)")
    p.add_argument("--audio", action="store_true",
                   help="layer Speech-in: the evals50 clips through /v1/transcribe's code, then the chain "
                        "(the selection options pick cases; both voices of each)")
    p.add_argument("--audio-dir", help="clips <variety>_<case id>_<m|f>.wav (default: "
                                       "research/synthetic-dialects/audio/evals50)")
    p.add_argument("--speech-out", type=int, metavar="K",
                   help="layer Speech-out: round trip (tts-api -> Speech-in) on K answers per split "
                        "(default: 10 with --audio, else 0)")
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("judge-calibrate", help="score the dev cases' reference answers with the judge; saves the "
                                               "calibration that freezes the judge prompt")
    p.add_argument("--data", default=str(DEFAULT_DATA))
    p.add_argument("--sample-per-type", type=int, help="first K dev cases of each type")
    p.set_defaults(func=cmd_judge_calibrate)

    p = sub.add_parser("traces", help="the trace files (traces/<date>.jsonl)")
    traces = p.add_subparsers(dest="traces_command", required=True)
    p = traces.add_parser("prune", help="delete the trace files of days more than N days before today (UTC)")
    p.add_argument("--days", type=_non_negative, required=True, help="keep today and the N days before it")
    p.add_argument("--dry-run", action="store_true", help="only print what would be removed")
    p.add_argument("--dir", help="trace folder (default: the settings' traces_dir, orchestrator/traces)")
    p.set_defaults(func=cmd_traces_prune)

    from .eval.dialects import register as register_dialects

    register_dialects(sub)  # orchestrator dialects: the dialect end-to-end suite (eval/dialects.py)

    args = parser.parse_args(argv)
    try:
        args.func(args)
    except KeyboardInterrupt:
        sys.exit(130)


def _non_negative(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return number


if __name__ == "__main__":
    main()
