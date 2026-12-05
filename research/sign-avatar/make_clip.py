"""Chain real DSGS dictionary signs (Signsuisse landmarks) for the A-038 answer into one clip for the 3D avatar.

    uv run --project sign-language/backend python research/sign-avatar/make_clip.py

Needs the Signsuisse samples first: cd sign-language/backend && uv run sign-api import-signsuisse.
Uses sign_api.demo.build_clip, the same chaining as the sign-language Demo tab (rest frames between signs).
Writes clip.json: frames (MediaPipe pose + hand landmarks, 25 fps), aspect, and the signs with their frame spans.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "sign-language" / "backend" / "src"))
from sign_api.demo import FRAME_MS, build_clip  # noqa: E402
from sign_api.service import SignService  # noqa: E402

# A-038, Heidi's spoken answer: "Nein, das stimmt nicht. Die Franchise und der Selbstbehalt sind gesetzlich
# vorgeschrieben. Rechnungen, die Sie nicht bezahlen, werden gemahnt [...]; offene Beträge verhindern auch einen
# Kassenwechsel. Wenn Sie Mühe haben zu zahlen, sprechen Sie früh mit Ihrer Kasse [...] Prämienverbilligung."
# Only signs in the ~100-sign vocabulary exist, so this is a short summary in signs, one phrase per group. The
# order was chosen by us, not by a deaf signer: it needs review before anyone relies on it.
PHRASES = [
    (["NEIN"], "Nein."),
    (["FRANCHISE", "BEZAHLEN"], "Die Franchise müssen Sie bezahlen."),
    (["RECHNUNG", "BEZAHLEN", "NICHT", "BRIEF"], "Rechnung nicht bezahlt: Sie bekommen eine Mahnung."),
    (["KRANKENKASSE", "WECHSELN", "NICHT"], "Dann ist kein Kassenwechsel möglich."),
    (["KRANKENKASSE", "FRAGEN"], "Fragen Sie Ihre Krankenkasse."),
    (["PRAEMIE", "HELFEN"], "Es gibt Hilfe bei der Prämie."),
]


def main() -> None:
    service = SignService.from_settings()
    glosses = [g for p, _ in PHRASES for g in p]
    used: list[dict] = []
    frames, aspect, missing = build_clip(service, glosses, used=used)
    if missing:
        sys.exit(f"no sample for {missing}: run `uv run sign-api import-signsuisse` in sign-language/backend")
    i = 0
    for gl, sentence in PHRASES:  # each sign also carries its phrase, for the subtitle
        for _ in gl:
            used[i]["phrase"] = sentence
            i += 1
    out = HERE / "clip.json"
    out.write_text(json.dumps({"fps": 1000 / FRAME_MS, "aspect": aspect, "signs": used,
                               "frames": [f.model_dump(exclude_none=True) for f in frames]},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(used)} signs, {len(frames)} frames ({len(frames) * FRAME_MS / 1000:.1f} s) -> {out}")


if __name__ == "__main__":
    main()
