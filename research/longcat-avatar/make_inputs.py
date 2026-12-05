"""Write the cached A-038 answer (woman's voice) as inputs/a038.wav for the LongCat test. Standard library only.

    python research/longcat-avatar/make_inputs.py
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

TEXT = ("Nein, das stimmt nicht. Die Franchise und der Selbstbehalt sind gesetzlich vorgeschrieben. Rechnungen, die Sie "
        "nicht bezahlen, werden gemahnt und können zu Betreibung führen; offene Beträge verhindern auch einen "
        "Kassenwechsel. Wenn Sie Mühe haben zu zahlen, sprechen Sie früh mit Ihrer Kasse über eine Lösung und fragen "
        "Sie beim Kanton nach Prämienverbilligung.")

key = hashlib.sha256(f"{MODEL}|{VOICES[('de', 'f')]}|{TEXT}".encode()).hexdigest()[:24]
cached = json.loads((AVATAR / "cache" / f"{key}.json").read_text(encoding="utf-8"))
pcm = base64.b64decode(cached["audio"])
out = HERE / "inputs" / "a038.wav"
with wave.open(str(out), "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(cached["sampleRate"])
    w.writeframes(pcm)
print(out, f"{len(pcm) / 2 / cached['sampleRate']:.1f} s")
