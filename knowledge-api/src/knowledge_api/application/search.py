"""The search pipeline (one ``SearchService.search`` call per tool call).

1. query analysis: language, exact tokens, lexicon expansion                       (domain.query)
2. candidate retrieval, in parallel: semantic (Qdrant), keyword on chunks and on
   not-yet-chunked pages (Postgres full text), exact (trigram regex)                (adapters)
3. weighted reciprocal-rank fusion                                                  (domain.scoring)
4. page metadata; whole pages cut into windows, the best window kept               (domain.text)
5. insurance domain prior, answer-language preference, recency tie-break           (domain.scoring)
6. optional cross-encoder rerank
7. de-duplication and diversity (MMR-lite)                                          (domain.packing)
8. neighbour expansion (adjacent chunks of the same section when a passage is short)
9. packing into the character budget, then ``url_in_lang`` via translation groups
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from ..domain.lexicon import Lexicon
from ..domain.models import Candidate, Passage, QueryAnalysis, SearchRequest, SearchResponse, Signals, publisher_of
from ..domain.packing import diversify, pack
from ..domain.ports import CorpusStore, Embedder, Reranker, SemanticIndex, StoreUnavailable
from ..domain.query import AnalyzedQuery, ExactTerm, analyze
from ..domain.scoring import apply_prior, rrf_fuse, sigmoid
from ..domain.supplements import SupplementIndex
from ..domain.text import content_words, score_window, stem_key, trim, windows
from ..settings import KnowledgeConfig

log = logging.getLogger(__name__)

POSTGRES_CHANNELS = ("keyword", "page_keyword", "exact")


class SearchService:
    """Hybrid retrieval over the corpus. Every collaborator is a port, so each strategy can be swapped (or faked)."""

    def __init__(self, *, store: CorpusStore, semantic: SemanticIndex | None, embedder: Embedder | None,
                 lexicon: Lexicon | None, config: KnowledgeConfig, reranker: Reranker | None = None,
                 executor: ThreadPoolExecutor | None = None, supplements: SupplementIndex | None = None) -> None:
        self.supplements = supplements
        self.store = store
        self.semantic = semantic
        self.embedder = embedder
        self.lexicon = lexicon
        self.cfg = config
        self.reranker = reranker
        self.executor = executor or ThreadPoolExecutor(max_workers=16, thread_name_prefix="retrieval")

    # ------------------------------------------------------------------ public

    def search(self, req: SearchRequest) -> SearchResponse:
        """Run the whole pipeline for one request. Raises ``StoreUnavailable`` when Postgres is down."""
        t0 = time.perf_counter()
        cfg = self.cfg
        timings: dict[str, int] = {}
        warnings: list[str] = []
        aq = analyze(req.query, lang=req.lang, lexicon=self.lexicon, expansion=req.expand_query and cfg.query.expansion,
                     chunk_langs_always=cfg.query.chunk_langs_always, max_terms=cfg.query.max_terms_per_lang,
                     min_token_len=cfg.query.min_token_len, exact_detection=cfg.query.exact_detection)
        if req.mode == "exact" and not aq.exact:  # the whole query is the substring
            aq.exact = [ExactTerm(req.query, re.escape(req.query), "quoted")]

        lists, ran = self._retrieve(aq, req, warnings, timings)
        weights = {"semantic": cfg.retrieval.weight_semantic, "keyword": cfg.retrieval.weight_keyword,
                   "page_keyword": cfg.retrieval.weight_page_keyword, "exact": cfg.retrieval.weight_exact}
        k = cfg.retrieval.rrf_k
        fused = rrf_fuse(lists, weights, k=k, limit=cfg.retrieval.fused_pool)
        # scale: a passage ranked first by every list, on a page with the strongest boost, in the answer language
        ideal = self._ideal(weights, k, ran) * self._max_prior(req)

        if self._nothing_relevant(lists, aq):
            fused = []
        exclude = set(req.exclude_ids)
        fused = [c for c in fused if c.key not in exclude]

        t = time.perf_counter()
        texts = self._hydrate(fused)
        if req.published_after:
            fused = [c for c in fused if (c.updated_at or c.published_at)
                     and (c.updated_at or c.published_at).date() > req.published_after]
        fused = self._cut_pages(fused, aq, texts)
        timings["hydrate"] = _ms(t)

        apply_prior(fused, rules=cfg.ranking.domain_rules, query=req.query, lang=req.lang,
                    insurance_focus=req.insurance_focus, lang_match_boost=cfg.ranking.lang_match_boost,
                    recency_weight=cfg.ranking.recency_weight, half_life_days=cfg.ranking.recency_half_life_days,
                    lo=cfg.ranking.min_domain_boost, hi=cfg.ranking.max_domain_boost, ideal=ideal)
        fused.sort(key=lambda c: (-c.final, c.key))

        use_rerank = cfg.rerank.enabled if req.rerank is None else req.rerank
        if use_rerank:
            if self.reranker is None:
                warnings.append("reranker not loaded: ranking without it")
            else:
                t = time.perf_counter()
                self._rerank(req.query, fused, ideal, req)
                timings["rerank"] = _ms(t)

        d = cfg.diversify
        chosen = diversify(fused, top_k=req.top_k, max_per_page=d.max_per_page, max_per_group=d.max_per_group,
                           same_page_penalty=d.same_page_penalty, near_duplicate=d.near_duplicate_jaccard,
                           exclude=exclude)
        t = time.perf_counter()
        if req.expand_context and chosen:
            self._expand(chosen)
        chosen = pack(chosen, max_chars=req.max_chars, min_passage_chars=cfg.packing.min_passage_chars)
        urls = self._urls_in_lang(chosen, req.lang)
        timings["finish"] = _ms(t)

        results = self._with_supplements([self._passage(c, urls) for c in chosen], req)
        took = _ms(t0)
        timings["total"] = took
        log.info("search mode=%s qlen=%d lang=%s qlang=%s results=%d chars=%d took_ms=%d timings=%s warnings=%d",
                 req.mode, len(req.query), req.lang, aq.query_lang, len(results), sum(len(r.text) for r in results),
                 took, timings, len(warnings))
        return SearchResponse(
            query=req.query, lang=req.lang, expanded_queries=aq.expanded_queries(), results=results,
            total_chars=sum(len(r.text) for r in results), took_ms=took, warnings=warnings, mode=req.mode,
            analysis=QueryAnalysis(query_lang=aq.query_lang, exact_terms=[e.label for e in aq.exact],
                                   concepts=aq.concepts, keyword_langs=list(aq.keyword_terms)),
            timings_ms=timings)

    def _with_supplements(self, results: list[Passage], req: SearchRequest) -> list[Passage]:
        """Add curated cantonal / international passages (corpus/supplements). A question that names a canton or a
        country gets that region's passages first: the federal corpus cannot answer it. Otherwise a supplement only
        fills a free place. Then top_k and the character budget hold again."""
        s = self.cfg.supplements
        if self.supplements is None or not s.enabled or req.sites or req.mode == "exact":
            return results
        hits = self.supplements.search(req.query, lang=req.lang, limit=s.limit, min_score=s.min_score,
                                       exclude=set(req.exclude_ids))
        if not hits:
            return results
        top = max((p.score for p in results), default=0.8)
        extra = [(h.region_match, Passage(
            id=h.chunk.id, content_id=h.chunk.doc_id, title=h.chunk.title, section=h.chunk.section, url=h.chunk.url,
            url_in_lang=h.chunk.url, site=(urlparse(h.chunk.url).hostname or "").removeprefix("www."),
            publisher=h.chunk.publisher, kind="supplement", content_type=h.chunk.kind, lang=h.chunk.lang,
            text=trim(h.chunk.text, s.max_chars), score=round(top if h.region_match else 0.5 * top, 4),
            updated_at=_fetched(h.chunk.fetched), source="supplement")) for h in hits]
        named = [p for match, p in extra if match]
        merged = named + [p for p in results if p.id not in {x.id for x in named}]
        merged += [p for match, p in extra if not match][: max(0, req.top_k - len(merged))]
        merged = merged[: req.top_k]
        while len(merged) > 1 and sum(len(p.text) for p in merged) > req.max_chars:
            merged.pop()  # the lowest-ranked passage goes first, as in pack()
        return merged

    # ------------------------------------------------------------------ steps

    def _retrieve(self, aq: AnalyzedQuery, req: SearchRequest, warnings: list[str],
                  timings: dict[str, int]) -> tuple[dict[str, list[Candidate]], list[str]]:
        cfg = self.cfg.retrieval
        jobs: dict[str, Callable[[], list[Candidate]]] = {}
        mode = req.mode
        if mode in ("hybrid", "semantic"):
            if self.semantic is None or self.embedder is None:
                warnings.append("vector store not configured: keyword only" if mode == "hybrid"
                                else "vector store not configured: no semantic results")
            else:
                jobs["semantic"] = lambda: self._semantic(aq, req)
        if mode in ("hybrid", "keyword") or (mode == "semantic" and "semantic" not in jobs):
            chunk_groups = {x: aq.term_groups[x] for x in aq.chunk_langs if aq.term_groups.get(x)}
            page_groups = {x: aq.term_groups[x] for x in aq.page_langs if aq.term_groups.get(x)}
            jobs["keyword"] = lambda: self.store.keyword_chunks(
                chunk_groups, limit=cfg.keyword_k, sites=req.sites, content_types=req.content_types,
                rank_function=cfg.keyword_rank_function, normalization=cfg.keyword_rank_normalization,
                common_df=cfg.common_df)
            if cfg.search_unchunked_pages:
                jobs["page_keyword"] = lambda: self.store.keyword_pages(
                    page_groups, limit=cfg.page_keyword_k, sites=req.sites, content_types=req.content_types,
                    rank_function=cfg.keyword_rank_function, normalization=cfg.keyword_rank_normalization,
                    common_df=cfg.common_df)
        exact_terms = aq.exact
        if mode == "hybrid":
            # in a long question, bare numbers ("5 Tage", "12 Jahre") are noise and every pattern costs a regex scan
            # of the pages: keep articles / quotes / amounts, at most max_exact_patterns of them
            exact_terms = [e for e in aq.exact if e.kind != "number" or len(aq.words) <= 4][: cfg.max_exact_patterns]
        if (mode == "exact" or mode == "hybrid") and exact_terms:
            jobs["exact"] = lambda: self.store.exact(
                [e.pattern for e in exact_terms], limit=cfg.exact_k, langs=aq.page_langs, sites=req.sites,
                content_types=req.content_types)

        started = time.perf_counter()
        futures = {name: self.executor.submit(_timed, fn) for name, fn in jobs.items()}
        others = [f for n, f in futures.items() if n != "exact"]
        wait(others, timeout=cfg.timeout_s)
        if "exact" in futures:  # exact lookups are a bonus in hybrid mode: never wait long for them
            budget = cfg.timeout_s if mode == "exact" else cfg.exact_timeout_s
            wait([futures["exact"]], timeout=max(0.0, budget - (time.perf_counter() - started)))
        lists: dict[str, list[Candidate]] = {}
        pg_errors: list[BaseException] = []
        for name, fut in futures.items():
            if not fut.done():
                fut.cancel()
                warnings.append(f"{name} search timed out")
                continue
            try:
                result, ms = fut.result()
                lists[name] = result
                timings[name] = ms
            except StoreUnavailable as e:
                pg_errors.append(e)
            except Exception as e:  # noqa: BLE001 - one channel down must not fail the search
                if name == "semantic":
                    warnings.append("vector store unavailable: keyword only")
                    log.warning("semantic search failed: %s", e.__class__.__name__)
                else:
                    warnings.append(f"{name} search failed")
                    log.exception("%s search failed", name)
        timings["retrieve"] = _ms(started)
        if pg_errors and not any(n in lists for n in POSTGRES_CHANNELS):
            raise StoreUnavailable(str(pg_errors[0]))
        # page_keyword and keyword are alternatives for one passage (it is either chunked or not)
        return lists, [n for n in jobs if n in lists]

    def _semantic(self, aq: AnalyzedQuery, req: SearchRequest) -> list[Candidate]:
        assert self.embedder is not None and self.semantic is not None
        cfg = self.cfg.retrieval
        vec = self.embedder.embed_query(aq.text)
        kw = {"limit": cfg.semantic_k, "sites": req.sites, "content_types": req.content_types,
              "exclude_ids": req.exclude_ids}
        hits = self.semantic.search(vec, **kw)
        pivot = cfg.semantic_pivot_lang
        if pivot and aq.query_lang != pivot:
            # e5 prefers passages in the query's own language even when they are off topic, and the corpus is mostly
            # German: interleave the best passages in the pivot language (first) with the unfiltered ones.
            hits = _interleave(self.semantic.search(vec, langs=[pivot], **kw), hits)[: cfg.semantic_k]
        floor = cfg.semantic_min_score
        return [h for h in hits if (h.semantic_score or 0.0) >= floor]

    def _ideal(self, weights: dict[str, float], k: int, ran: list[str]) -> float:
        kw = max([weights[n] for n in ("keyword", "page_keyword") if n in ran], default=0.0)
        total = kw + sum(weights[n] for n in ("semantic", "exact") if n in ran)
        return (total or 1.0) / (k + 1)

    def _max_prior(self, req: SearchRequest) -> float:
        r = self.cfg.ranking
        boost = max([1.0] + [x.factor for x in r.domain_rules]) if req.insurance_focus else 1.0
        return min(boost, r.max_domain_boost) * (r.lang_match_boost if req.lang else 1.0) * (1 + r.recency_weight)

    def _nothing_relevant(self, lists: dict[str, list[Candidate]], aq: AnalyzedQuery) -> bool:
        """Off-topic guard: no insurance concept, no exact token, and even the best vector hit is weak (cosine below
        ``empty_below_semantic``; e5 puts unrelated questions at 0.73-0.81, corpus questions at 0.84+). Then the
        honest answer is an empty list. Without vector search there is no such evidence: never empty."""
        floor = self.cfg.retrieval.empty_below_semantic
        if floor <= 0 or aq.groups or aq.exact or "semantic" not in lists:
            return False
        best = max((c.semantic_score or 0.0 for c in lists["semantic"]), default=0.0)
        return best < floor

    def _hydrate(self, cands: list[Candidate]) -> dict[str, str]:
        """Join page metadata onto the candidates (one query); returns the Markdown of the whole-page candidates
        that will be cut into windows."""
        page_ids = [c.content_id for c in cands if c.source == "page"][: self.cfg.context.page_candidates]
        meta = self.store.pages([c.content_id for c in cands], urls=[c.url for c in cands if c.url],
                                markdown_ids=page_ids)
        for c in cands:
            m = meta.get(c.content_id)
            if not m:
                continue
            c.kind = m.get("kind") or c.kind
            c.site = m.get("site") or c.site
            c.content_type = m.get("content_type") or c.content_type
            c.translation_group = m.get("translation_group") or c.translation_group
            c.breadcrumb = list(m.get("breadcrumb") or c.breadcrumb or [])
            c.description = m.get("description") or c.description
            c.published_at = m.get("published_at") or c.published_at
            c.updated_at = m.get("source_updated_at") or c.updated_at
            if not c.title:
                c.title = m.get("title") or ""
            if not c.url:
                c.url = m.get("url") or ""
        return {i: meta[i].get("markdown") or "" for i in page_ids if i in meta}

    def _cut_pages(self, cands: list[Candidate], aq: AnalyzedQuery, texts: dict[str, str]) -> list[Candidate]:
        """Whole-page candidates (not chunked) become their best window; the lowest-ranked ones are dropped (only
        ``page_candidates`` pages are read per query)."""
        ctx = self.cfg.context
        page_cands = [c for c in cands if c.source == "page"][: ctx.page_candidates]
        keep = {id(c) for c in page_cands}
        weights = self._term_weights(aq)
        exact_rx = [e.py_regex() for e in aq.exact]
        out = []
        for c in cands:
            if c.source != "page":
                out.append(c)
                continue
            if id(c) not in keep or not texts.get(c.content_id):
                continue
            ws = windows(texts[c.content_id], target_chars=ctx.page_window_chars)
            if not ws:
                continue
            title_terms = {stem_key(w) for w in content_words(c.title)}
            best, best_score = ws[0], float("-inf")
            for w in ws:
                s = score_window(w, weights, title_terms) + sum(3.0 for rx in exact_rx if rx.search(w.text))
                if s > best_score:
                    best, best_score = w, s
            c.text, c.heading_path, c.window_id = best.text, best.path, best.index
            c.page_windows = ws  # kept for neighbour expansion
            out.append(c)
        return out

    def _term_weights(self, aq: AnalyzedQuery) -> dict[str, float]:
        weights: dict[str, float] = {}
        for w in aq.words:
            weights[stem_key(w)] = 1.0
        for terms in aq.keyword_terms.values():
            for t in terms:
                for w in content_words(t):
                    weights.setdefault(stem_key(w), 0.6)
        return weights

    def _rerank(self, query: str, cands: list[Candidate], ideal: float, req: SearchRequest) -> None:
        r = self.cfg.rerank
        top = cands[: r.top_n]
        texts = [f"{c.title}\n{c.section}\n{c.text[: r.max_chars]}" for c in top]
        scores = self.reranker.score(query, texts) if self.reranker else []
        for c, s in zip(top, scores, strict=True):
            c.rerank = sigmoid(s)
            base = min(1.0, c.fused / ideal)
            lang = self.cfg.ranking.lang_match_boost if c.lang_match else 1.0
            c.final = c.domain_boost * lang * (r.alpha * c.rerank + (1 - r.alpha) * base)
        for c in cands[r.top_n:]:
            c.final *= (1 - r.alpha)
        cands.sort(key=lambda c: (-c.final, c.key))

    def _expand(self, chosen: list[Candidate]) -> None:
        """Short passages get their neighbours (same page, same top-level section), the next one first."""
        ctx = self.cfg.context
        short = [c for c in chosen if len(c.text) < ctx.neighbour_min_chars]
        if not short:
            return
        taken = {c.key for c in chosen}
        chunk_short = [c for c in short if c.source == "chunk" and c.ordinal is not None]
        found = self.store.neighbours([(c.content_id, int(c.ordinal)) for c in chunk_short], ctx.neighbour_window) \
            if chunk_short else {}
        for c in chunk_short:
            rows = [r for r in found.get(c.content_id, [])
                    if r["id"] not in taken and r["ordinal"] != c.ordinal
                    and abs(r["ordinal"] - c.ordinal) <= ctx.neighbour_window
                    and list(r["heading_path"] or [])[:1] == c.heading_path[:1]]
            after = sorted([r for r in rows if r["ordinal"] > c.ordinal], key=lambda r: r["ordinal"])
            before = sorted([r for r in rows if r["ordinal"] < c.ordinal], key=lambda r: -r["ordinal"])
            budget = ctx.neighbour_max_add_chars
            for r in after + before:
                if len(r["text"]) > budget:
                    continue
                c.text = c.text + "\n\n" + r["text"] if r["ordinal"] > c.ordinal else r["text"] + "\n\n" + c.text
                budget -= len(r["text"])
                c.expanded.append(r["ordinal"])
                taken.add(r["id"])
        for c in short:
            ws = c.page_windows
            if c.source != "page" or not ws or c.window_id is None:
                continue
            budget = ctx.neighbour_max_add_chars
            for j in (c.window_id + 1, c.window_id - 1):
                if 0 <= j < len(ws) and ws[j].path[:1] == ws[c.window_id].path[:1] and len(ws[j].text) <= budget:
                    c.text = c.text + "\n\n" + ws[j].text if j > c.window_id else ws[j].text + "\n\n" + c.text
                    budget -= len(ws[j].text)
                    c.expanded.append(j)

    def _urls_in_lang(self, chosen: list[Candidate], lang: str | None) -> dict[str, str]:
        if not lang:
            return {}
        groups = [c.translation_group for c in chosen if c.lang != lang and c.translation_group]
        try:
            return self.store.urls_in_lang(groups, lang) if groups else {}
        except StoreUnavailable:
            return {}

    @staticmethod
    def _passage(c: Candidate, urls: dict[str, str]) -> Passage:
        url_in_lang = urls.get(c.translation_group or "", c.url) if c.translation_group else c.url
        return Passage(
            id=c.id, content_id=c.content_id, title=c.title, section=c.section, url=c.url, url_in_lang=url_in_lang,
            site=c.site, publisher=publisher_of(c.site), kind=c.kind or ("document" if c.content_id.startswith(
                "document:") else "page"), content_type=c.content_type, lang=c.lang, text=c.text,
            score=round(max(0.0, min(1.0, c.final)), 4), published_at=c.published_at, updated_at=c.updated_at,
            translation_group=c.translation_group, source=c.source,
            signals=Signals(semantic_rank=c.semantic_rank, keyword_rank=c.keyword_rank or c.page_keyword_rank,
                            exact=c.exact_rank is not None, domain_boost=round(c.domain_boost, 3),
                            rerank=round(c.rerank, 4) if c.rerank is not None else None,
                            semantic_score=round(c.semantic_score, 4) if c.semantic_score is not None else None,
                            page_keyword=c.page_keyword_rank is not None, lang_match=c.lang_match,
                            expanded=c.expanded))


def _fetched(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value).replace(tzinfo=UTC) if value else None
    except ValueError:
        return None


def _interleave(*lists: list[Candidate]) -> list[Candidate]:
    """Round-robin merge of ranked lists, first occurrence of each key kept."""
    out: list[Candidate] = []
    seen: set[str] = set()
    for i in range(max((len(x) for x in lists), default=0)):
        for lst in lists:
            if i < len(lst) and lst[i].key not in seen:
                seen.add(lst[i].key)
                out.append(lst[i])
    return out


def _timed(fn: Callable[[], Any]) -> tuple[Any, int]:
    t = time.perf_counter()
    return fn(), _ms(t)


def _ms(t: float) -> int:
    return int(round((time.perf_counter() - t) * 1000))
