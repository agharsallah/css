"""Speech-to-text -> privacy-filter on the 10 challenge recordings.

The transcripts are real speech-to-text output, already saved by other modules (no audio is processed here):
  - whisper-large-v3, the model detection-transcription uses: research/testing-stt/runs/.../raw/whisper-large-v3.json
  - Nemotron, its optional Swiss German model (8 Swiss German clips): detection-transcription/results/nemotron_css.json

Two checks per transcript:
  A. as transcribed: the questions contain no personal data, so nothing may be masked, and the amounts and
     terms the next modules need must survive;
  B. with one synthetic sentence of personal data added, written the way speech-to-text writes speech
     (spelled-out digits, no punctuation): it must be masked, and the question must still survive.

    uv run python eval/speech_chain.py            # with Apertus (model from PRIVACY_FILTER_MODEL)
    uv run python eval/speech_chain.py --no-llm   # regex rules only
"""

import argparse
import json
import re
import sys
from pathlib import Path

from privacy_filter import anonymize, filter_request

REPO = Path(__file__).resolve().parents[2]
SOURCES = {
    "whisper-large-v3": REPO / "research/testing-stt/runs/20261204T132240Z/raw/whisper-large-v3.json",
    "nemotron": REPO / "detection-transcription/results/nemotron_css.json",
}

# What the bot needs from each question (from data_description.md). Compared without ' and spaces in numbers.
KEEP = {
    "01": ["Franchise", "Selbstbehalt"],
    "02": ["Franchise", "300", "1000"],
    "03": ["franchise", "quote-part"],
    "04": ["200", "franchise"],
    "05": ["Franchise", "Selbstbehalt"],
    "06": ["Dezember", "Januar", "Franchise"],
    "07": ["Franchise"],
    "08": ["Franchise", "Selbstbehalt"],
    "09": ["1000", "300", "Franchise"],
    "10": ["CSS", "Versichertennummer"],
}

# Synthetic personal data as speech-to-text would write it, and the values that must disappear.
INJECT_DE = [
    ("Ich heisse Marco Keller und wohne an der Gerbergasse 5 in Basel.", ["Marco Keller", "Gerbergasse 5"]),
    ("Meine Versichertennummer ist sieben fünf sechs eins zwei drei vier fünf sechs sieben acht neun null.",
     ["sieben fünf sechs eins zwei drei vier fünf sechs sieben acht neun null"]),
    ("Sie erreichen mich unter 079 456 12 34, ich bin die Frau von Peter Wyss.", ["079 456 12 34", "Peter Wyss"]),
    ("Ich bin Sandra Imhof, geboren am 3. Mai 1998, und habe Asthma.", ["Sandra Imhof", "3. Mai 1998", "Asthma"]),
]
INJECT_FR = [
    ("Je m'appelle Claire Monnet, mon numéro AVS est 756.1234.5678.97.", ["Claire Monnet", "756.1234.5678.97"]),
    ("J'habite chemin des Roses 8, 1950 Sion, et je suis enceinte.", ["chemin des Roses 8", "1950 Sion", "enceinte"]),
]


def load_transcripts() -> list[tuple[str, str, str]]:
    """(source, clip number, text) for every saved transcript."""
    rows = []
    whisper = json.loads(SOURCES["whisper-large-v3"].read_text(encoding="utf-8"))
    for clip, data in sorted(whisper["clips"].items()):
        rows.append(("whisper-large-v3", clip[:2], data["text"]))
    nemotron = json.loads(SOURCES["nemotron"].read_text(encoding="utf-8"))
    for item in nemotron["files"]:
        rows.append(("nemotron", item["file"][:2], item["text"]))
    return rows


def norm(text: str) -> str:
    """For comparing: no thousands separators or spaces inside numbers, lower case."""
    return re.sub(r"(?<=\d)['’ ](?=\d)", "", text).lower()


def lost_terms(clip: str, clean_text: str) -> list[str]:
    return [term for term in KEEP[clip] if norm(term) not in norm(clean_text)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-llm", action="store_true")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.no_llm:
        anonymize.default_detector = lambda: None  # type: ignore[assignment]

    rows = load_transcripts()
    totals = {"a_ok": 0, "a_n": 0, "b_removed": 0, "b_total": 0, "b_kept": 0, "b_n": 0, "llm": 0}

    print("A. Transcripts as they are: nothing to mask, every needed term kept")
    print(f"{'source':<17} {'clip':<5} {'masked':<28} lost")
    for source, clip, text in rows:
        lang = "fr" if clip in ("03", "04") else "de"
        result = filter_request({"text": text, "language": lang, "trace_id": f"{source}-{clip}"})
        lost = lost_terms(clip, result.clean_text)
        totals["a_n"] += 1
        totals["a_ok"] += not result.pii_found and not lost
        totals["llm"] += result.llm_checked
        masked = ",".join(e.placeholder for e in result.entities) or "-"
        if result.pii_found or lost:
            print(f"{source:<17} {clip:<5} {masked:<28} {', '.join(lost) or '-'}")
            print(f"{'':<23}-> {result.clean_text[:160]}")

    print("\nB. Same transcripts + one sentence of personal data")
    print(f"{'source':<17} {'clip':<5} {'removed':<8} problems")
    for i, (source, clip, text) in enumerate(rows):
        lang = "fr" if clip in ("03", "04") else "de"
        sentence, values = (INJECT_FR if lang == "fr" else INJECT_DE)[i % (2 if lang == "fr" else 4)]
        result = filter_request({"text": f"{text} {sentence}", "language": lang})
        leaks = [v for v in values if norm(v) in norm(result.clean_text)]
        lost = lost_terms(clip, result.clean_text)
        totals["b_removed"] += len(values) - len(leaks)
        totals["b_total"] += len(values)
        totals["b_kept"] += not lost
        totals["b_n"] += 1
        totals["llm"] += result.llm_checked
        problems = [f"LEAK {v!r}" for v in leaks] + [f"LOST {t!r}" for t in lost]
        print(f"{source:<17} {clip:<5} {len(values) - len(leaks)}/{len(values):<6} {'; '.join(problems) or 'ok'}")

    n = totals["a_n"] + totals["b_n"]
    print(f"\nA. clean transcripts left untouched: {totals['a_ok']}/{totals['a_n']}")
    print(f"B. personal data removed: {totals['b_removed']}/{totals['b_total']}"
          f" = {totals['b_removed'] / totals['b_total']:.0%}")
    print(f"B. question terms still there: {totals['b_kept']}/{totals['b_n']}")
    print(f"Apertus used on {totals['llm']}/{n} texts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
