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


# `orchestrator eval` exit codes (make eval-smoke / make eval read them)
EXIT_GATE_FAILED = 1  # --strict: a gate failed (see eval/full.py strict_failures)
EXIT_REFUSED = 2  # --max-calls: the run's estimated Apertus calls are above the budget (argparse errors are 2 too)
EXIT_WORSE = 3  # --fail-on-worse: something got worse against the --compare run


def cmd_eval(args: argparse.Namespace) -> None:
    from .eval import BudgetExceeded, EvalOptions, compare_saved, run_eval

    if args.current:  # two saved runs: no new run, no service, no model call
        if not args.compare:
            sys.exit("--current needs --compare <run>")
        result = compare_saved(Path(args.compare).resolve(), Path(args.current).resolve())
        print(result["report"])
        if args.fail_on_worse and result["worse"]:
            sys.exit(EXIT_WORSE)
        return
    options = EvalOptions(data=Path(args.data).resolve(), split=args.split, sample_per_type=args.sample_per_type,
                          limit=args.limit, ids=args.ids, max_failures=args.max_failures,
                          concurrency=args.concurrency, name=args.name, judge=not args.no_judge,
                          judge_sample=args.judge_sample,
                          compare_to=Path(args.compare_to).resolve() if args.compare_to else None,
                          audio=args.audio, speech_out=args.speech_out, audio_limit=args.audio_limit,
                          speech_out_limit=args.speech_out_limit,
                          full=args.full, robustness=args.robustness, noise_seed=args.noise_seed,
                          max_calls=args.max_calls, dry_run=args.dry_run,
                          compare=Path(args.compare).resolve() if args.compare else None,
                          **({"audio_dir": Path(args.audio_dir).resolve()} if args.audio_dir else {}))
    if args.knowledge_url:
        options.knowledge_url = args.knowledge_url
    try:
        out = asyncio.run(run_eval(options))
    except BudgetExceeded as exc:
        print(exc, file=sys.stderr)
        sys.exit(EXIT_REFUSED)
    print(out["report"])
    if out["run_dir"] is None:  # --dry-run
        return
    print(f"saved: {out['run_dir']}")
    failed = out["strict_failures"]
    if failed:
        print(f"{len(failed)} gate(s) fail" + ("" if args.strict else " (exit 0 without --strict)") + ":")
        for f in failed:
            print(f"  {f['layer']} · {f['metric']} ({f['split']}): {f['status']}")
    if args.strict and failed:
        sys.exit(EXIT_GATE_FAILED)
    if args.fail_on_worse and out["compare"] and out["compare"]["worse"]:
        sys.exit(EXIT_WORSE)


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
    p.add_argument("--audio-limit", type=_non_negative, metavar="N",
                   help="at most N Speech-in clips in all (each a paid call with ElevenLabs Scribe), round-robin over "
                        "split and variety; 0 = no clip (default: every clip of the selection)")
    p.add_argument("--speech-out-limit", type=_non_negative, metavar="M",
                   help="at most M speech-out round trips in all (each a TTS + a Speech-in call), the splits in "
                        "turn; 0 = none (default: --speech-out K per split)")
    p.add_argument("--full", action="store_true",
                   help="every layer of the quality bar, one report: robustness on every case, the judge on every "
                        "answer, Speech-in and Speech-out when their services answer /health (else 'not run')")
    p.add_argument("--robustness", type=int, metavar="K",
                   help="layer Robustness: K cases per split again as dialect wording, transcript and noisy "
                        "transcript (default: every case with --full, else 0)")
    p.add_argument("--noise-seed", type=int, default=0, help="seed of the noisy transcript (default 0)")
    p.add_argument("--max-calls", type=int, metavar="N",
                   help=f"refuse the run (exit {EXIT_REFUSED}) when its estimated Apertus calls are above N")
    p.add_argument("--strict", action="store_true",
                   help=f"exit {EXIT_GATE_FAILED} when a gate fails (holdout, or dev in a dev-only run; absolute "
                        "gates also on fewer than 20 cases)")
    p.add_argument("--compare", metavar="RUN",
                   help="list what got worse against this saved run, case by case and per layer metric")
    p.add_argument("--current", metavar="RUN",
                   help="with --compare: compare this saved run instead of running a new one (no calls)")
    p.add_argument("--fail-on-worse", action="store_true",
                   help=f"with --compare: exit {EXIT_WORSE} when something got worse")
    p.add_argument("--dry-run", action="store_true",
                   help="print the selection and the Apertus budget, then stop (only /health is called)")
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
