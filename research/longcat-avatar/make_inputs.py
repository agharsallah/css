"""Write a cached answer as a WAV for LongCat, and print its answer key (the video's name in avatar/web/videos/).
Standard library only.

    python research/longcat-avatar/make_inputs.py [f|m] [a038|greeting]

    a038:      inputs/a038.wav (woman, Heidi) or inputs/a038_m.wav (man, Thomas)
    greeting:  inputs/greeting_f.wav / inputs/greeting_m.wav (the "Begrüssen" button, avatar/web/characters.js)
"""
import base64
import hashlib
import json
import sys
import wave
from pathlib import Path

HERE = Path(__file__).parent
AVATAR = HERE.parents[1] / "avatar"
sys.path.insert(0, str(AVATAR))
from server import MODEL, VOICES  # noqa: E402  (same cache key as the avatar server)

A038 = ("Nein, das stimmt nicht. Die Franchise und der Selbstbehalt sind gesetzlich vorgeschrieben. Rechnungen, die Sie "
        "nicht bezahlen, werden gemahnt und können zu Betreibung führen; offene Beträge verhindern auch einen "
        "Kassenwechsel. Wenn Sie Mühe haben zu zahlen, sprechen Sie früh mit Ihrer Kasse über eine Lösung und fragen "
        "Sie beim Kanton nach Prämienverbilligung.")
GREETING = {
    "f": "Grüezi! Ich bin die digitale Assistentin der CSS. Ich erkläre Ihnen Franchise, Selbstbehalt und Prämien. "
         "Wie kann ich Ihnen helfen?",
    "m": "Grüezi! Ich bin der digitale Assistent der CSS. Ich erkläre Ihnen Franchise, Selbstbehalt und Prämien. "
         "Wie kann ich Ihnen helfen?",
}

gender = sys.argv[1] if len(sys.argv) > 1 else "f"
what = sys.argv[2] if len(sys.argv) > 2 else "a038"
if what == "greeting":
    text, name = GREETING[gender], f"greeting_{gender}.wav"
else:
    text, name = A038, "a038.wav" if gender == "f" else f"a038_{gender}.wav"
key = hashlib.sha256(f"{MODEL}|{VOICES[('de', gender)]}|{text}".encode()).hexdigest()[:24]
cached = json.loads((AVATAR / "cache" / f"{key}.json").read_text(encoding="utf-8"))
pcm = base64.b64decode(cached["audio"])
out = HERE / "inputs" / name
print("answer key", key)
with wave.open(str(out), "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(cached["sampleRate"])
    w.writeframes(pcm)
print(out, f"{len(pcm) / 2 / cached['sampleRate']:.1f} s")
