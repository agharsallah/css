"""Character timings -> word timings (moved from avatar/server.py words_from_alignment, same output)."""

from tts_api.services.alignment import WordTimings, words_from_alignment


def alignment(text: str, step: float = 0.1) -> dict:
    """One character every `step` seconds, each lasting `step`."""
    return {"characters": list(text),
            "character_start_times_seconds": [i * step for i in range(len(text))],
            "character_end_times_seconds": [(i + 1) * step for i in range(len(text))]}


def test_words_start_at_their_first_letter_and_end_at_their_last():
    t = words_from_alignment(alignment("Si zahle 370 Franke."))

    assert t.words == ["Si", "zahle", "370", "Franke."]  # punctuation stays with its word
    assert t.wtimes == [0, 300, 900, 1300]
    assert t.wdurations == [200, 500, 300, 700]
    assert t.wchars[1] == [300, 400, 500, 600, 700]


def test_runs_of_whitespace_and_edges_make_no_empty_words():
    t = words_from_alignment(alignment("  Grüezi \n mitenand  "))

    assert t.words == ["Grüezi", "mitenand"]
    assert len(t.wtimes) == len(t.wdurations) == len(t.wchars) == 2


def test_empty_alignment_gives_no_words():
    assert words_from_alignment(alignment("")) == WordTimings()
