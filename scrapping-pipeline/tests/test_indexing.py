"""build_index: chunks in the repository and points in the vector index stay in step with current versions."""

from __future__ import annotations

import pytest

from bag_corpus.application.indexing import build_index
from bag_corpus.domain.chunking import CHUNKER_VERSION, chunk_id
from bag_corpus.domain.model import SourceKind
from bag_corpus.infrastructure.vectors import HashEmbedder

from fakes import FakeVectorIndex, InMemoryCorpus, make_snapshot, run_step

OWNER = "page:ld_1"


def paragraphs(n: int, word: str = "fever") -> str:
    return "\n\n".join(f"{word} paragraph {i} " + "lorem ipsum dolor sit amet " * 8 for i in range(n))


@pytest.fixture
def vectors() -> FakeVectorIndex:
    return FakeVectorIndex()


def save(corpus: InMemoryCorpus, *snapshots) -> None:  # noqa: ANN002
    run_id = corpus.start_run("pages", trigger="test", params={})
    for snapshot in snapshots:
        corpus.save_snapshot(snapshot, run_id=run_id)


def index(corpus, settings, embedder, vectors):  # noqa: ANN001, ANN202
    return run_step(corpus, settings, "index", lambda ctx: build_index(ctx, corpus, embedder, vectors))


def test_points_are_upserted_under_their_chunk_ids_with_payload(corpus, settings, vectors) -> None:  # noqa: ANN001
    settings.chunk_max_chars = 400
    save(corpus, make_snapshot("ld_1", title="Fever", markdown=f"# Fever\n\n{paragraphs(4)}\n"))

    result = index(corpus, settings, HashEmbedder(16), vectors)

    chunks = corpus.chunks[OWNER]
    assert len(chunks) > 1
    assert vectors.ids_of(OWNER) == {chunk_id(OWNER, n) for n in range(len(chunks))}
    _, payload = vectors.points[chunk_id(OWNER, 0)]
    assert (payload["owner_kind"], payload["lang"], payload["title"], payload["embedding_model"]) == (
        "page", "de", "Fever", "hash-16")
    assert payload["text"] == chunks[0][1].text
    assert vectors.collection == (16, "hash-16")
    assert (result.stats["indexed"], result.stats["chunks"], result.stats["points_total"]) == (
        1, len(chunks), len(chunks))


def test_unchanged_owner_is_not_reindexed(corpus, settings, vectors) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1"))
    index(corpus, settings, HashEmbedder(16), vectors)

    assert index(corpus, settings, HashEmbedder(16), vectors).stats["to_index"] == 0


def test_a_shorter_new_version_deletes_the_stale_points(corpus, settings, vectors) -> None:  # noqa: ANN001
    settings.chunk_max_chars = 400
    save(corpus, make_snapshot("ld_1", markdown=f"# T\n\n{paragraphs(6)}\n"))
    index(corpus, settings, HashEmbedder(16), vectors)
    save(corpus, make_snapshot("ld_1", markdown="# T\n\nNow a single short paragraph.\n"))

    result = index(corpus, settings, HashEmbedder(16), vectors)

    assert result.stats["indexed"] == 1
    assert vectors.ids_of(OWNER) == {chunk_id(OWNER, 0)}
    assert [c.text for _, c in corpus.chunks[OWNER]] == ["Now a single short paragraph."]


def test_a_new_version_without_chunks_leaves_no_stale_points(corpus, settings, vectors) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1", markdown=f"# T\n\n{paragraphs(2)}\n"))
    index(corpus, settings, HashEmbedder(16), vectors)
    save(corpus, make_snapshot("ld_1", markdown="# Withdrawn\n"))

    index(corpus, settings, HashEmbedder(16), vectors)

    assert vectors.ids_of(OWNER) == set()


