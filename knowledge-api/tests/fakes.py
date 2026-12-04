"""In-memory stand-ins for the ports (no network, no models)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from knowledge_api.adapters.models import HashEmbedder
from knowledge_api.domain.models import Candidate, site_of
from knowledge_api.domain.ports import StoreUnavailable
from knowledge_api.domain.text import fold, stem_key, words


def _pg_to_py(pattern: str) -> str:
    return pattern.replace(r"\m", r"\b").replace(r"\M", r"\b")


def _flat(groups: dict[str, list[list[str]]]) -> dict[str, list[str]]:
    return {lang: [t for g in gs for t in g] for lang, gs in groups.items()}


def _match_score(text: str, terms: list[str]) -> float:
    toks = {stem_key(w) for w in words(text)}
    score = 0.0
    for t in terms:
        parts = [stem_key(w) for w in words(t)]
        if parts and all(p in toks for p in parts):
            score += 1.0
    return score


class FakeStore:
    """Pages (``corpus.content`` rows) and chunks (``corpus.content_chunk`` rows) in lists."""

    def __init__(self, pages: list[dict[str, Any]], chunks: list[dict[str, Any]]) -> None:
        self.pages_ = {p["id"]: p for p in pages}
        self.chunks = chunks
        self.down = False
        self.calls: list[str] = []

    def _guard(self, name: str) -> None:
        self.calls.append(name)
        if self.down:
            raise StoreUnavailable("postgres down (fake)")

    def healthy(self) -> bool:
        return not self.down

    def _chunked(self, cid: str) -> bool:
        return any(c["content_id"] == cid for c in self.chunks)

    def _site_ok(self, site: str, sites, ctype, ctypes) -> bool:
        return (not sites or site in sites) and (not ctypes or ctype in ctypes)

    def _chunk_cand(self, c: dict[str, Any]) -> Candidate:
        kind = c.get("kind", "page")
        return Candidate(key=c["id"], content_id=c["content_id"], source="chunk", lang=c["lang"], title=c["title"],
                         url=c["url"], kind=kind, site=site_of(kind, c["content_id"]),
                         heading_path=list(c.get("heading_path", [])), ordinal=c["ordinal"], text=c["text"])

    def keyword_chunks(self, groups, *, limit, sites=None, content_types=None, rank_function="ts_rank",
                       normalization=1, common_df=0.1) -> list[Candidate]:
        self._guard("keyword_chunks")
        terms = _flat(groups)
        scored = []
        for c in self.chunks:
            if c["lang"] not in terms:
                continue
            page = self.pages_.get(c["content_id"], {})
            if not self._site_ok(site_of(c.get("kind"), c["content_id"]), sites, page.get("content_type"),
                                 content_types):
                continue
            s = _match_score(c["title"] + " " + c["text"], terms[c["lang"]])
            if s > 0:
                scored.append((s, c))
        scored.sort(key=lambda x: (-x[0], x[1]["id"]))
        return [self._chunk_cand(c) for _, c in scored[:limit]]

    def keyword_pages(self, groups, *, limit, sites=None, content_types=None, rank_function="ts_rank",
                      normalization=1, common_df=0.1) -> list[Candidate]:
        self._guard("keyword_pages")
        terms = _flat(groups)
        scored = []
        for p in self.pages_.values():
            if p["lang"] not in terms or self._chunked(p["id"]):
                continue
            if not self._site_ok(p["site"], sites, p.get("content_type"), content_types):
                continue
            s = _match_score(p["title"] + " " + p["markdown"], terms[p["lang"]])
            if s > 0:
                scored.append((s, p))
        scored.sort(key=lambda x: (-x[0], x[1]["id"]))
        return [self._page_cand(p) for _, p in scored[:limit]]

    def _page_cand(self, p: dict[str, Any]) -> Candidate:
        return Candidate(key=f"page:{p['id']}", content_id=p["id"], source="page", lang=p["lang"], title=p["title"],
                         url=p["url"], kind=p.get("kind", "page"), site=p["site"],
                         content_type=p.get("content_type"), translation_group=p.get("translation_group"))

    def exact(self, patterns: Sequence[str], *, limit, langs=None, sites=None, content_types=None):
        self._guard("exact")
        rx = re.compile("|".join(f"({_pg_to_py(p)})" for p in patterns), re.IGNORECASE)
        out = [self._chunk_cand(c) for c in self.chunks if rx.search(c["text"])]
        out += [self._page_cand(p) for p in self.pages_.values()
                if rx.search(p["markdown"]) and not self._chunked(p["id"]) and (not langs or p["lang"] in langs)]
        return out[:limit]

    def pages(self, content_ids, *, urls=(), markdown_ids=(), max_markdown=60000):
        self._guard("pages")
        out = {}
        for i in content_ids:
            if i in self.pages_:
                p = self.pages_[i]
                out[i] = {**p, "source_updated_at": p.get("updated_at"),
                          "markdown": p["markdown"][:max_markdown] if i in markdown_ids else None}
        return out

    def markdown(self, content_ids):
        self._guard("markdown")
        return {i: self.pages_[i]["markdown"] for i in content_ids if i in self.pages_}

    def neighbours(self, wanted, window):
        self._guard("neighbours")
        out: dict[str, list[dict[str, Any]]] = {}
        for cid, o in wanted:
            for c in self.chunks:
                if (c["content_id"] == cid and abs(c["ordinal"] - o) <= window
                        and c["id"] not in {x["id"] for x in out.get(cid, [])}):
                    out.setdefault(cid, []).append(c)
        return out

    def urls_in_lang(self, groups, lang):
        self._guard("urls_in_lang")
        return {p["translation_group"]: p["url"] for p in self.pages_.values()
                if p.get("translation_group") in groups and p["lang"] == lang}

    def document(self, content_id):
        self._guard("document")
        p = self.pages_.get(content_id)
        return {**p, "source_updated_at": p.get("updated_at")} if p else None

    def translation(self, group, lang):
        self._guard("translation")
        for p in self.pages_.values():
            if p.get("translation_group") == group and p["lang"] == lang:
                return {**p, "source_updated_at": p.get("updated_at")}
        return None

    def translations(self, group):
        return {p["lang"]: p["url"] for p in self.pages_.values() if p.get("translation_group") == group}

    def chunks_of(self, content_id):
        self._guard("chunks_of")
        return sorted([{**c, "site": site_of(c.get("kind"), content_id)} for c in self.chunks
                       if c["content_id"] == content_id], key=lambda c: c["ordinal"])


class FakeSemantic:
    """Ranks chunks by shared folded words with the query text the embedder saw (no real vectors)."""

    def __init__(self, store: FakeStore, embedder: RecordingEmbedder) -> None:
        self.store = store
        self.embedder = embedder
        self.down = False

    def healthy(self) -> bool:
        return not self.down

    def search(self, vector, *, limit, sites=None, content_types=None, exclude_ids=(), langs=None):
        if self.down:
            raise ConnectionError("qdrant down (fake)")
        q = {fold(w) for w in words(self.embedder.last)}
        scored = []
        for c in self.store.chunks:
            if c["id"] in exclude_ids or (langs and c["lang"] not in langs):
                continue
            if sites and site_of(c.get("kind"), c["content_id"]) not in sites:
                continue
            overlap = len(q & {fold(w) for w in words(c["title"] + " " + c["text"])})
            if overlap:
                scored.append((overlap, c))
        scored.sort(key=lambda x: (-x[0], x[1]["id"]))
        out = []
        for overlap, c in scored[:limit]:
            cand = self.store._chunk_cand(c)
            cand.semantic_score = min(0.99, 0.7 + 0.05 * overlap)
            out.append(cand)
        return out


class RecordingEmbedder(HashEmbedder):
    def __init__(self) -> None:
        super().__init__(16)
        self.last = ""

    def embed_query(self, text: str) -> list[float]:
        self.last = text
        return super().embed_query(text)


class FakeReranker:
    name = "fake-reranker"

    def __init__(self, favourite: str) -> None:
        self.favourite = favourite

    def score(self, query, texts):
        return [5.0 if self.favourite in t else -5.0 for t in texts]


def page(id_: str, *, lang="de", site="bag.admin.ch", title="", url=None, markdown="", content_type="content-page",
         group=None, kind=None, breadcrumb=None, updated_at=None) -> dict[str, Any]:
    return {"id": id_, "lang": lang, "site": site, "title": title, "url": url or f"https://example/{lang}/{id_}",
            "markdown": markdown, "content_type": content_type, "translation_group": group or id_,
            "kind": kind or ("css_page" if site == "css.ch" else "page"), "breadcrumb": breadcrumb or [],
            "description": None, "published_at": None, "updated_at": updated_at or datetime(2026, 1, 1),
            "translations": [], "indexable": True}


def chunk(id_: str, content_id: str, ordinal: int, text: str, *, lang="de", title="", heading_path=None,
          kind="page", url=None) -> dict[str, Any]:
    return {"id": id_, "content_id": content_id, "ordinal": ordinal, "text": text, "lang": lang, "title": title,
            "heading_path": heading_path or [], "kind": kind, "url": url or f"https://example/{lang}/{content_id}"}
