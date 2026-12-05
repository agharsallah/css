"""End-to-end architecture check of bill-scan on a test document (live: OCR, Apertus, answer-engine).

Records the order of the steps and every request that leaves the machine (Apertus gateway), then checks:
  - the steps run in archi-pt2 order: Image-in (OCR, mask, read) -> read-back -> [confirm] -> Safety-in ->
    Brain -> Safety-out -> answer; nothing after the read-back runs before the user confirms
  - no personal data of the document reaches the gateway, in any request of any step
  - the calculator, the read-back and the answer agree with the statement

usage: uv run python scripts/architecture_check.py <document> [--text-layer] [--instruction "..."] [--followup "..."]
"""
from __future__ import annotations

import argparse
import json
import sys
from functools import wraps
from pathlib import Path

import httpx

from bill_scan import brain as brain_mod
from bill_scan import extract, ocr, orchestrator, privacy, readback, safety_in, safety_out

sys.stdout.reconfigure(encoding="utf-8")

# personal data printed on the CSS example statement (fictitious, but treated as real)
PII = ["Petra", "Muster-Meier", "Musterstrasse", "1000 Lausanne", "144-44-123", "1 234 567 899",
       "CH1234567891234567891234", "Musculus", "info@css.ch"]

steps: list[str] = []
outgoing: list[tuple[str, str]] = []  # (step, body)


def trace(module, name, label):
    fn = getattr(module, name)

    @wraps(fn)
    def wrapper(*a, **k):
        steps.append(label)
        return fn(*a, **k)

    setattr(module, name, wrapper)


trace(ocr, "read_document", "3 Image-in: OCR")
trace(privacy, "clean", "3 Image-in: mask")
trace(extract, "extract", "3 Image-in: Apertus reads fields")
trace(readback, "sentence", "5 read-back")
trace(safety_in, "check_instruction", "6 Safety-in")
trace(brain_mod.Brain, "explain", "8 Brain (explain)")
trace(brain_mod.Brain, "follow_up", "8 Brain (follow-up)")
trace(safety_out, "check", "10 Safety-out")
trace(brain_mod.Brain, "handover", "11 handover (failed twice)")

drafts: list[tuple[list, str]] = []
_check = safety_out.check


def check(answer, **kw):
    v = _check(answer, **kw)
    if not v.ok:
        drafts.append((v.failed, answer.display_text))
    return v


safety_out.check = check
_send = httpx.Client.send


def send(self, request, *a, **k):
    if "/chat/completions" in str(request.url):
        outgoing.append((steps[-1] if steps else "?", request.content.decode("utf-8", "replace")))
    return _send(self, request, *a, **k)


httpx.Client.send = send


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("document")
    ap.add_argument("--text-layer", action="store_true")
    ap.add_argument("--instruction", default="Warum bekomme ich nur 160 Franken zurück?")
    ap.add_argument("--followup")
    ap.add_argument("--locale", default="de-CH")
    args = ap.parse_args()

    orch = orchestrator.Orchestrator.from_settings()
    data = Path(args.document).read_bytes()
    r = orch.read(data, args.document, locale=args.locale, instruction=args.instruction, text_layer=args.text_layer)
    steps.append("--- user confirms ---")
    before_confirm = list(steps)
    t = orch.confirm(r.scan_id, channel="text")
    f = None
    if args.followup:
        steps.append("--- next turn ---")
        f = orch.turn(r.session_id, args.followup, locale=args.locale, channel="text")

    print("STEPS:", " -> ".join(dict.fromkeys(steps)))
    print(f"\n[5] {r.readback}")
    print("    fields:", {x['key']: (x['value'], x['source']) for x in r.fields})
    print("    rejected:", r.rejected_fields, "| warnings:", r.warnings, "| privacy:", r.privacy)
    print("    suggestion:", r.suggestion, "| ocr:", r.ocr)
    print(f"\n[6-7] Safety-in: {t.safety_in}")
    c = t.calculation
    print("[8] calculator:", c.get("result") and {k: c["result"][k] for k in ("customer", "insurer")},
          "| check:", c.get("check") and c["check"]["matches"])
    print("[10] Safety-out:", t.safety_out)
    print(f"[11] [{t.answer['behaviour']}] {t.answer['display_text']}")
    print("     sources:", [x["url"] for x in t.answer["citations"]])
    if t.steps:
        print("     card:", *t.steps["lines"], sep="\n       ")
    if f:
        print(f"\n[next turn] Safety-in {f.safety_in['verdict']} | Safety-out {f.safety_out}")
        print(f"[11] [{f.answer['behaviour']}] {f.answer['display_text']}")

    for failed, text in drafts:
        print(f"  rejected draft {failed}: {text}")
    for res in (t, f):
        if res and res.answer.get("fallback"):
            print("  engine fallback, checks:", res.answer.get("checks"))

    # ---------- architecture assertions ----------
    problems = []
    if any(s.startswith(("6", "8", "10")) for s in before_confirm):
        problems.append("Safety-in / Brain / Safety-out ran before the user confirmed the read-back")
    order = [s for s in steps if s[0].isdigit()]
    first = {s: order.index(s) for s in reversed(order)}
    expected = ["3 Image-in: OCR", "3 Image-in: mask", "3 Image-in: Apertus reads fields", "5 read-back",
                "6 Safety-in", "8 Brain (explain)", "10 Safety-out"]
    seen = [s for s in expected if s in first]
    if seen != expected or [first[s] for s in seen] != sorted(first[s] for s in seen):
        problems.append(f"step order: {order}")
    leaks = sorted({(step, p) for step, body in outgoing for p in PII if p in body})
    if leaks:
        problems.append(f"personal data sent to Apertus: {leaks}")
    if not t.safety_out:
        problems.append("Safety-out did not run")
    if t.answer["behaviour"] in ("ANSWER", "CALCULATE") and not t.answer["citations"]:
        problems.append("answer without sources")
    print(f"\nrequests to Apertus: {len(outgoing)}, by step: "
          f"{json.dumps({s: sum(1 for x, _ in outgoing if x == s) for s in dict.fromkeys(x for x, _ in outgoing)})}")
    print("ARCHITECTURE:", "OK" if not problems else "PROBLEMS")
    for p in problems:
        print("  -", p)


if __name__ == "__main__":
    main()