def test_removed_page_is_unindexed(corpus, settings, vectors) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1"), make_snapshot("ld_2"))
    index(corpus, settings, HashEmbedder(16), vectors)
    run_id = corpus.start_run("pages", trigger="test", params={})
    corpus.save_snapshot(make_snapshot("ld_2"), run_id=run_id)
    corpus.mark_missing(SourceKind.PAGE, run_id=run_id, langs=[make_snapshot().lang], threshold=1)

    result = index(corpus, settings, HashEmbedder(16), vectors)

    assert result.stats["unindexed"] == 1
    assert vectors.ids_of(OWNER) == set()
    assert OWNER not in corpus.chunks
    assert vectors.ids_of("page:ld_2") != set()


def test_noindex_page_is_never_indexed(corpus, settings, vectors) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1", robots="noindex, nofollow"))

    assert index(corpus, settings, HashEmbedder(16), vectors).stats["to_index"] == 0
    assert vectors.points == {}


def test_changing_the_embedding_model_reindexes_everything(corpus, settings, vectors) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1"), make_snapshot("ld_2"))
    index(corpus, settings, HashEmbedder(16), vectors)

    result = index(corpus, settings, HashEmbedder(32), FakeVectorIndex())

    assert (result.stats["to_index"], result.stats["model"]) == (2, f"hash-32/chunker-v{CHUNKER_VERSION}")


def test_without_vectors_only_chunks_are_kept(corpus, settings) -> None:  # noqa: ANN001
    save(corpus, make_snapshot("ld_1"))

    result = index(corpus, settings, None, None)

    expected = ("succeeded", f"chunks-only/chunker-v{CHUNKER_VERSION}", 1)
    assert (result.status, result.stats["model"], result.stats["indexed"]) == expected
    assert [cid for cid, _ in corpus.chunks[OWNER]] == [chunk_id(OWNER, 0)]


def test_an_owner_that_fails_is_reported_and_retried_next_run(corpus, settings) -> None:  # noqa: ANN001
    class BrokenIndex(FakeVectorIndex):
        def upsert(self, ids, vectors, payloads) -> None:  # noqa: ANN001
            raise ConnectionError("qdrant down")

    save(corpus, make_snapshot("ld_1"))
    result = index(corpus, settings, HashEmbedder(16), BrokenIndex())

    assert (result.status, result.stats["errors"]) == ("failed", 1)
    assert index(corpus, settings, HashEmbedder(16), FakeVectorIndex()).stats["indexed"] == 1


def test_hash_embedder_is_deterministic_and_normalised() -> None:
    embedder = HashEmbedder(8)

    [a] = embedder.embed_passages(["Fieber Fieber Mücke"])

    assert a == embedder.embed_query("Fieber Fieber Mücke")
    assert sum(x * x for x in a) == pytest.approx(1.0)


def test_pages_embedded_together_each_get_the_vectors_of_their_own_chunks(corpus, settings, vectors) -> None:  # noqa: ANN001
    settings.chunk_max_chars, settings.embed_group_chunks = 400, 5
    save(corpus, *(make_snapshot(f"ld_{i}", title=f"T{i}", markdown=f"# T{i}\n\n{paragraphs(i + 1, f'w{i}')}\n")
                   for i in range(4)))
    embedder = HashEmbedder(16)

    result = index(corpus, settings, embedder, vectors)

    assert result.stats["indexed"] == 4
    for owner, chunks in corpus.chunks.items():
        title = owner.removeprefix("page:ld_")
        for cid, chunk in chunks:
            assert vectors.points[cid][0] == embedder.embed_passages([chunk.embedding_text(f"T{title}")])[0]


def test_german_then_french_are_indexed_first(corpus, settings) -> None:  # noqa: ANN001
    from bag_corpus.domain.model import Language

    save(corpus, *(make_snapshot(f"ld_{lang.value}", lang=lang) for lang in (Language.EN, Language.IT, Language.FR,
                                                                             Language.DE)))

    assert [i.lang for i in corpus.items_to_index(model="m")] == ["de", "fr", "it", "en"]
