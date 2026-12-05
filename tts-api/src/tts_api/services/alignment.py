"""Character timings -> word timings, for lip sync (the avatar) and word highlighting.

ElevenLabs' with-timestamps call returns one start and end time per character. The avatar animates per word
(TalkingHead-style `words`, `wtimes`, `wdurations` in ms) and times the mouth shapes inside a word by its letters
(`wchars`: each letter's start in ms). Whitespace separates words; punctuation stays with its word.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class WordTimings:
    words: list[str] = field(default_factory=list)
    wtimes: list[int] = field(default_factory=list)  # word start, ms from the start of the audio
    wdurations: list[int] = field(default_factory=list)  # ms
    wchars: list[list[int]] = field(default_factory=list)  # start (ms) of each letter of the word


def words_from_alignment(alignment: dict) -> WordTimings:
    """`alignment`: {characters, character_start_times_seconds, character_end_times_seconds} (ElevenLabs)."""
    out = WordTimings()
    word, start, end, times = "", None, None, []

    def flush() -> None:
        out.words.append(word)
        out.wtimes.append(round(start * 1000))
        out.wdurations.append(round((end - start) * 1000))
        out.wchars.append([round(t * 1000) for t in times])

    for ch, s, e in zip(alignment["characters"], alignment["character_start_times_seconds"],
                        alignment["character_end_times_seconds"], strict=False):
        if ch.isspace():
            if word:
                flush()
            word, start, times = "", None, []
            continue
        if start is None:
            start = s
        word += ch
        times.append(s)
        end = e
    if word:
        flush()
    return out
