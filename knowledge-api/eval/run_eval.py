"""Retrieval eval of knowledge-api on the repo's Evals cases (``knowledge-api eval``).

For every case of the types the answerer handles (A explain, B calculation, D recommendation, I boundary, and C
clarify when it has sources), the first user turn (``std_de`` when the turn is Swiss German, else ``user``) is sent
to the search pipeline in-process with ``lang`` = the case's answer language. A result is a hit when its page belongs
to the translation group of one of the case's gold source pages (any language of the gold page counts).

Metrics per variant (ablation): hit@1, hit@3, hit@5, MRR@5, domain precision (share of the top-5 passages from
insurance-relevant content), latency p50/p95 (in-process ``took_ms``). Coverage is reported separately: is the gold
page in the corpus at all, and is it chunked (searchable by vector) or only as a whole page.

    uv run knowledge-api eval                      # all variants, both splits
    uv run knowledge-api eval --split fewshot      # tuning split only
    uv run knowledge-api eval --variants hybrid,default --limit 20
    uv run knowledge-api eval --config other.yaml  # try other weights

Writes ``eval/results/<timestamp>.json`` (+ ``.md`` with the tables).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))

from knowledge_api.application.container import build  # noqa: E402
from knowledge_api.domain.models import Candidate, SearchRequest  # noqa: E402
from knowledge_api.domain.scoring import is_insurance_relevant  # noqa: E402
from knowledge_api.settings import KnowledgeConfig, get_settings  # noqa: E402

TYPES = ("A_explain", "B_calculation", "C_clarify", "D_recommendation", "I_boundary")
LANG_MAP = {"de": "de", "fr": "fr", "it": "it", "en": "en", "rm": "de"}  # Romansh: the bot answers in German

# name -> request overrides (+ whether the variant needs the reranker)
VARIANTS: dict[str, dict] = {
    "keyword": {"mode": "keyword", "insurance_focus": False, "expand_query": False, "rerank": False},
    "semantic": {"mode": "semantic", "insurance_focus": False, "expand_query": False, "rerank": False},
    "hybrid": {"mode": "hybrid", "insurance_focus": False, "expand_query": False, "rerank": False},
    "hybrid+focus": {"mode": "hybrid", "insurance_focus": True, "expand_query": False, "rerank": False},
    "hybrid+focus+expansion": {"mode": "hybrid", "insurance_focus": True, "expand_query": True, "rerank": False},
    "+rerank": {"mode": "hybrid", "insurance_focus": True, "expand_query": True, "rerank": True},
}


def load_cases(split: str) -> list[dict]:
    sources = json.loads((REPO / "Evals" / "sources.json").read_text(encoding="utf-8"))
    cases = []
    for line in (REPO / "Evals" / "all_cases.jsonl").read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        if c["type"] not in TYPES or not c.get("sources"):
            continue
        if split != "all" and c.get("split") != split:
            continue
        turn = c["turns"][0]
        urls = [sources[k]["url"] for k in c["sources"] if k in sources]
        cases.append({"id": c["id"], "type": c["type"], "split": c.get("split"), "answer_lang": c["answer_lang"],
                      "lang": LANG_MAP.get(c["answer_lang"]), "query": (turn.get("std_de") or turn["user"])[:500],
                      "gold_urls": urls})
    return cases


def gold_groups(store, urls: list[str]) -> dict[str, dict]:
    """url -> {group, in_corpus, chunked} (chunked: some language of the page has chunks)."""
    rows = store._all("""
        SELECT u.url, c.translation_group AS grp,
               EXISTS (SELECT 1 FROM corpus.content c2 JOIN corpus.content_chunk cc ON cc.content_id = c2.id
                       WHERE c2.translation_group = c.translation_group) AS chunked
        FROM unnest(%s::text[]) AS u(url) LEFT JOIN corpus.content c ON c.url = u.url""", (list(set(urls)),))
    return {r["url"]: {"group": r["grp"], "in_corpus": r["grp"] is not None, "chunked": bool(r["chunked"])}
            for r in rows}


def pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def run(variant: str, overrides: dict, cases: list[dict], container, gold: dict, keywords) -> dict:
    per_case = []
    for case in cases:
        groups = {gold[u]["group"] for u in case["gold_urls"] if gold.get(u, {}).get("group")}
        req = SearchRequest(query=case["query"], lang=case["lang"], top_k=5, **overrides)
        resp = container.search.search(req)
        ranks = [i for i, r in enumerate(resp.results, 1) if r.translation_group in groups]
        first = ranks[0] if ranks else None
        relevant = [is_insurance_relevant(Candidate(key=r.id, content_id=r.content_id, site=r.site, url=r.url,
                                                    title=r.title, content_type=r.content_type), keywords)
                    for r in resp.results]
        per_case.append({
            "id": case["id"], "type": case["type"], "split": case["split"], "lang": case["lang"],
            "covered": bool(groups), "first_hit": first, "took_ms": resp.took_ms, "timings": resp.timings_ms,
            "domain_precision": sum(relevant) / len(relevant) if relevant else 0.0,
            "top": [{"title": r.title, "url": r.url, "lang": r.lang, "site": r.site, "score": r.score,
                     "group": r.translation_group, "source": r.source} for r in resp.results],
            "warnings": resp.warnings})
    return {"variant": variant, "overrides": overrides, "cases": per_case}


def metrics(per_case: list[dict], *, covered_only: bool = False) -> dict:
    rows = [c for c in per_case if c["covered"] or not covered_only]
    n = len(rows)
    if not n:
        return {"n": 0}

    def hit(k: int) -> float:
        return sum(1 for c in rows if c["first_hit"] and c["first_hit"] <= k) / n

    lat = [c["took_ms"] for c in rows]
    return {"n": n, "hit@1": hit(1), "hit@3": hit(3), "hit@5": hit(5),
            "mrr@5": sum(1 / c["first_hit"] for c in rows if c["first_hit"] and c["first_hit"] <= 5) / n,
            "domain_precision": statistics.mean(c["domain_precision"] for c in rows),
            "p50_ms": pct(lat, 0.5), "p95_ms": pct(lat, 0.95)}


def table(results: list[dict], split: str) -> str:
    out = [f"| variant ({split}) | n | hit@1 | hit@3 | hit@5 | MRR@5 | domain prec. | p50 ms | p95 ms |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for res in results:
        rows = [c for c in res["cases"] if split == "all" or c["split"] == split]
        m = metrics(rows)
        if not m["n"]:
            continue
        out.append(f"| {res['variant']} | {m['n']} | {m['hit@1']:.3f} | {m['hit@3']:.3f} | {m['hit@5']:.3f} | "
                   f"{m['mrr@5']:.3f} | {m['domain_precision']:.3f} | {m['p50_ms']:.0f} | {m['p95_ms']:.0f} |")
    return "\n".join(out)


def by(results: dict, key: str, split: str) -> str:
    rows = [c for c in results["cases"] if split == "all" or c["split"] == split]
    values = sorted({str(c[key]) for c in rows})
    out = [f"| {key} | n | hit@1 | hit@5 | MRR@5 |", "|---|---:|---:|---:|---:|"]
    for v in values:
        m = metrics([c for c in rows if str(c[key]) == v])
        out.append(f"| {v} | {m['n']} | {m['hit@1']:.3f} | {m['hit@5']:.3f} | {m['mrr@5']:.3f} |")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="knowledge-api eval")
    p.add_argument("--split", choices=["eval", "fewshot", "all"], default="all")
    p.add_argument("--variants", default=",".join(VARIANTS), help="comma-separated: " + ", ".join(VARIANTS))
    p.add_argument("--limit", type=int)
    p.add_argument("--config", type=Path, help="another knowledge.yaml")
    p.add_argument("--out", type=Path, default=ROOT / "eval" / "results")
    p.add_argument("--tag", default="")
    args = p.parse_args(argv)

    settings = get_settings()
    cfg = KnowledgeConfig.from_file(args.config or settings.config)
    names = [v.strip() for v in args.variants.split(",") if v.strip()]
    need_rerank = any(VARIANTS[n].get("rerank") for n in names)
    t = time.perf_counter()
    container = build(settings, config=cfg, with_reranker=need_rerank, stats_in_background=False)
    print(f"loaded in {time.perf_counter() - t:.1f}s; warnings: {container.startup_warnings}", file=sys.stderr)
    cases = load_cases(args.split)[: args.limit]
    gold = gold_groups(container.store, [u for c in cases for u in c["gold_urls"]])
    for case in cases:
        case["covered"] = any(gold.get(u, {}).get("in_corpus") for u in case["gold_urls"])
        case["chunked"] = any(gold.get(u, {}).get("chunked") for u in case["gold_urls"])

    # warm-up (first query pays connection setup and cold caches)
    container.search.search(SearchRequest(query="Franchise Selbstbehalt", lang="de"))
    results = []
    for name in names:
        t = time.perf_counter()
        res = run(name, VARIANTS[name], cases, container, gold, cfg.ranking.insurance_keywords)
        for c, case in zip(res["cases"], cases, strict=True):
            c["chunked"] = case["chunked"]
        results.append(res)
        m = metrics(res["cases"])
        print(f"{name:26s} hit@1 {m['hit@1']:.3f} hit@5 {m['hit@5']:.3f} mrr {m['mrr@5']:.3f} "
              f"dp {m['domain_precision']:.3f} p50 {m['p50_ms']:.0f} ({time.perf_counter() - t:.0f}s)", file=sys.stderr)
    container.close()

    cov = {"cases": len(cases), "gold_in_corpus": sum(c["covered"] for c in cases),
           "gold_chunked": sum(c["chunked"] for c in cases),
           "gold_urls": {u: g for u, g in gold.items()}}
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    args.out.mkdir(parents=True, exist_ok=True)
    splits = ["fewshot", "eval"] if args.split == "all" else [args.split]
    summary = {s: {r["variant"]: metrics([c for c in r["cases"] if c["split"] == s]) for r in results}
               for s in splits}
    payload = {"timestamp": stamp, "tag": args.tag, "config": cfg.model_dump(mode="json"), "coverage": cov,
               "summary": summary, "results": results}
    (args.out / f"{stamp}.json").write_text(json.dumps(payload, indent=1, ensure_ascii=False, default=str),
                                            encoding="utf-8")
    md = [f"# knowledge-api retrieval eval {stamp} {args.tag}".strip(), "",
          f"Cases: {cov['cases']}; gold page in corpus: {cov['gold_in_corpus']}; gold page chunked (vector-searchable):"
          f" {cov['gold_chunked']}.", ""]
    for s in splits:
        md += [table(results, s), ""]
    last = results[-1]
    for s in splits:
        md += [f"## {last['variant']} by type ({s})", "", by(last, "type", s), "",
               f"## {last['variant']} by language ({s})", "", by(last, "lang", s), "",
               f"## {last['variant']} by gold chunked ({s})", "", by(last, "chunked", s), ""]
    (args.out / f"{stamp}.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    print(f"\nwrote {args.out / (stamp + '.json')}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
