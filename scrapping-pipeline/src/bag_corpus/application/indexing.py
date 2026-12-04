"""Use case: chunk current versions, keep the chunks in Postgres (full-text, exact match) and their vectors in
Qdrant. Point ids equal chunk ids, so both stores answer with the same identifiers."""

from __future__ import annotations

import time
from collections.abc import Callable

from bag_corpus.application.context import Context, StepResult
from bag_corpus.domain.chunking import CHUNKER_VERSION, chunk_id, chunk_markdown
from bag_corpus.domain.ports import Embedder, IndexRepository, VectorIndex


def build_index(
    ctx: Context, repo: IndexRepository, embedder: Embedder | None, vectors: VectorIndex | None, *,
    limit: int | None = None, time_budget_seconds: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> StepResult:
    """Owners whose version or embedding model changed are re-chunked and re-embedded; removed owners leave
    both stores. A time budget bounds each run: the rest is picked up by the next run."""
    log = ctx.log.bind(step="index")
    deadline = clock() + time_budget_seconds if time_budget_seconds else None
    result = StepResult(status="succeeded")
    # the index key names everything that shapes the stored chunks: a new model or chunker re-indexes all owners
    ctx.progress(0, None, phase="loading the embedding model", force=True)
    model = f"{embedder.model_name if embedder and vectors else 'chunks-only'}/chunker-v{CHUNKER_VERSION}"
    if embedder and vectors:
        vectors.ensure_collection(embedder.dimension, embedder.model_name)

    for owner in repo.owners_to_unindex():
        if vectors:
            vectors.delete_owner(owner)
        repo.forget_owner(owner)
        result.stats["unindexed"] += 1

    items = repo.items_to_index(model=model, limit=limit)
    result.stats["to_index"] = len(items)
    for n, item in enumerate(items, 1):
        if deadline and clock() > deadline:
            result.stats["deferred"] = len(items) - n + 1
            result.note = f"time budget reached: {result.stats['deferred']} left for the next run"
            break
        try:
            chunks = chunk_markdown(item.markdown, max_chars=ctx.settings.chunk_max_chars)
            ids = [chunk_id(item.owner_key, c.ordinal) for c in chunks]
            if embedder and vectors and not chunks:
                vectors.delete_owner(item.owner_key)                    # e.g. a page emptied to its title
            elif embedder and vectors:
                embedded = embedder.embed_passages([c.embedding_text(item.title) for c in chunks])
                payloads = [{
                    "owner_key": item.owner_key, "owner_kind": item.owner_kind, "version_id": item.version_id,
                    "lang": item.lang, "title": item.title, "url": item.url, "ordinal": c.ordinal,
                    "heading_path": list(c.heading_path), "text": c.text, "chunk_sha256": c.sha256,
                    "embedding_model": embedder.model_name, **item.payload,
                } for c in chunks]
                vectors.upsert(ids, embedded, payloads)
                vectors.delete_owner(item.owner_key, keep_ids=ids)      # ordinals a longer old version had
            repo.replace_chunks(item, chunks, ids)
            repo.mark_indexed(item, model=model, chunk_count=len(chunks))
        except Exception as exc:  # noqa: BLE001 - next run retries this owner
            result.error(item.owner_key, exc)
            continue
        result.stats["indexed"] += 1
        result.stats["chunks"] += len(chunks)
        ctx.progress(n, len(items), phase="chunk & embed", **result.stats)
        if n % 100 == 0:
            log.info("index.progress", done=n, total=len(items), chunks=result.stats["chunks"])
    if vectors:
        result.stats["points_total"] = vectors.count() or 0
    result.stats["model"] = model  # type: ignore[assignment]
    result.status = result.final_status(attempted=len(items))
    return result
