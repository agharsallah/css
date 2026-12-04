"""bill-scan CLI: the image path, as the widget would run it.

  bill-scan scan <photo|pdf> [--say "Wie viel muss ich zahlen?" | --audio instruction.wav] [--locale gsw-BE]
                 [--yes] [--edit franchise_level=300] [--text-layer] [--speak out.mp3] [--chat] [--json]
  bill-scan ocr <photo|pdf> [--text-layer]          only the OCR (local, offline)
  bill-scan serve [--port 8040]
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path


def _value(s: str):
    try:
        return float(s.replace("'", ""))
    except ValueError:
        return s


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("scan")
    p.add_argument("file", type=Path)
    p.add_argument("--say", help="the instruction, typed")
    p.add_argument("--audio", type=Path, help="the instruction, recorded (needs Speech-in at SPEECH_IN_URL)")
    p.add_argument("--locale", default="de-CH")
    p.add_argument("--yes", action="store_true", help="confirm the read-back without asking")
    p.add_argument("--edit", action="append", default=[], metavar="KEY=VALUE", help="correct a field")
    p.add_argument("--no-suggestion", action="store_true", help="do not accept a suggested franchise")
    p.add_argument("--text-layer", action="store_true", help="PDF: use its text instead of the OCR (fast)")
    p.add_argument("--speak", type=Path, help="save the spoken answer (needs tts-api at TTS_API_URL)")
    p.add_argument("--chat", action="store_true", help="then keep talking (follow-up turns)")
    p.add_argument("--json", action="store_true")
    o = sub.add_parser("ocr")
    o.add_argument("file", type=Path)
    o.add_argument("--text-layer", action="store_true")
    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8040)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    if args.cmd == "ocr":
        from .ocr import read_file

        r = read_file(args.file, text_layer=args.text_layer)
        print(json.dumps(r.as_dict()))
        print(r.text)
        return
    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("bill_scan.api:app", host=args.host, port=args.port)
        return

    from .orchestrator import Orchestrator

    orch = Orchestrator.from_settings(speak=bool(args.speak))
    audio = args.audio.read_bytes() if args.audio else None
    r = orch.read(args.file.read_bytes(), args.file.name, locale=args.locale, instruction=args.say, audio=audio,
                  audio_name=args.audio.name if args.audio else "", text_layer=args.text_layer)
    if args.json:
        print(json.dumps(r.model_dump(), ensure_ascii=False, indent=2))
    else:
        print(f"[5] {r.readback}")
        for f in r.fields:
            print(f"    {f['label']:<32} {f['value'] if f['value'] is not None else '-':<10} ({f['source']})")
        if r.rejected_fields:
            print("    dropped, not on the bill:", ", ".join(r.rejected_fields))
        if r.check:
            print("    statement check:", "matches" if r.check["matches"] else "DIFFERS")
        if r.warnings:
            print("    warnings:", ", ".join(r.warnings))
    edits = dict(e.split("=", 1) for e in args.edit)
    edits = {k: _value(v) for k, v in edits.items()}
    if not args.yes:
        answer = input("\nConfirm? [Y / n / key=value ...] ").strip()
        if answer.lower() == "n":
            return
        if "=" in answer:
            edits.update({k: _value(v) for k, v in (x.split("=", 1) for x in answer.split())})

    t = orch.confirm(r.scan_id, edits=edits, accept_suggestion=not args.no_suggestion, channel="text")
    show(t, args)
    while args.chat and t.answer["behaviour"] != "HANDOVER":
        try:
            text = input("\n> ").strip()
        except EOFError:
            break
        if not text:
            break
        t = orch.turn(r.session_id, text, locale=r.locale, channel="text")
        show(t, args)


def show(t, args) -> None:
    if args.json:
        d = t.model_dump()
        d["speech"].pop("audio_mp3", None)
        print(json.dumps(d, ensure_ascii=False, indent=2))
    else:
        s = t.safety_in
        print(f"\n[6-7] Safety-in: {s['verdict']} ({s.get('rule')})")
        c = t.calculation
        if c.get("result"):
            res = c["result"]
            print(f"[8] calculator: franchise {res['franchise_part']} + co-payment {res['co_payment']} + hospital "
                  f"{res['hospital_contribution']} = customer {res['customer']}, insurer {res['insurer']}")
        elif c.get("missing"):
            print("[8] calculator waits for:", ", ".join(c["missing"]))
        print(f"[8] asked the Brain: {t.question}")
        print("[10] Safety-out:", " | ".join("OK" if v["ok"] else f"FAIL {','.join(v['failed'])} {v['detail']}"
                                            for v in t.safety_out))
        a = t.answer
        print(f"\n[11] [{a['behaviour']}] {a['display_text']}")
        for cit in a.get("citations") or []:
            print(f"     [{cit['n']}] {cit['title']} {cit['url']}")
        if t.steps:
            print(f"     {t.steps['title']}:")
            for line in t.steps["lines"]:
                print(f"       - {line}")
    if args.speak and t.speech.get("audio_mp3"):
        args.speak.write_bytes(t.speech["audio_mp3"])
        print(f"     spoken answer saved: {args.speak}")
    elif args.speak:
        print(f"     Speech-out: {t.speech.get('error', 'no audio')}")


if __name__ == "__main__":
    main()
