"""rrf_fuse: reciprocal-rank fusion of keyword and semantic hits sharing chunk ids."""

from __future__ import annotations

from bag_corpus.application.retrieval import rrf_fuse


def hit(i: str, **extra: object) -> dict:
    return {"id": i, "text": f"text {i}", **extra}


def test_a_passage_found_by_both_engines_ranks_first() -> None:
    keyword = [hit("a"), hit("both")]
    semantic = [hit("b", score=0.9), hit("both", score=0.8)]

    fused = rrf_fuse(keyword, semantic)

    assert fused[0]["id"] == "both"
    assert (fused[0]["keyword_rank"], fused[0]["semantic_rank"]) == (2, 2)


def test_each_engine_alone_still_contributes() -> None:
    fused = rrf_fuse([hit("k")], [hit("s", score=0.5)])

    assert {f["id"]: (f["keyword_rank"], f["semantic_rank"]) for f in fused} == {"k": (1, None), "s": (None, 1)}


def test_the_keyword_highlight_replaces_the_semantic_text() -> None:
    [only] = rrf_fuse([hit("x", text="with «match»")], [hit("x", text="plain", score=0.7)])

    assert only["text"] == "with «match»" and only["semantic_score"] == 0.7


def test_limit_and_empty_inputs() -> None:
    assert rrf_fuse([], []) == []
    assert len(rrf_fuse([hit(str(i)) for i in range(30)], [], limit=5)) == 5
