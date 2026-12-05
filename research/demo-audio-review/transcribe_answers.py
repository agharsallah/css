# /// script
# requires-python = ">=3.11"
# dependencies = ["huggingface_hub>=1.0"]
# ///
"""Does the avatar say what it should? Every cached answer the demo plays (avatar/cache/*.json: evals50 answers
and the greetings) is transcribed with Whisper large-v3 (Hugging Face Inference, billed to the logged-in account)
and compared word by word with its text. Words the voice skips, mangles or reads oddly (abbreviations, amounts,
"1.", "z. B.") show up as differences.

    uv run research/demo-audio-review/transcribe_answers.py      -> research/demo-audio-review/answers.json
"""
import base64
import hashlib
import io
import json
import sys
import wave
from pathlib import Path

from huggingface_hub import InferenceClient

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "avatar"))
from server import CACHE, MODEL, VOICES, load_cases  # noqa: E402

GREETING = {
    "f": "Grüezi! Ich bin die digitale Assistentin der CSS. Ich erkläre Ihnen Franchise, Selbstbehalt und Prämien. "
         "Wie kann ich Ihnen helfen?",
    "m": "Grüezi! Ich bin der digitale Assistent der CSS. Ich erkläre Ihnen Franchise, Selbstbehalt und Prämien. "
         "Wie kann ich Ihnen helfen?",
}
VOICE_NAME = {("de", "f"): "Heidi", ("de", "m"): "Thomas", ("fr", "f"): "Nathalie", ("fr", "m"): "Thierry"}


def items():
    for c in load_cases():
        for g in ("f", "m"):
            yield c["id"], c["lang"], g, c["answer"]
    for g, text in GREETING.items():
        yield "GREETING", "de", g, text


def wav_bytes(cached: dict) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(cached["sampleRate"])
        w.writeframes(base64.b64decode(cached["audio"]))
    return buf.getvalue()


def main():
    client = InferenceClient(provider="hf-inference")
    out = []
    for cid, lang, g, text in items():
        key = hashlib.sha256(f"{MODEL}|{VOICES[(lang, g)]}|{text}".encode()).hexdigest()[:24]
        path = CACHE / f"{key}.json"
        if not path.exists():
            continue
        cached = json.loads(path.read_text(encoding="utf-8"))
        r = client.automatic_speech_recognition(wav_bytes(cached), model="openai/whisper-large-v3",
                                                extra_body={"generate_kwargs": {"language": lang, "task": "transcribe"}})
        out.append({"id": cid, "lang": lang, "voice": VOICE_NAME[(lang, g)], "gender": g, "key": key,
                    "text": text, "heard": r.text.strip()})
        print(cid, g, "ok", flush=True)
    (HERE / "answers.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(out), "answers transcribed")


if __name__ == "__main__":
    main()
