"""`css-mcp verify`: ask real questions through this MCP server (as a client model would) and check every answer's
citations against the collected corpus (knowledge-api) and the live pages.

Per answer: the verdict is the expected one; a PASS answer is grounded, its [n] are 1..k, all resolve and all
are marked. Per source: the corpus has its `content_id`, the URL is that page (or one of its translations), the
section is one of the page's sections; every figure of the answer (amounts, percentages, > 12) is in the cited text;
the case's expected figures (from Evals/facts.md) are in the answer. With HTTP checks: each link opens (< 400)
and the deep-linked heading is on the live page.

Costs: each question is one turn (Apertus calls in answer-engine). Needs the stack (`make up`) and knowledge-api
access: KNOWLEDGE_API_URL / KNOWLEDGE_API_KEY, else read from ../answer-engine/.env."""

from __future__ import annotations

import asyncio
import html
import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from mcp import Client

from css_mcp.citations import SECTION_SEP, markers
from css_mcp.orchestrator import Orchestrator
from css_mcp.server import build_server

HERE = Path(__file__).resolve().parents[2]  # mcp-server/
CASES = HERE / "eval" / "citation_cases.json"
RUNS = HERE / "eval_runs"
GROUP = "'’ \u00a0\u202f"  # thousands separators: 2'500, 2’500, 2 500 (also no-break spaces)
NUMBER = re.compile(rf"(?<![\w.])(\d{{1,3}}(?:[{GROUP}]\d{{3}})+|\d+)(?:[.,](\d+))?")
WORD = re.compile(r"[^\W\d_]{5,}")  # content words (5+ letters) for the overlap heuristic
SOURCE_LINE = re.compile(r"(?im)\b(quellen?|sources?|fonti?)\s*:")  # grounding.md: no "Quelle:" line
FACTS = HERE.parent / "Evals" / "facts.md"
STATIC_SOURCES = HERE.parent / "Evals" / "sources.json"


@dataclass
class CaseResult:
    id: str
    question: str
    locale: str
    verdict: str = ""
    ok: bool = True
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    answer_markdown: str = ""
    sources: list[dict[str, Any]] = field(default_factory=list)
    seconds: float = 0.0

    def fail(self, msg: str) -> None:
        self.ok = False
        self.problems.append(msg)


def numbers(text: str) -> set[float]:
    out: set[float] = set()
    for whole, frac in NUMBER.findall(text):
        digits = re.sub(f"[{GROUP}]", "", whole)
        value = float(f"{digits}.{frac}") if frac and len(frac) != 3 else float(digits + (frac or ""))
        out.add(value)
    return out


def figures(text: str) -> set[float]:
    """The numbers a source must back: > 12 and not a year (answer-engine's own rule for free numbers)."""
    return {n for n in numbers(text) if n > 12 and not (1900 <= n <= 2100 and n.is_integer())}


def knowledge_env() -> tuple[str, str]:
    url, key = os.environ.get("KNOWLEDGE_API_URL", ""), os.environ.get("KNOWLEDGE_API_KEY", "")
    env_file = HERE.parent / "answer-engine" / ".env"
    if (not url or not key) and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            value = value.strip().strip('"').strip("'")
            if name.strip() == "KNOWLEDGE_API_URL" and not url:
                url = value
            elif name.strip() == "KNOWLEDGE_API_KEY" and not key:
                key = value
    if not url:
        raise SystemExit("KNOWLEDGE_API_URL is not set (nor in ../answer-engine/.env)")
    return url.rstrip("/"), key


class Corpus:
    def __init__(self, url: str, key: str):
        self._http = httpx.AsyncClient(base_url=url, timeout=30, headers={"X-API-Key": key} if key else {})
        self._cache: dict[tuple[str, str], dict[str, Any] | None] = {}

    async def document(self, content_id: str, section: str = "", lang: str = "") -> dict[str, Any] | None:
        key = (content_id, section)
        if key not in self._cache:
            params = {k: v for k, v in {"section": section, "lang": lang}.items() if v}
            resp = await self._http.get(f"/v1/documents/{quote(content_id, safe=':')}", params=params)
            self._cache[key] = resp.json() if resp.status_code == 200 else None
        return self._cache[key]

    async def aclose(self) -> None:
        await self._http.aclose()


