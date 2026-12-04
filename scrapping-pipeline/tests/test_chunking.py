"""Heading-aware chunking: what a retrieved passage carries and how big it may be."""

from __future__ import annotations

import uuid

import pytest

from bag_corpus.domain.chunking import Chunk, chunk_id, chunk_markdown


def sentences(n: int, word: str = "Mosquito") -> str:
    return " ".join(f"{word} sentence number {i} carries some words." for i in range(n))


def table(rows: int) -> str:
    lines = ["| Nuclide | Half-life |", "| --- | --- |"]
    lines += [f"| Nuclide-{i} | {i} hours |" for i in range(rows)]
    return "\n".join(lines)


def test_each_chunk_carries_the_heading_path_it_sits_under() -> None:
    body = sentences(3)
    md = f"# Chikungunya\n\n{body}\n\n## Pathology\n\n{body}\n\n### Symptoms\n\n{body}\n\n## Prevention\n\n{body}\n"

    chunks = chunk_markdown(md, max_chars=1500, min_chars=0)

    assert [c.heading_path for c in chunks] == [
        ("Chikungunya",),
        ("Chikungunya", "Pathology"),
        ("Chikungunya", "Pathology", "Symptoms"),
        ("Chikungunya", "Prevention"),
    ]
    assert [c.ordinal for c in chunks] == [0, 1, 2, 3]


def test_a_skipped_heading_level_leaves_no_empty_path_element() -> None:
    chunks = chunk_markdown(f"# Page\n\n### Deep section\n\n{sentences(2)}\n", min_chars=0)

    assert [c.heading_path for c in chunks] == [("Page", "Deep section")]


def test_chunk_text_is_the_section_body_and_char_start_points_at_it() -> None:
    md = f"# Page\n\n{sentences(1)}\n"

    [chunk] = chunk_markdown(md, min_chars=0)

    assert chunk.text == sentences(1)
    assert md[chunk.char_start:].startswith(chunk.text)


@pytest.mark.parametrize("max_chars", [120, 300, 800])
def test_no_chunk_exceeds_max_chars_for_prose_and_lists(max_chars: int) -> None:
    list_block = "\n".join(f"- item {i}: {sentences(1)}" for i in range(15))
    md = f"# Page\n\n{sentences(40)}\n\n## List\n\n{list_block}\n\n## Word\n\n{'x' * (max_chars * 3)}\n"

    chunks = chunk_markdown(md, max_chars=max_chars, min_chars=50)

    assert max(len(c.text) for c in chunks) <= max_chars
    assert "".join(c.text for c in chunks).count("x") == max_chars * 3        # nothing lost in the hard wrap


def test_a_long_paragraph_is_split_at_sentence_boundaries() -> None:
    chunks = chunk_markdown(f"# Page\n\n{sentences(30)}\n", max_chars=200, min_chars=0)

    assert len(chunks) > 1
    assert all(c.text.endswith("words.") for c in chunks)
    assert " ".join(c.text for c in chunks) == sentences(30)


def test_a_long_table_is_split_between_rows_repeating_its_header() -> None:
    md = f"## Nuclides\n\n{table(30)}\n"

    chunks = chunk_markdown(md, max_chars=200, min_chars=0)

    assert len(chunks) > 1
    assert all(c.text.startswith("| Nuclide | Half-life |\n| --- | --- |\n| Nuclide-") for c in chunks)
    assert all(len(c.text) <= 200 for c in chunks)
    rows = [line for c in chunks for line in c.text.split("\n")[2:]]
    assert rows == table(30).split("\n")[2:]                                    # every row once, in order


def test_a_table_row_longer_than_the_limit_is_wrapped_with_its_header_on_each_piece() -> None:
    long_row = "| " + " ".join(["Leistung"] * 40) + " | b |"
    md = f"| H1 | H2 |\n| --- | --- |\n{long_row}\n| short | row |\n"

    chunks = chunk_markdown(md, max_chars=200, min_chars=0)

    assert all(len(c.text) <= 200 for c in chunks)
    assert all(c.text.startswith("| H1 | H2 |\n| --- | --- |\n") for c in chunks)
    assert sum(c.text.count("Leistung") for c in chunks) == 40          # nothing lost
    assert chunks[-1].text.endswith("| short | row |")


