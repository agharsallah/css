"""Client for the Nemotron Swiss German endpoint started by `python src/nemotron_job.py serve`.

Speech-in uses it for Swiss German by default (STT_DE_BACKEND=whisper turns it off). URL: NEMOTRON_URL, or the
one nemotron_job.py saved in work/nemotron.json. Requests carry your HF token (the jobs proxy
requires it). Word confidences come from the model's token log-probabilities, so the step-5
highlighting works as with whisper. There are no word timestamps, so click-to-play is off.
"""
from __future__ import annotations

import io
import json
import math
import os
import urllib.request
import wave
from pathlib import Path

import numpy as np

NAME = "Flurin17/nemotron-3.5-transcribe-swiss-german"
STATE = Path(__file__).resolve().parent.parent / "work" / "nemotron.json"


def endpoint_url() -> str | None:
    if os.environ.get("NEMOTRON_URL"):
        return os.environ["NEMOTRON_URL"].rstrip("/")
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8")).get("url")
    return None


class NemotronClient:
    def __init__(self, url: str, timeout: float = 60):
        from huggingface_hub import get_token

        self.url, self.timeout, self.token = url, timeout, get_token()

    def _post(self, audio: np.ndarray) -> dict:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        headers = {"Content-Type": "audio/wav"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.url + "/transcribe", buf.getvalue(), headers)
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())

    def transcribe(self, audio: np.ndarray) -> tuple[str, float, list[dict]]:
        """Same shape as SpeechIn.transcribe: (text, confidence, words with probability p)."""
        out = self._post(audio)
        words: list[dict] = []
        lps: list[float] = []
        for tok in out.get("tokens", []):
            piece, lp = tok["t"], tok["lp"]
            if lp is not None:
                lps.append(lp)
            if not piece.strip():
                if words:
                    words[-1]["closed"] = True
                continue
            if not words or piece[:1].isspace() or words[-1].get("closed"):
                words.append({"word": piece.strip(), "lps": [lp] if lp is not None else []})
            else:
                words[-1]["word"] += piece.strip()
                if lp is not None:
                    words[-1]["lps"].append(lp)
        words = [{"word": w["word"], "p": round(math.exp(min(w["lps"])), 3) if w["lps"] else 1.0,
                  "start": None, "end": None} for w in words]
        conf = math.exp(sum(lps) / len(lps)) if lps else 0.0
        return out.get("text", "").strip(), conf, words