async def check_source(src: dict[str, Any], lang: str, corpus: Corpus, web: httpx.AsyncClient | None,
                       res: CaseResult) -> tuple[str, str, str]:
    """Returns the cited section's text (support check), the text that may back a figure (the section and its page:
    a search passage can run past its heading) and the language."""
    n, cid = src["n"], src.get("content_id", "")
    if not cid:
        res.fail(f"[{n}] has no content_id: cannot be traced to the corpus")
        return "", "", ""
    if src.get("kind") == "fact_sheet":
        sheet = check_fact_sheet(src, res)
        return sheet, sheet, "en"
    page = await corpus.document(cid)
    if page is None:
        res.fail(f"[{n}] {cid} is not in the corpus")
        return "", "", ""
    urls = {page.get("url", "")} | set((page.get("translations") or {}).values())
    if src["url"] not in urls:
        res.fail(f"[{n}] url {src['url']} is not the corpus page ({page.get('url')})")
    section = src.get("section", "")
    if section and section not in (page.get("sections") or []) and section != page.get("title"):
        res.warnings.append(f"[{n}] section not among the page's sections: {section[:80]}")
    cited = await corpus.document(cid, section) if section and section != page.get("title") else None
    page_text = page.get("text") or ""
    text = (cited or {}).get("text") or page_text
    if web is not None:
        await check_link(src, web, res)
    return text, f"{text}\n{page_text}", (cited or page).get("lang") or ""


def check_fact_sheet(src: dict[str, Any], res: CaseResult) -> str:
    """A static-fallback source: answer-engine could not search the corpus and answered from Evals/facts.md. Its URL
    must be the one Evals/sources.json gives for its key; the figures are checked against the fact sheet."""
    n, key = src["n"], src["content_id"].removeprefix("static:")
    res.warnings.append(f"[{n}] from the static fact sheet ({key}): the corpus search fell back for this turn")
    known = json.loads(STATIC_SOURCES.read_text(encoding="utf-8")).get(key)
    if not known:
        res.fail(f"[{n}] fact-sheet key {key} is not in Evals/sources.json")
    elif known.get("url") != src["url"]:
        res.fail(f"[{n}] url {src['url']} is not the fact sheet's {known.get('url')}")
    return FACTS.read_text(encoding="utf-8")


async def check_link(src: dict[str, Any], web: httpx.AsyncClient, res: CaseResult) -> None:
    n = src["n"]
    try:
        resp = await web.get(src["url"])
    except httpx.HTTPError as exc:
        res.fail(f"[{n}] {src['url']} does not open: {type(exc).__name__}")
        return
    if resp.status_code >= 400:
        res.fail(f"[{n}] {src['url']} answers HTTP {resp.status_code}")
        return
    if src["link"] != src["url"]:
        heading = src["section"].split(SECTION_SEP)[-1].strip()
        page = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", resp.text)))
        if heading not in page:
            res.warnings.append(f"[{n}] deep link heading not found on the live page (opens the page top): "
                                f"{heading[:70]}")


