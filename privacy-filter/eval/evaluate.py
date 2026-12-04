"""Score the filter on eval/cases.jsonl.

    uv run python eval/evaluate.py            # with Apertus if LLM_* is configured
    uv run python eval/evaluate.py --no-llm   # regex layer only

Recall: share of the `remove` values that are gone from clean_text (what matters most).
Kept: share of the `keep` values still in clean_text (over-masking breaks the calculator and retrieval).
"""

import argparse
import json
import sys
from pathlib import Path

from privacy_filter import filter_text

CASES = Path(__file__).with_name("cases.jsonl")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-llm", action="store_true")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    removed = remove_total = kept = keep_total = 0
    llm_checked = 0
    print(f"{'case':<18} {'removed':>8} {'kept':>6}  problems")
    for case in cases:
        result = filter_text(case["text"], case["lang"], use_llm=not args.no_llm)
        llm_checked += result.llm_checked
        leaks = [v for v in case["remove"] if v in result.clean_text]
        lost = [v for v in case["keep"] if v not in result.clean_text]
        removed += len(case["remove"]) - len(leaks)
        remove_total += len(case["remove"])
        kept += len(case["keep"]) - len(lost)
        keep_total += len(case["keep"])
        problems = [f"LEAK {v!r}" for v in leaks] + [f"LOST {v!r}" for v in lost]
        r = f"{len(case['remove']) - len(leaks)}/{len(case['remove'])}"
        k = f"{len(case['keep']) - len(lost)}/{len(case['keep'])}"
        print(f"{case['id']:<18} {r:>8} {k:>6}  {'; '.join(problems)}")

    print()
    print(f"recall (personal data removed): {removed}/{remove_total} = {removed / max(remove_total, 1):.0%}")
    print(f"kept (needed data survived):    {kept}/{keep_total} = {kept / max(keep_total, 1):.0%}")
    print(f"Apertus used on {llm_checked}/{len(cases)} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
