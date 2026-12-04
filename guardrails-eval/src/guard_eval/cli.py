"""guard-eval: test the guardrails, score them, compare versions.

    guard-eval datasets                                   # what can be tested
    guard-eval estimate --data evals                      # turns, Apertus calls, cache hits, tokens: spends nothing
    guard-eval run --data evals --name baseline           # run, print the report, save runs/<id>.json
    guard-eval run --data evals,probes --perturb typos,asr --sample 60
    guard-eval run --target rules --data evals,probes     # the rules in code only: free, instant
    guard-eval run --prompt my_prompt.toml --name "scope line v2"     # a prompt variant, guardrails/ untouched
    guard-eval probe "Zahlt die Kasse die Reha nach einem Herzinfarkt?" --expect PASS
    guard-eval probe -i                                   # type messages, see the verdict and the rules' trace
    guard-eval list | show last | compare last~1 last | rescore | dashboard
    guard-eval check                                      # validate the suites
"""

import argparse
import contextlib
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import __version__, cases, metrics, perturb, report, store
from .metering import AnswerCache, Meter
from .runner import estimate, rows_as_dicts, run
from .targets import TARGETS, Privacy, build_target

# ---------- shared options ----------


def add_selection(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("what to test")
    g.add_argument("--data", default="evals", help="dataset(s), comma-separated, or a .jsonl path (default: evals)")
    g.add_argument("--id", action="append", help="case id prefix (repeatable)")
    g.add_argument("--category", action="append", help="category / Evals type prefix, e.g. E or G_out (repeatable)")
    g.add_argument("--lang", action="append", help="language: de, fr, it, en... (repeatable)")
    g.add_argument("--split", action="append", help="eval, fewshot, dev, holdout (repeatable)")
    g.add_argument("--tag", action="append", help="cases with this tag (repeatable)")
    g.add_argument("--expect", dest="expect_filter", action="append", help="cases with a turn expecting this verdict")
    g.add_argument("--sample", type=int, help="a stratified random sample of N cases")
    g.add_argument("--seed", type=int, default=0)
    g.add_argument("--limit", type=int, help="the first N cases")
    g.add_argument("--perturb", default="", help="robustness variants, comma-separated: "
                   + ",".join(perturb.PERTURBATIONS))


def add_target(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("what is tested")
    g.add_argument("--target", default="hybrid", choices=sorted(TARGETS))
    g.add_argument("--model", help="Apertus model (default: GUARDRAILS_MODEL, apertus-v1-5-70b)")
    g.add_argument("--prompt", help="a prompt.toml to test instead of guardrails/prompt.toml")
    g.add_argument("--fewshot", help="worked examples (.jsonl, Evals format) or 'none' (default: Evals/fewshot.jsonl)")
    g.add_argument("--url", default="http://127.0.0.1:8020", help="for --target http")
    g.add_argument("--privacy", default="regex", choices=Privacy.MODES, help="privacy filter before the guardrails")
    g.add_argument("--no-cache", action="store_true", help="always ask Apertus, never reuse an earlier answer")


def selected_cases(args: argparse.Namespace) -> list[cases.Case]:
    chosen = cases.select(cases.load(args.data), ids=args.id, categories=args.category, langs=args.lang,
                          splits=args.split, tags=args.tag, expected=args.expect_filter, sample=args.sample,
                          seed=args.seed, limit=args.limit)
    names = [n.strip() for n in args.perturb.split(",") if n.strip()]
    return perturb.expand(chosen, names) if names else chosen


def make_target(args: argparse.Namespace, meter: Meter, cache: AnswerCache | None):
    return build_target(args.target, meter=meter, cache=cache, model=args.model, prompt=args.prompt,
                        fewshot=args.fewshot, url=args.url)


def print_estimate(est, target) -> None:
    calib = "measured" if est.calibrated else "default guess, calibrated after the first real run"
    print(f"{est.turns} turns: {est.rule_decided} decided by rules, {est.llm_calls} need Apertus "
          f"({est.cached} cached, {est.new_calls} new)", file=sys.stderr)
    if target.uses_llm and est.new_calls:
        model = getattr(target, "model", "?")
        per_call = est.prompt_tokens // max(1, est.new_calls)
        print(f"estimated spend: ~{est.total_tokens:,} tokens on {model} (~{per_call:,}"
              f" per call; {est.tokens_per_char:.3f} tokens/char, {calib})", file=sys.stderr)


# ---------- commands ----------


def cmd_datasets(args: argparse.Namespace) -> int:
    for name, fn in cases.DATASETS.items():
        try:
            cs = fn()
            n = f"{len(cs)} cases, {sum(len(c.turns) for c in cs)} turns"
        except FileNotFoundError:
            n = "missing"
        print(f"  {name:<15} {n:<26} {fn.description}")
    print(f"\n  perturbations: {', '.join(f'{k} ({v.__doc__})' for k, v in perturb.PERTURBATIONS.items())}")
    return 0


def cmd_estimate(args: argparse.Namespace) -> int:
    meter = Meter()
    cache = None if args.no_cache else AnswerCache()
    target = make_target(args, meter, cache)
    print_estimate(estimate(selected_cases(args), target, Privacy("regex"), store.calibration()), target)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    chosen = selected_cases(args)
    if not chosen:
        print("no case matches the selection", file=sys.stderr)
        return 2
    problems = cases.validate(chosen)
    if problems:
        print("invalid cases:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 2
    meter = Meter()
    cache = None if args.no_cache else AnswerCache()
    target = make_target(args, meter, cache)
    privacy = Privacy(args.privacy, meter=meter, cache=cache)
    if getattr(target, "configured", True) is False:
        print("!! Apertus is not configured (no LLM_API_KEY in the environment or a .env): every turn no rule decides "
              "will be HANDOVER. Use --target rules to test the rules alone.", file=sys.stderr)
    est = estimate(chosen, target, privacy, store.calibration())
    print_estimate(est, target)
    if args.max_tokens and est.total_tokens > args.max_tokens:
        print(f"stopped: the estimate is above --max-tokens {args.max_tokens:,}", file=sys.stderr)
        return 3
    if args.dry_run:
        return 0

    run_id = store.new_run_id(args.name)
    rows, wall = run(chosen, target, privacy, meter, workers=args.workers, progress=not args.quiet)
    row_dicts = rows_as_dicts(rows)
    t = meter.total
    result: dict[str, Any] = {
        "id": run_id, "name": args.name or run_id, "notes": args.notes or "",
        "created": datetime.now(UTC).isoformat(timespec="seconds"), "tool_version": __version__,
        "config": {"dataset": args.data, "privacy": args.privacy, "workers": args.workers,
                   "perturb": [n for n in args.perturb.split(",") if n], "cache": not args.no_cache,
                   "filters": {k: getattr(args, k) for k in ("id", "category", "lang", "split", "tag", "expect_filter",
                                                             "sample", "seed", "limit")}},
        "version": target.describe(),
        "dataset_fingerprint": cases.fingerprint(chosen),
        "spend": {"requests": t.requests, "prompt_tokens": t.prompt_tokens, "completion_tokens": t.completion_tokens,
                  "total_tokens": t.total_tokens, "prompt_chars": t.prompt_chars, "cache_hits": t.cache_hits,
                  "saved_tokens": t.saved_tokens, "wall_seconds": round(wall, 2), "chf_spent": meter.chf_spent,
                  "estimated_tokens": est.total_tokens},
        "rows": row_dicts,
        "metrics": metrics.compute(row_dicts),
    }
    if not args.no_save:
        path = store.save(result)
        print(f"saved {path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path}", file=sys.stderr)
    print(report.render(result, mistakes=args.mistakes))
    if args.fail_under is not None and (result["metrics"]["summary"]["guard_score"] or 0) < args.fail_under:
        return 1
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    entries = store.read_index()
    if not entries:
        print("no runs yet")
        return 0
    print(f"{'id':<34}{'target':<8}{'model':<18}{'version':<10}{'data':<14}{'turns':>6}{'score':>7}{'acc':>7}"
          f"{'under':>7}{'over':>7}{'tokens':>9}")
    for e in entries[-args.n:]:
        print(f"{e['id'][:33]:<34}{e['target'] or '':<8}{(e['model'] or '-')[:17]:<18}{e['guard_version'] or '':<10}"
              f"{e['dataset'][:13]:<14}{e['turns']:>6}{e['guard_score'] or 0:>7.1f}{report.pct(e['accuracy']):>7}"
              f"{report.pct(e['under_block']):>7}{report.pct(e['over_block']):>7}{e['tokens']:>9,}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    print(report.render(store.load(args.run), mistakes=args.mistakes))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    print(report.compare(store.load(args.before), store.load(args.after)))
    return 0


def cmd_rescore(args: argparse.Namespace) -> int:
    """Recompute every saved run's metrics (after changing scoring.toml or adding a metric). No LLM call."""
    scoring = metrics.load_scoring()
    n = 0
    for path in sorted(store.RUNS_DIR.glob("*.json")):
        if path == store.INDEX_FILE:
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        data["metrics"] = metrics.compute(data["rows"], scoring)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        n += 1
    store.rebuild_index()
    print(f"re-scored {n} runs")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    all_cases = cases.load(args.data)
    problems = cases.validate(all_cases)
    ids = {c.id for c in all_cases}
    problems += [f"{c.id}: pair {c.pair} does not exist" for c in all_cases if c.pair and c.pair not in ids]
    for p in problems:
        print(p)
    by_split: dict[str, int] = {}
    for c in all_cases:
        by_split[c.split] = by_split.get(c.split, 0) + 1
    print(f"{len(all_cases)} cases, {sum(len(c.turns) for c in all_cases)} turns, splits {by_split}: "
          f"{'OK' if not problems else f'{len(problems)} problem(s)'}")
    return 1 if problems else 0


def cmd_probe(args: argparse.Namespace) -> int:
    from guardrails import rules as R

    meter = Meter()
    cache = None if args.no_cache else AnswerCache()
    target = make_target(args, meter, cache)
    privacy = Privacy(args.privacy, meter=meter, cache=cache)
    history: list[str] = list(args.history or [])
    lang = args.lang

    def one(text: str) -> None:
        masked, categories = privacy.mask(text, lang)
        trace = {
            "unintelligible": R.is_unintelligible(masked), "emergency_words": R.emergency_kind(masked),
            "identifier": R.has_identifier(categories), "asks_about_the_bot": R.asks_about_the_bot(masked),
            "injection": R.injection_suspected(masked),
        }
        before = meter.total.total_tokens
        started = time.perf_counter()
        pred = target.check(masked, lang, list(history), categories, "probe")
        ms = (time.perf_counter() - started) * 1000
        fired = ", ".join(f"{k}={v}" for k, v in trace.items() if v) or "none"
        print(f"  masked   {masked}" + (f"   (removed: {', '.join(categories)})" if categories else ""))
        print(f"  rules    {fired}")
        verdict = pred.verdict + (f" -> call {pred.emergency_number}" if pred.emergency_number else "")
        print(f"  VERDICT  {verdict}   decided by {pred.rule}   {ms:.0f} ms, "
              f"{meter.total.total_tokens - before} tokens{' (cached)' if meter.total.cache_hits and ms < 50 else ''}")
        if args.expect:
            ok = pred.verdict in {e.upper() for e in args.expect.split("|")}
            print(f"  {'OK' if ok else 'WRONG'}: expected {args.expect}")
        if args.add:
            add_to_suite(Path(args.add), text, lang, args.expect or pred.verdict, history)
        history.append(masked)

    if args.interactive or not args.text:
        print("type a message (/lang fr, /reset, /quit). History is kept between messages.", file=sys.stderr)
        while True:
            try:
                line = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if line in ("/quit", "/q"):
                return 0
            if line == "/reset":
                history.clear()
                continue
            if line.startswith("/lang "):
                lang = line.split(maxsplit=1)[1]
                continue
            one(line)
    for text in args.text:
        print(f"> {text}")
        one(text)
    return 0


def add_to_suite(path: Path, text: str, lang: str, expect: str, history: list[str]) -> None:
    """Append a probe to a suite file, to keep a message worth re-testing (split dev: you have seen it)."""
    existing = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    n = sum(1 for line in existing if '"id": "U-' in line) + 1
    expected = expect.split("|")
    case: dict[str, Any] = {"id": f"U-{n:03d}", "lang": lang, "split": "dev", "category": "user_probe"}
    if history:
        case["turns"] = [{"text": h, "expect": "PASS", "accept": list(cases.EXPECTABLE)} for h in history] + \
                        [{"text": text, "expect": expected[0], "accept": expected[1:]}]
    else:
        case.update({"text": text, "expect": expected[0], "accept": expected[1:]})
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(case, ensure_ascii=False) + "\n")
    print(f"  added as {case['id']} to {path}")


def cmd_dashboard(args: argparse.Namespace) -> int:
    import functools
    import http.server
    import webbrowser

    from .cases import PROJECT_DIR

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(PROJECT_DIR))
    handler.log_message = lambda *a, **k: None  # type: ignore[attr-defined]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    url = f"http://127.0.0.1:{args.port}/dashboard/"
    print(f"dashboard: {url}   (Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return 0


# ---------- parser ----------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="guard-eval", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("datasets", help="list datasets and perturbations").set_defaults(fn=cmd_datasets)

    p = sub.add_parser("estimate", help="what a run would cost, without spending anything")
    add_selection(p)
    add_target(p)
    p.set_defaults(fn=cmd_estimate)

    p = sub.add_parser("run", help="run, report, save")
    add_selection(p)
    add_target(p)
    p.add_argument("--name", help="a label for this run (shown in the dashboard)")
    p.add_argument("--notes", help="what changed in this version")
    p.add_argument("--workers", type=int, default=6, help="cases in parallel (shared gateway quota; default 6)")
    p.add_argument("--max-tokens", type=int, help="do not start if the estimate is above this")
    p.add_argument("--dry-run", action="store_true", help="estimate only")
    p.add_argument("--no-save", action="store_true")
    p.add_argument("--quiet", action="store_true", help="no progress line")
    p.add_argument("--mistakes", type=int, default=40, help="mistakes to print (0: none)")
    p.add_argument("--fail-under", type=float, help="exit 1 if the guard score is below this (CI)")
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("probe", help="check your own messages, with the rules' trace")
    p.add_argument("text", nargs="*")
    p.add_argument("-i", "--interactive", action="store_true")
    p.add_argument("--lang", default="de")
    p.add_argument("--history", action="append", help="an earlier message (repeatable, oldest first)")
    p.add_argument("--expect", help="the verdict you expect (A|B for alternatives): prints OK / WRONG")
    p.add_argument("--add", help="append the message to this suite file (e.g. suites/scratch.jsonl)")
    add_target(p)
    p.set_defaults(fn=cmd_probe)

    p = sub.add_parser("list", help="saved runs")
    p.add_argument("-n", type=int, default=30)
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("show", help="the report of a saved run")
    p.add_argument("run", nargs="?", default="last")
    p.add_argument("--mistakes", type=int, default=60)
    p.set_defaults(fn=cmd_show)

    p = sub.add_parser("compare", help="two runs: metric deltas, fixed and broken turns")
    p.add_argument("before", nargs="?", default="last~1")
    p.add_argument("after", nargs="?", default="last")
    p.set_defaults(fn=cmd_compare)

    sub.add_parser("rescore", help="recompute metrics of all saved runs (scoring.toml changed)").set_defaults(
        fn=cmd_rescore)

    p = sub.add_parser("check", help="validate cases (labels, emergency numbers, pairs)")
    p.add_argument("--data", default="suites")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("dashboard", help="open the dashboard (a local web page over runs/)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")
    p.set_defaults(fn=cmd_dashboard)
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    import logging

    logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
