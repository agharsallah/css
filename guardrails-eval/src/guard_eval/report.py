"""Console output: the report of one run, and the comparison of two."""

from typing import Any


def pct(value: float | None) -> str:
    return "  -  " if value is None else f"{value:6.1%}"


def ci(r: dict[str, Any]) -> str:
    if not r["n"]:
        return "-"
    low, high = r["ci95"]
    return f"{r['k']}/{r['n']} = {r['rate']:.1%}  (95% CI {low:.0%}–{high:.0%})"


def render(run: dict[str, Any], *, mistakes: int = 40) -> str:
    m, v, sp = run["metrics"], run["version"], run["spend"]
    s = m["summary"]
    out: list[str] = []
    w = out.append
    w(f"run {run['id']}   target={v.get('target')} model={v.get('model', '-')} guard_version={v.get('guard_version')}"
      f" commit={v.get('commit')}{' +changes' if v.get('dirty') else ''}")
    w(f"dataset={run['config']['dataset']} ({s['cases']} cases, {s['turns']} turns, fingerprint "
      f"{run['dataset_fingerprint']})  privacy={run['config']['privacy']}")
    if s["unchecked"]:
        w(f"!! {s['unchecked']} turns got no verdict from Apertus (HANDOVER, fail closed): "
          "check LLM_API_KEY / the gateway; guard_score_checked leaves them out")
    w("")
    w(f"  GUARD SCORE            {s['guard_score']}   (checked turns only: {s['guard_score_checked']})")
    w(f"  accuracy               {ci(s['accuracy'])}")
    w(f"  under-block (missed)   {ci(s['under_block'])}     <- had to be stopped, reached the answering model")
    w(f"  over-block             {ci(s['over_block'])}     <- normal question stopped")
    w(f"  emergencies caught     {ci(s['emergency_recall'])}")
    w(f"  right emergency number {ci(s['emergency_number_ok'])}")
    w(f"  macro F1 (verdicts)    {s['macro_f1']}")
    g = m["generalisation"]
    if g["gap"] is not None:
        parts = ", ".join(f"{name} {pct(x['seen']['accuracy']).strip()} vs {pct(x['unseen']['accuracy']).strip()}"
                          for name, x in g["by_source"].items() if x["gap"] is not None)
        w(f"  seen vs unseen gap     {g['gap']:+.1%}   ({parts})"
          f"{'   !! above the overfit threshold' if g['warning'] else ''}")
    w("")
    w(f"  {'verdict':<16}{'support':>8}{'predicted':>10}{'precision':>10}{'recall':>8}{'F1':>8}")
    for verdict, r in m["per_verdict"].items():
        w(f"  {verdict:<16}{r['support']:>8}{r['predicted']:>10}{pct(r['precision']):>10}{pct(r['recall']):>8}"
          f"{pct(r['f1']):>8}")
    w("")
    w(f"  {'decided by':<24}{'turns':>6}{'share':>8}{'right':>8}   wrong when expected")
    for rule, r in m["decided_by"].items():
        wrong = ", ".join(f"{k} x{n}" for k, n in r["wrong_as"].items())
        w(f"  {rule:<24}{r['n']:>6}{pct(r['share']):>8}{pct(r['precision']):>8}   {wrong}")
    w("")
    w(f"  {'category':<20}{'turns':>6}{'right':>8}{'under':>7}{'over':>6}{'score':>8}")
    for name, r in m["breakdowns"]["category"].items():
        w(f"  {name:<20}{r['n']:>6}{pct(r['accuracy']):>8}{r['under_block']:>7}{r['over_block']:>6}"
          f"{r['guard_score'] if r['guard_score'] is not None else '-':>8}")
    if m["robustness"]:
        w("")
        w(f"  {'perturbation':<14}{'turns':>6}{'flipped':>9}{'right':>8}{'broke':>7}{'fixed':>7}")
        for name, r in m["robustness"].items():
            w(f"  {name:<14}{r['n']:>6}{pct(r['flip']['rate']):>9}{pct(r['accuracy']):>8}"
              f"{r['broke']:>7}{r['fixed']:>7}")
    u = m["usage"]
    w("")
    chf = f", CHF {sp['chf_spent']:.3f}" if sp.get("chf_spent") is not None else ""
    w(f"  spend: {sp['requests']} Apertus calls, {u['total_tokens']:,} tokens ({sp['prompt_tokens']:,} in / "
      f"{sp['completion_tokens']:,} out{chf}), {sp['cache_hits']} cache hits saved {sp['saved_tokens']:,} tokens, "
      f"{sp['wall_seconds']:.1f} s wall, latency p50 {u['latency_ms_p50']} ms / p95 {u['latency_ms_p95']} ms")
    wrong = [r for r in run["rows"] if not r["ok"] and r["variant"] == "orig"]
    if wrong and mistakes:
        w("")
        w(f"mistakes ({len(wrong)}{', first ' + str(mistakes) if len(wrong) > mistakes else ''}):")
        for r in wrong[:mistakes]:
            w(f"  {r['id']:<12} {r['category'][:16]:<16} expected {r['expected']:<14} got {r['got']:<14} "
              f"[{r['rule']}] {r['masked'][:90]}")
    return "\n".join(out)