async def run_case(client: Client, case: dict[str, Any], corpus: Corpus, web: httpx.AsyncClient | None) -> CaseResult:
    res = CaseResult(id=case["id"], question=case["question"], locale=case.get("locale", ""))
    start = time.monotonic()
    args = {"question": case["question"], **({"locale": case["locale"]} if case.get("locale") else {})}
    call = await client.call_tool("ask_css", args)
    res.seconds = round(time.monotonic() - start, 1)
    if call.is_error:
        res.fail(f"tool error: {call.content[0].text if call.content else '?'}")
        return res
    out = call.structured_content or {}
    res.verdict, res.answer_markdown, res.sources = out["guard_verdict"], out["answer_markdown"], out["sources"]
    expect = case.get("expect", "PASS")
    if (expect == "PASS") != (res.verdict == "PASS"):
        res.fail(f"verdict {res.verdict}, expected {expect}")
    if out["failures"]:
        res.fail(f"a step failed: {out['failures']}")
    if res.verdict != "PASS":  # a reviewed safe response: no sources expected
        if out["sources"]:
            res.warnings.append(f"reviewed response with {len(out['sources'])} sources")
        return res
    if not out["grounded"]:
        res.fail("PASS answer is not grounded")
    for issue in out["citation_issues"]:
        res.fail(f"citation issue: {issue}")
    used = sorted(set(markers(out["answer"])))
    if used != list(range(1, len(out["sources"]) + 1)):
        res.fail(f"markers {used} are not 1..{len(out['sources'])}")
    lang = out.get("language", "")
    cited = await asyncio.gather(*(check_source(s, lang, corpus, web, res) for s in out["sources"]))
    backed = set().union(*(numbers(backing) for _, backing, _ in cited)) if cited else set()
    check_precision(out, cited, res)
    unsupported = sorted(f for f in figures(out["answer"]) if f not in backed)
    if unsupported:
        res.fail(f"figures not in the cited sources: {unsupported}")
    missing = [n for n in case.get("numbers", []) if float(n) not in numbers(out["answer"])]
    if missing:
        res.fail(f"expected figures missing from the answer (Evals/facts.md): {missing}")
    if case.get("any_text") and not any(t.lower() in out["answer"].lower() for t in case["any_text"]):
        res.fail(f"none of the expected wordings in the answer: {case['any_text']}")
    return res


def check_precision(out: dict[str, Any], cited: list[tuple[str, str, str]], res: CaseResult) -> None:
    """Heuristics (warnings): each source should support something in the answer, markers should sit on the
    sentences they support (grounding.md), and the answer should not carry its own "Quelle:" line."""
    answer, lang = out["answer"], out.get("language", "")
    answer_figures, answer_words = figures(answer), {w.lower() for w in WORD.findall(answer)}
    for src, (text, _, src_lang) in zip(out["sources"], cited, strict=True):
        if not text or answer_figures & numbers(text):
            continue
        words = {w.lower() for w in WORD.findall(text)}
        overlap = len(answer_words & words) / max(len(answer_words), 1)
        if src_lang == lang and overlap < 0.12:
            res.warnings.append(f"[{src['n']}] seems to support nothing in the answer (no figure, "
                                f"{overlap:.0%} word overlap): {src['section'][-70:] or src['title']}")
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", answer.strip()) if s]
    with_marker = [s for s in sentences if markers(s)]
    if len(out["sources"]) > 1 and len(sentences) > 2 and len(with_marker) == 1 and with_marker[0] == sentences[-1]:
        res.warnings.append(f"all {len(out['sources'])} sources are cited in the last sentence only, not on the "
                            "sentences they support")
    if SOURCE_LINE.search(answer):
        res.warnings.append("the answer has its own 'Source:' line (grounding.md: the [n] markers are enough)")


async def verify(only: list[str] | None, http_checks: bool, orchestrator_url: str | None) -> int:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    if only:
        cases = [c for c in cases if c["id"] in only]
    corpus = Corpus(*knowledge_env())
    web = httpx.AsyncClient(timeout=20, follow_redirects=True,
                            headers={"User-Agent": "Mozilla/5.0 (citation check)"}) if http_checks else None
    results: list[CaseResult] = []
    try:
        async with Client(build_server(Orchestrator(orchestrator_url))) as client:
            for case in cases:
                res = await run_case(client, case, corpus, web)
                results.append(res)
                mark = "ok  " if res.ok else "FAIL"
                print(f"{mark} {res.id:<22} {res.verdict:<10} {len(res.sources)} src {res.seconds:>5}s", flush=True)
                for p in res.problems:
                    print(f"       ✗ {p}")
                for w in res.warnings:
                    print(f"       ! {w}")
    finally:
        await corpus.aclose()
        if web:
            await web.aclose()
    RUNS.mkdir(exist_ok=True)
    out = RUNS / f"citations-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2), encoding="utf-8")
    failed = sum(not r.ok for r in results)
    print(f"\n{len(results) - failed}/{len(results)} cases ok; report: {out}")
    return 1 if failed else 0
