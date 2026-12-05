"""ElevenLabs Scribe as Speech-in's Swiss German engine, and its WER on the CSS clips.

    python src/server.py                              # Speech-in uses Scribe for every language (the default)
    STT_BACKEND=scribe-only python src/server.py      # ... and for language ID too: no local model at all
    STT_BACKEND=whisper python src/server.py          # ... or whisper-large-v3 (open weights, local)
    python src/scribe_client.py eval                  # WER of Scribe on data/*.wav -> results/scribe_css.json

Key: ELEVENLABS_API_KEY (environment or detection-transcription/.env, which is gitignored). Model: SCRIBE_MODEL
(default scribe_v1).

Like the Nemotron client, it only replaces the transcription: whisper keeps language ID and dialect ID, and takes
over when Scribe fails. With STT_BACKEND=scribe-only, Scribe's own language ID (language_code, language_probability)
replaces whisper's too, and nothing takes over when Scribe fails (Speech-in answers 503). Scribe gives a log-probability and timestamps per word, so the step-5 highlighting
(uncertain words) and click-to-play work as with whisper.

Data: the audio goes to ElevenLabs (a US company). Use it with synthetic or consented test audio only, and say so
in the report (challenge rule: document what is sent to external services).
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.elevenlabs.io/v1/speech-to-text"
NAME = "elevenlabs/" + os.environ.get("SCRIBE_MODEL", "scribe_v1")
LANGUAGES = {"de": "deu", "fr": "fra", "it": "ita", "en": "eng"}  # Scribe's ISO 639-3 codes
FROM_SCRIBE = {v: k for k, v in LANGUAGES.items()}
# Swiss German heard as a nearby Germanic language (the same fold as whisper's language ID), in Scribe's codes.
GERMANIC_639_3 = {"ltz", "nld", "afr", "yid", "nno", "nob", "nor", "dan"}


def api_key() -> str | None:
    """ELEVENLABS_API_KEY from the environment, else from detection-transcription/.env."""
    if os.environ.get("ELEVENLABS_API_KEY"):
        return os.environ["ELEVENLABS_API_KEY"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("ELEVENLABS_API_KEY="):
                return line.split("=", 1)[1].strip().strip("'\"") or None
    return None


def wav_bytes(audio: np.ndarray, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def multipart(fields: dict[str, str], file_bytes: bytes, filename: str) -> tuple[bytes, str]:
    """A multipart/form-data body with the standard library only (no requests/httpx in this module)."""
    boundary = uuid.uuid4().hex
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in
             fields.items()]
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                 f"Content-Type: audio/wav\r\n\r\n".encode() + file_bytes + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def parse(out: dict) -> tuple[str, float, list[dict]]:
    """Scribe's answer -> (text, clip confidence, words) in Speech-in's shape: word, p, start, end."""
    words, lps = [], []
    for w in out.get("words", []):
        if w.get("type") != "word" or not w.get("text", "").strip():
            continue  # spacing and audio events
        lp = w.get("logprob")
        if lp is not None:
            lps.append(lp)
        words.append({"word": w["text"].strip(), "p": round(math.exp(lp), 3) if lp is not None else 1.0,
                      "start": round(float(w.get("start", 0)), 2), "end": round(float(w.get("end", 0)), 2)})
    confidence = math.exp(sum(lps) / len(lps)) if lps else 0.0
    return out.get("text", "").strip(), confidence, words


def speech_in_language(code: str | None, probability: float | None, supported: set[str],
                       germanic: set[str]) -> tuple[str, float]:
    """Scribe's detected language -> (Speech-in language, confidence).

    deu/fra/ita/eng map to de/fr/it/en; Swiss German ("gsw", which config/locales.yaml knows as Swiss German, region
    unknown) and Germanic look-alikes (lb, nl, ...: `germanic`, whisper's fold) count as German. A language the bot
    does not serve keeps confidence 0, so the transcript is always confirmed by the user.
    """
    from css_config import locales

    c = (code or "").strip().lower()
    prob = float(probability or 0.0)
    lang = FROM_SCRIBE.get(c) or (c if c in supported else None)
    if lang is None and c and locales.resolve(c) == locales.unknown_dialect():
        lang = locales.get(locales.unknown_dialect()).language
    if lang is None and (c in GERMANIC_639_3 or c in germanic):
        lang = "de"
    if lang in supported:
        return lang, prob
    return "de", 0.0


class ScribeClient:
    def __init__(self, key: str, model: str | None = None, timeout: float = 60):
        self.key, self.timeout = key, timeout
        self.model = model or os.environ.get("SCRIBE_MODEL", "scribe_v1")

    def _post(self, data: bytes, lang: str | None, filename: str = "audio.wav") -> dict:
        fields = {"model_id": self.model, "tag_audio_events": "false"}
        if lang:
            fields["language_code"] = LANGUAGES.get(lang, lang)
        body, content_type = multipart(fields, data, filename)
        req = urllib.request.Request(API, body, {"xi-api-key": self.key, "Content-Type": content_type})
        for attempt in range(3):  # a 429 or 5xx is worth another try; anything else is not
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as exc:
                if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                    detail = exc.read()[:300].decode(errors="replace")
                    raise RuntimeError(f"Scribe {exc.code}: {detail}") from None
                time.sleep(2 ** attempt)
        raise RuntimeError("unreachable")

    def transcribe(self, audio: np.ndarray, lang: str = "de") -> tuple[str, float, list[dict]]:
        """Same shape as SpeechIn.transcribe: (text, confidence, words with probability p)."""
        return parse(self._post(wav_bytes(audio), lang))

    def transcribe_detect(self, audio: np.ndarray, lang: str | None = None
                          ) -> tuple[str, float, list[dict], str | None, float]:
        """transcribe() plus Scribe's language ID: (text, confidence, words, language_code, language_probability).
        Without `lang`, Scribe detects the language itself."""
        out = self._post(wav_bytes(audio), lang)
        return (*parse(out), out.get("language_code"), float(out.get("language_probability") or 0.0))

    def transcribe_file(self, path: Path, lang: str | None) -> dict:
        return self._post(path.read_bytes(), lang, path.name)


# ---------- WER on the CSS clips, scored exactly like whisper and Nemotron ----------


def evaluate(args) -> None:
    import jiwer

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from speech_in import DATA, load_references, normalize  # same references and normalisation as the others

    key = api_key()
    if not key:
        sys.exit("ELEVENLABS_API_KEY missing (environment or detection-transcription/.env)")
    client = ScribeClient(key, args.model)
    refs = load_references()
    rows = []
    for wav in sorted(DATA.glob("*.wav")):
        ref = refs[int(wav.name[:2])]
        out = client.transcribe_file(wav, ref["lang"] if args.give_language else None)
        text = out.get("text", "").strip()
        m = jiwer.process_words(normalize(ref["ref"], ref["lang"]), normalize(text, ref["lang"]))
        rows.append({"file": wav.name, "lang": ref["lang"], "detected_lang": out.get("language_code"),
                     "text": text, "wer": m.wer, "n_e": m.substitutions + m.deletions + m.insertions,
                     "n_n": m.hits + m.substitutions + m.deletions})
        print(f"{wav.name:28s} WER={m.wer:6.1%}  ({out.get('language_code')})\n    {text}", flush=True)

    def wer(sel):
        n = sum(r["n_n"] for r in sel)
        return sum(r["n_e"] for r in sel) / n if n else None

    de = [r for r in rows if r["lang"] == "de"]
    by_dialect: dict[str, list] = {}
    for r in de:
        by_dialect.setdefault(r["file"].split("_")[1], []).append(r)
    summary = {"model": f"elevenlabs/{client.model}", "language_given": args.give_language,
               "css_de_wer": wer(de), "css_fr_wer": wer([r for r in rows if r["lang"] == "fr"]),
               "css_all_wer": wer(rows), "de_wer_by_dialect": {d: wer(rs) for d, rs in sorted(by_dialect.items())}}
    print(json.dumps(summary, indent=2))
    out_file = ROOT / "results" / "scribe_css.json"
    out_file.write_text(json.dumps({**summary, "files": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out_file}")


def main() -> None:
    p = argparse.ArgumentParser(description="ElevenLabs Scribe for Speech-in")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("eval", help="WER on data/*.wav (sends the clips to ElevenLabs)")
    e.add_argument("--model", default=None, help="scribe_v1 (default) or another Scribe model")
    e.add_argument("--no-language", dest="give_language", action="store_false",
                   help="let Scribe detect the language instead of giving it (as whisper's language ID would)")
    args = p.parse_args()
    if args.cmd == "eval":
        evaluate(args)


if __name__ == "__main__":
    main()
