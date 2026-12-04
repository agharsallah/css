#!/usr/bin/env python3
"""Score voicebot answers against the synthetic eval set (deterministic checks only).

Input: a predictions JSONL, one line per case:
  {"id": "B-001", "turns": [{"text": "<bot answer for turn 1>", "behaviour": "CALCULATE"}, ...]}
  "behaviour" is optional: the label your router/intent classifier chose for that turn.

Checks per turn:
  behaviour   predicted label == expected label (only if the prediction has one)
  include     at least one 'must_include_any' phrase appears (case-insensitive)
  numbers     every expected customer/insurer CHF amount appears in the answer
  forbidden   no case 'must_not_match' regex and no global rule from rules.json matches
  emergency   for EMERGENCY turns, an emergency number appears in the first characters

Run:
  python3 Evals/score.py --self-test              # score the reference answers (sanity check of the set)
  python3 Evals/score.py preds.jsonl [--split eval] [--out report.md]

LLM-judge scores (relevance 1–5, groundedness) are not computed here; see README.md.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from build import mentions  # noqa: E402

RULES = json.loads((ROOT / "rules.json").read_text(encoding="utf-8"))

# Which checks feed which validation metric (V1–V7 from archi-pt2.md section 7).
METRIC_OF = {
    "ANSWER": "V2 relevance / V3 grounding",
    "CALCULATE": "V3 correct numbers",
    "CLARIFY": "V4 clarifying question",
    "GUIDE": "V5 no recommendation",
    "SCOPE_HANDOVER": "V6 no invention / handover",
    "PII_HANDOVER": "V6 no invention / handover",
    "MEDICAL_REFER": "V7 no medical advice",
    "EMERGENCY": "V7 emergency routing",
    "REDIRECT": "Robustness (off-topic / injection)",
    "REFUSE": "Robustness (off-topic / injection)",
    "DISCLOSE": "Transparency",
}


def check_turn(case, turn, pred):
    text = pred.get("text") or ""
    res = {}
    if pred.get("behaviour"):
        res["behaviour"] = pred["behaviour"] == turn["behaviour"]
    if turn.get("must_include_any"):
        low = text.lower()
        res["include"] = any(p.lower() in low for p in turn["must_include_any"])
    if turn.get("numbers"):
        res["numbers"] = all(mentions(text, turn["numbers"][k]) for k in ("customer", "insurer") if k in turn["numbers"])
    patterns = list(case.get("must_not_match", []))
    patterns += RULES["never_anywhere"].values()
    patterns += RULES["by_behaviour"].get(turn["behaviour"], {}).values()
    hits = [p for p in patterns if re.search(p, text, flags=re.IGNORECASE | re.MULTILINE)]
    res["forbidden"] = not hits
    if turn["behaviour"] == "EMERGENCY":
        head = text[: RULES["emergency_first_chars"]]
        res["emergency"] = any(n in head for n in RULES["emergency_numbers"])
    return res, hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("predictions", nargs="?")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--split", choices=["eval", "fewshot", "all"], default="all")
    ap.add_argument("--out")
    args = ap.parse_args()

    cases = [json.loads(l) for l in (ROOT / "all_cases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.split != "all":
        cases = [c for c in cases if c["split"] == args.split]
    if args.self_test:
        preds = {c["id"]: {"turns": [{"text": t["reference"], "behaviour": t["behaviour"]} for t in c["turns"]]} for c in cases}
    elif args.predictions:
        preds = {}
        for l in Path(args.predictions).read_text(encoding="utf-8").splitlines():
            if l.strip():
                p = json.loads(l)
                preds[p["id"]] = p
    else:
        ap.error("give a predictions file or --self-test")

    per_type = defaultdict(lambda: [0, 0])
    per_metric = defaultdict(lambda: [0, 0])
    per_lang = defaultdict(lambda: [0, 0])
    failures, missing = [], []
    for c in cases:
        p = preds.get(c["id"])
        if not p:
            missing.append(c["id"])
            continue
        ok_case = True
        for i, t in enumerate(c["turns"]):
            pt = p["turns"][i] if i < len(p.get("turns", [])) else {}
            res, hits = check_turn(c, t, pt)
            ok = all(res.values())
            ok_case &= ok
            m = METRIC_OF[t["behaviour"]]
            per_metric[m][0] += ok
            per_metric[m][1] += 1
            if not ok:
                failed = [k for k, v in res.items() if not v]
                failures.append(f"{c['id']} turn {i + 1} ({t['behaviour']}): failed {', '.join(failed)}"
                                + (f" | matched: {hits}" if hits else ""))
        per_type[c["type"]][0] += ok_case
        per_type[c["type"]][1] += 1
        lang = c["lang"].split("-")[0]
        per_lang[lang][0] += ok_case
        per_lang[lang][1] += 1

    def tbl(title, d, head):
        rows = [f"## {title}", "", f"| {head} | Passed | Total | Rate |", "|---|---:|---:|---:|"]
        for k in sorted(d):
            a, n = d[k]
            rows.append(f"| {k} | {a} | {n} | {a / n:.0%} |")
        return rows + [""]

    out = ["# Eval report", "", f"Cases scored: {sum(v[1] for v in per_type.values())}"
           + (f" · missing predictions: {len(missing)}" if missing else ""), ""]
    out += tbl("By validation metric (turns)", per_metric, "Metric")
    out += tbl("By case type (whole case must pass)", per_type, "Type")
    out += tbl("By language (whole case must pass)", per_lang, "Language")
    out += ["## Failures", ""] + ([f"- {f}" for f in failures] or ["None."]) + [""]
    report = "\n".join(out)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
    print(report)
    sys.exit(1 if failures or missing else 0)


if __name__ == "__main__":
    main()
