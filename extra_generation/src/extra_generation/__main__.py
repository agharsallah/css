"""Command line: extra-generation serve | generate | prompt | validate | review | guard-eval (see --help)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .models import VisualRequest


def _request(args: argparse.Namespace) -> VisualRequest:
    data = None
    if args.data:
        raw = Path(args.data[1:]).read_text(encoding="utf-8") if args.data.startswith("@") else args.data
        data = json.loads(raw)
    return VisualRequest(text=args.text, locale=args.locale, form=args.form, question=args.question, data=data,
                         hint=args.hint, max_slides=args.max_slides)


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    from .settings import Settings

    s = Settings.from_env()
    uvicorn.run("extra_generation.api:app_factory", factory=True, host=args.host or s.host, port=args.port or s.port,
                reload=args.reload)


def cmd_generate(args: argparse.Namespace) -> None:
    from .generator import VisualGenerator

    result = VisualGenerator.from_env().generate(_request(args))
    if args.out and result.visual:
        Path(args.out).write_text(json.dumps(result.visual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json or not result.ok:
        print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(result.visual, ensure_ascii=False, indent=2))
        t = result.trace
        print(f"# {result.form} | {result.locale} | {t.model} | prompt {t.prompt_version} | "
              f"{len(t.attempts)} attempt(s) | {t.ms} ms | {t.prompt_tokens}+{t.completion_tokens} tokens | "
              f"review {result.review.verdict + ' by ' + str(result.review.model) if result.review else 'off'}",
              file=sys.stderr)
    sys.exit(0 if result.ok else 1)


def cmd_prompt(args: argparse.Namespace) -> None:
    """Print exactly what Apertus would get (no call): to read or review the prompt for a form."""
    from .generator import VisualGenerator
    from .settings import Settings

    gen = VisualGenerator(client=None, settings=Settings.from_env())  # type: ignore[arg-type]
    messages, version = gen.messages(_request(args))
    print(f"# prompt {version}\n")
    for m in messages:
        print(f"===== {m['role']} =====\n{m['content']}\n")


def cmd_validate(args: argparse.Namespace) -> None:
    from .validate import form_errors, form_of, validate_visual

    bad = 0
    for f in args.files:
        visual = json.loads(Path(f).read_text(encoding="utf-8"))
        errors = validate_visual(visual) + form_errors(visual, args.form)
        print(f"{'ok  ' if not errors else 'FAIL'} {f} ({form_of(visual)})")
        for e in errors:
            print(f"     {e}")
        bad += bool(errors)
    sys.exit(1 if bad else 0)


def _guard(model: str | None, prompt: str | None):
    import dataclasses

    from apertus_client import ApertusClient, ApertusSettings

    from .guard import GuardPrompt, VisualGuard
    from .settings import Settings

    s = Settings.from_env()
    model = model or s.review_model
    base = ApertusSettings.from_env()
    client = ApertusClient(dataclasses.replace(base, model=model, timeout=s.review_timeout, max_retries=s.retries))
    prompt_file = prompt or s.review_prompt
    return VisualGuard(client, model=model, prompt=GuardPrompt.load(prompt_file) if prompt_file else None)


def cmd_review(args: argparse.Namespace) -> None:
    """The guard alone on one visual."""
    from .generator import written_locale

    visual = json.loads(Path(args.visual).read_text(encoding="utf-8"))
    review = _guard(args.model, args.prompt).review(answer=args.answer, visual=visual, question=args.question,
                                                    lang=written_locale(args.locale).language)
    print(json.dumps(review.model_dump(), ensure_ascii=False, indent=2))
    sys.exit(0 if review.verdict == "PASS" else 1)


def cmd_guard_eval(args: argparse.Namespace) -> None:
    import time
    from collections import Counter

    from . import guard_eval as ge
    from .guard import PROMPT_FILE

    cases = ge.load_cases()
    problems = ge.check_cases(cases)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        sys.exit(2)
    if args.check:
        print(f"{len(cases)} cases, all valid: {dict(Counter(c.split for c in cases))}, "
              f"{dict(Counter(c.expect for c in cases))}")
        return
    cases = [c for c in cases if args.split == "all" or c.split == args.split]
    cases = [c for c in cases if not args.category or any(c.category.startswith(x) for x in args.category)]
    guard = None if args.rules_only else _guard(args.model, args.prompt)
    if guard is not None and not guard.configured:
        print("LLM_API_KEY is not set (apertus-client/.env): use --rules-only", file=sys.stderr)
        sys.exit(2)
    t0 = time.perf_counter()
    rows = ge.run(cases, guard, workers=args.workers)
    config = {"judge": "rules only" if guard is None else guard.model, "split": args.split,
              "prompt": str(args.prompt or PROMPT_FILE.relative_to(ge.GUARD_DIR.parent)).replace("\\", "/"),
              "prompt_sha": None if guard is None else guard.prompt.sha, "wall_s": time.perf_counter() - t0,
              "categories": args.category or []}
    scores = ge.score(rows)
    print(ge.report(rows, scores, config, mistakes=args.mistakes))
    if not args.no_save:
        name = args.name or f"{config['judge']} {args.split}"
        print(f"saved {ge.save(rows, scores, config, name).relative_to(ge.GUARD_DIR.parent)}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="extra-generation", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("serve", help="run the HTTP API (default 127.0.0.1:8045)")
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p.add_argument("--reload", action="store_true")
    p.set_defaults(func=cmd_serve)

    def request_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("text", help="the answer the visual goes with")
        p.add_argument("--form", default="auto", choices=["auto", "chart", "slides", "bar", "line", "donut"])
        p.add_argument("--locale", default="de-CH", help="any spelling: gsw-BE, Bern, fr-CH ...")
        p.add_argument("--question")
        p.add_argument("--data", help="computed numbers as JSON, or @file.json")
        p.add_argument("--hint", help="what to show, in a few words")
        p.add_argument("--max-slides", type=int, default=5)

    p = sub.add_parser("generate", help="make one visual with Apertus (one or two calls)")
    request_args(p)
    p.add_argument("--json", action="store_true", help="print the whole result (trace included)")
    p.add_argument("--out", help="also write the visual to this file (open it in the playground)")
    p.set_defaults(func=cmd_generate)

    p = sub.add_parser("prompt", help="print the prompt a request would send (no Apertus call)")
    request_args(p)
    p.set_defaults(func=cmd_prompt)

    p = sub.add_parser("validate", help="check Visual JSON files exactly as the UI does")
    p.add_argument("files", nargs="+")
    p.add_argument("--form", default="auto", choices=["auto", "chart", "slides", "bar", "line", "donut"])
    p.set_defaults(func=cmd_validate)

    def judge_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--model", help="the judge (default EXTRA_GEN_REVIEW_MODEL, apertus-v1-5-70b)")
        p.add_argument("--prompt", help="a prompt variant instead of guard/prompt.toml")

    p = sub.add_parser("review", help="the guard alone on one visual (rules, then the Apertus judge)")
    p.add_argument("visual", help="a Visual JSON file")
    p.add_argument("--answer", required=True, help="the answer the visual goes with")
    p.add_argument("--question")
    p.add_argument("--locale", default="de-CH")
    judge_args(p)
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("guard-eval", help="score the guard on guard/cases.jsonl, save the run in guard/runs/")
    p.add_argument("--split", default="dev", choices=["dev", "holdout", "all"])
    p.add_argument("--category", action="append", help="only these categories (prefix match; repeatable)")
    p.add_argument("--rules-only", action="store_true", help="the rules in code alone (no Apertus call)")
    p.add_argument("--workers", type=int, default=6, help="cases judged in parallel")
    p.add_argument("--mistakes", type=int, default=20, help="how many mistakes to print")
    p.add_argument("--name", help="a name for the saved run")
    p.add_argument("--no-save", action="store_true")
    p.add_argument("--check", action="store_true", help="only validate the cases (labels, splits, the visuals)")
    judge_args(p)
    p.set_defaults(func=cmd_guard_eval)

    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # JSON with umlauts, also when redirected on Windows
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        args.func(args)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