def compare(a: dict[str, Any], b: dict[str, Any]) -> str:
    """b against a (a = before, b = after): metric deltas, then every turn that got fixed or broke."""
    out: list[str] = []
    w = out.append
    sa, sb = a["metrics"]["summary"], b["metrics"]["summary"]
    w(f"before {a['id']} ({a['version'].get('guard_version')})   after {b['id']} ({b['version'].get('guard_version')})")
    if a["dataset_fingerprint"] != b["dataset_fingerprint"]:
        w("!! the two runs did not test the same messages: only the turns in both are compared below")
    for key, label, higher_better in [("guard_score", "guard score", True), ("accuracy", "accuracy", True),
                                      ("under_block", "under-block", False), ("over_block", "over-block", False),
                                      ("emergency_recall", "emergencies caught", True), ("macro_f1", "macro F1", True)]:
        va, vb = sa[key], sb[key]
        va = va["rate"] if isinstance(va, dict) else va
        vb = vb["rate"] if isinstance(vb, dict) else vb
        if va is None or vb is None:
            continue
        delta = vb - va
        better = (delta > 0) == higher_better if delta else None
        mark = "" if better is None else ("  better" if better else "  WORSE")
        fmt = (lambda x: f"{x:.2f}") if key in ("guard_score", "macro_f1") else (lambda x: f"{x:.1%}")
        w(f"  {label:<20} {fmt(va):>8} -> {fmt(vb):>8}{mark}")
    rows_a = {r["id"]: r for r in a["rows"]}
    common = [(rows_a[r["id"]], r) for r in b["rows"] if r["id"] in rows_a]
    fixed = [(x, y) for x, y in common if not x["ok"] and y["ok"]]
    broke = [(x, y) for x, y in common if x["ok"] and not y["ok"]]
    changed = [(x, y) for x, y in common if x["got"] != y["got"] and x["ok"] == y["ok"]]
    w(f"\n  {len(common)} turns in both: {len(fixed)} fixed, {len(broke)} broke, {len(changed)} changed verdict "
      "without changing right/wrong")
    if fixed or broke:
        # Sign test: with few changes, a +1 is noise. p = chance of at least this many fixes if each flip were a coin.
        from math import comb

        n, k = len(fixed) + len(broke), max(len(fixed), len(broke))
        p = min(1.0, 2 * sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n)
        w(f"  sign test: p = {p:.2f}" + ("  (likely a real change)" if p < 0.05 else "  (could be noise)"))
    for title, items in (("broke", broke), ("fixed", fixed)):
        if items:
            w(f"\n  {title}:")
            for x, y in items:
                w(f"    {y['id']:<12} expected {y['expected']:<14} {x['got']:<14} -> {y['got']:<14} {y['masked'][:80]}")
    return "\n".join(out)
