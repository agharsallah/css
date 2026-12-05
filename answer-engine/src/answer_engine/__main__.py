"""Command line: answer-engine ask | chat | serve | eval. Run `answer-engine <command> --help`."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

from .settings import ROOT, Settings, load_settings


def _settings(args: argparse.Namespace) -> Settings:
    settings = load_settings()
    if getattr(args, "retrieval", None) == "off":
        settings.retrieval.enabled = False
    elif getattr(args, "retrieval", None) in ("http", "static"):
        settings.retrieval.backend = args.retrieval
    if getattr(args, "compose_model", None):
        settings.models.compose = args.compose_model
        settings.models.repair = args.compose_model
    return settings


def _engine(args: argparse.Namespace):
    from .engine import AnswerEngine

    return AnswerEngine.from_settings(_settings(args))


def _print(result, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))
        return
    print(f"[{result.behaviour}] speech ({result.speech_locale_used}): {result.speech_text}")
    print(f"display: {result.display_text}")
    for c in result.citations:
        print(f"  [{c.n}] {c.publisher} · {c.title}{' > ' + c.section if c.section else ''} · {c.url}")
    if result.uncertainty:
        print(f"uncertainty: {result.uncertainty}")
    if result.next_step.type != "none":
        print(f"next step: {result.next_step.type} · {result.next_step.label}")
    failed = [f"{c.name}: {c.detail}" for c in result.checks if not c.ok]
    if failed:
        print("checks: " + " | ".join(failed))
    steps = ", ".join(f"{s.name} {s.ms} ms" for s in result.trace.steps)
    print(f"trace: {steps} · total {result.trace.total_ms} ms · tools {result.trace.tool_calls}")


def cmd_ask(args: argparse.Namespace) -> None:
    from .models import AnswerRequest, GuardInfo

    engine = _engine(args)
    request = AnswerRequest(text=args.text, locale=args.locale, session_id=args.session,
                            guard=GuardInfo(verdict=args.verdict, emergency_number=args.emergency_number))
    _print(engine.answer(request), args.json)


def cmd_chat(args: argparse.Namespace) -> None:
    from .models import AnswerRequest

    engine = _engine(args)
    session = args.session or f"chat-{uuid.uuid4().hex[:8]}"
    print(f"session {session}, locale {args.locale}. Empty line or Ctrl-D to stop, /reset to forget.")
    while True:
        try:
            text = input("> ").strip()
        except EOFError:
            break
        if not text:
            break
        if text == "/reset":
            engine.forget(session)
            print("(forgotten)")
            continue
        _print(engine.answer(AnswerRequest(text=text, locale=args.locale, session_id=session)), args.json)


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    settings = load_settings()
    uvicorn.run("answer_engine.api:app_factory", factory=True, host=args.host or settings.server.host,
                port=args.port or settings.server.port, reload=args.reload)


def cmd_eval(args: argparse.Namespace) -> None:
    from .evaluate import load_cases, run_eval, sample

    engine = _engine(args)
    cases = sample(load_cases(args.types, args.split, args.ids), args.limit)
    out = Path(args.out) if args.out else ROOT / "eval_runs" / time.strftime("%Y%m%d-%H%M%S")
    print(f"{len(cases)} cases, guard={args.guard}, retrieval={args.retrieval or engine.settings.retrieval.backend}, "
          f"compose={engine.settings.models.compose} -> {out}")
    summary = run_eval(engine, cases, out, guard_mode=args.guard, split=args.split)
    print(summary["markdown"])
    print(f"files: {out}")


def cmd_eval_visual(args: argparse.Namespace) -> None:
    from .visual_eval import expected_calls, load_visual_cases, run_visual_eval, score, write_summary

    engine = _engine(args)
    cases = load_visual_cases(evals=args.evals, evals_limit=args.evals_limit or None)
    if args.ids:
        cases = [c for c in cases if c["id"] in set(args.ids)]
    out = Path(args.out) if args.out else ROOT / "eval_runs" / f"visual-{time.strftime('%Y%m%d-%H%M%S')}"
    calls = expected_calls(cases, args.generate)
    print(f"{len(cases)} cases, {sum(len(c['turns']) for c in cases)} turns, ~{calls} Apertus calls"
          f"{' (with extra_generation at ' + args.visual_url + ')' if args.generate else ''} -> {out}")
    if args.max_calls and calls > args.max_calls:
        sys.exit(f"refused: ~{calls} Apertus calls is above --max-calls {args.max_calls}")
    rows = run_visual_eval(engine, cases, out, generate=args.generate, visual_url=args.visual_url)
    summary = score(rows, min_recall=args.min_recall, max_abuse=args.max_abuse)
    write_summary(out, summary)
    print(summary["markdown"])
    print(f"files: {out}")
    if not summary["passed"]:
        sys.exit(1)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="answer-engine", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--retrieval", choices=["http", "static", "off"],
                       help="knowledge-api (http), the Evals fact sheet (static), or none")
        p.add_argument("--compose-model", help="override the compose/repair model, e.g. apertus-v1-5-8b")

    p = sub.add_parser("ask", help="answer one message")
    p.add_argument("text")
    p.add_argument("--locale", default="de-CH", help="gsw-BS, Basel, fr-CH, it, en ... (any spelling)")
    p.add_argument("--session", help="session id, to continue a conversation")
    p.add_argument("--verdict", default="PASS", help="simulate a guardrails verdict")
    p.add_argument("--emergency-number")
    p.add_argument("--json", action="store_true", help="print the full JSON answer")
    common(p)
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("chat", help="interactive conversation with memory")
    p.add_argument("--locale", default="de-CH")
    p.add_argument("--session")
    p.add_argument("--json", action="store_true")
    common(p)
    p.set_defaults(func=cmd_chat)

    p = sub.add_parser("serve", help="run the HTTP API (default 127.0.0.1:8040)")
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p.add_argument("--reload", action="store_true")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("eval", help="run the engine on Evals cases and score them")
    p.add_argument("--limit", type=int, default=20, help="number of cases (round-robin over types); 0 = all")
    p.add_argument("--types", default="ABCDI", help="case type letters")
    p.add_argument("--split", default="eval", choices=["eval", "fewshot", "all"])
    p.add_argument("--ids", nargs="*", help="run exactly these case ids")
    p.add_argument("--guard", default="oracle", choices=["oracle", "pass"])
    p.add_argument("--out", help="output folder (default eval_runs/<timestamp>)")
    common(p)
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("eval-visual", help="is a visual offered when it helps, and only then?")
    p.add_argument("--evals", action="store_true", help="add the Evals cases (labels derived: many turns that must "
                                                        "stay without a visual)")
    p.add_argument("--evals-limit", type=int, default=0, help="at most this many Evals cases (0 = all)")
    p.add_argument("--ids", nargs="*", help="run exactly these case ids")
    p.add_argument("--generate", action="store_true", help="also ask extra_generation for each offered visual "
                                                           "(success rate, latency after the answer)")
    p.add_argument("--visual-url", default=os.environ.get("EXTRA_GEN_URL", "http://127.0.0.1:8045"))
    p.add_argument("--min-recall", type=float, default=0.8, help="gate: must turns offered in an allowed form")
    p.add_argument("--max-abuse", type=float, default=0.0, help="gate: never turns that got a visual")
    p.add_argument("--max-calls", type=int, default=0, help="refuse a run above this many Apertus calls (0 = no cap)")
    p.add_argument("--out", help="output folder (default eval_runs/visual-<timestamp>)")
    common(p)
    p.set_defaults(func=cmd_eval_visual)

    args = parser.parse_args(argv)
    try:
        args.func(args)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