def test_pdf_markup_is_removed_from_headings_and_text() -> None:
    md = "# **4.2 <mark>Prämien</mark>**\n\nDie ~~<u>—</u>~~ <mark>Prämie</mark> wird jährlich festgelegt.\n"

    [chunk] = chunk_markdown(md, min_chars=0)

    assert chunk.heading_path == ("4.2 Prämien",)
    assert chunk.text == "Die Prämie wird jährlich festgelegt."


def test_garbage_from_scanned_tables_is_not_a_chunk_but_number_tables_are() -> None:
    garbage = "|**Cl)**<br>**(/j**<br>**••**<br>**C)(/j**<br>**::::::i**<br>l:I<br>**.c**<br>**\"O**|"
    tariffs = "| Franchise | Prämie |\n| --- | --- |\n| 300 | 412.50 |\n| 2500 | 289.10 |"

    assert chunk_markdown(f"# A\n\n{garbage}\n", min_chars=0) == []
    assert len(chunk_markdown(f"# B\n\n{tariffs}\n", min_chars=0)) == 1


def test_small_sections_are_merged_into_one_chunk() -> None:
    md = "# Page\n\n## A\n\nShort answer A.\n\n## B\n\nShort answer B.\n"

    chunks = chunk_markdown(md, max_chars=1500, min_chars=200)

    assert [c.text for c in chunks] == ["Short answer A.\n\n## B\n\nShort answer B."]  # B's title stays findable


def test_a_merged_section_keeps_its_title_findable() -> None:
    md = "# Page\n\n## Symptoms\n\nFever.\n\n## Vaccination\n\nOne dose.\n"

    [chunk] = chunk_markdown(md, max_chars=1500, min_chars=200)

    assert "Vaccination" in chunk.text or "Vaccination" in chunk.heading_path


def test_a_section_long_enough_to_stand_alone_starts_a_new_chunk() -> None:
    md = f"# Page\n\n## A\n\n{sentences(5)}\n\n## B\n\nShort answer B.\n"

    chunks = chunk_markdown(md, max_chars=1500, min_chars=200)

    assert [c.heading_path for c in chunks] == [("Page", "A"), ("Page", "B")]
    assert chunks[1].text == "Short answer B."


def test_paragraphs_fill_a_chunk_up_to_the_limit_before_starting_the_next() -> None:
    para = "p" * 90
    chunks = chunk_markdown("\n\n".join([para] * 5), max_chars=200, min_chars=0)

    assert [c.text for c in chunks] == [f"{para}\n\n{para}", f"{para}\n\n{para}", para]


def test_headings_only_markdown_has_no_chunks() -> None:
    assert chunk_markdown("# Title only\n\n## Empty section\n") == []


def test_chunking_is_deterministic() -> None:
    md = f"# Page\n\n{sentences(40)}\n\n## T\n\n{table(20)}\n"

    assert chunk_markdown(md, max_chars=300) == chunk_markdown(md, max_chars=300)


def test_chunk_id_is_stable_across_runs_and_machines() -> None:
    # pinned literal: changing the namespace or the key format would orphan every point in Qdrant
    assert chunk_id("page:ld_10585", 0) == "f6240750-cb26-5477-ab9b-fc422ae08fcd"


def test_chunk_id_differs_by_owner_and_ordinal_and_is_a_uuid() -> None:
    ids = {chunk_id("page:ld_1", 0), chunk_id("page:ld_1", 1), chunk_id("page:ld_2", 0)}

    assert len(ids) == 3
    assert all(uuid.UUID(i).version == 5 for i in ids)


def test_embedding_text_prefixes_title_and_section_path_without_repeating_the_title() -> None:
    chunk = Chunk(ordinal=0, heading_path=("Chikungunya", "Prevention"), text="Wear long sleeves.", char_start=0)

    assert chunk.embedding_text("Chikungunya") == "Chikungunya — Prevention\n\nWear long sleeves."


def test_embedding_text_of_a_top_level_chunk_is_title_then_text() -> None:
    chunk = Chunk(ordinal=0, heading_path=("Chikungunya",), text="Body.", char_start=0)

    assert chunk.embedding_text("Chikungunya") == "Chikungunya\n\nBody."
