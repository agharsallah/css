"""Team recording tool for fine-tuning data (served by server.py at /record).

A speaker gives a pseudonym, picks their dialect and consents. They then read the sentences in
finetune/sentences_de.txt in their dialect. Each take is saved as 16 kHz mono wav under
recordings/<dialect>/<speaker>/<sentence id>.wav and indexed in recordings/manifest.jsonl, which
finetune/manifest.py imports. recordings/ is git-ignored: team voices are never published.
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import wave
from collections import defaultdict
from pathlib import Path

import numpy as np
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse

sys.path.insert(0, str(Path(__file__).resolve().parent / "finetune"))
from manifest import Guard  # noqa: E402
from speech_in import ROOT, SAMPLE_RATE, load_audio  # noqa: E402

RECORDINGS = ROOT / "recordings"
INDEX = RECORDINGS / "manifest.jsonl"
SENTENCES_FILE = Path(__file__).resolve().parent / "finetune" / "sentences_de.txt"
STATIC = Path(__file__).resolve().parent / "static"
DIALECTS = {"BS": "Basel", "BE": "Bern", "VS": "Wallis", "IS": "Innerschweiz", "ZH": "Zürich",
            "AG": "Aargau", "OST": "Ostschweiz", "GR": "Graubünden"}
SPEAKER = re.compile(r"^[A-Za-z0-9_-]{2,32}$")
MAX_BYTES = 10 * 1024 * 1024
_lock = threading.Lock()
_guard = Guard()


def sentences() -> list[str]:
    lines = SENTENCES_FILE.read_text(encoding="utf-8").splitlines()
    return [s.strip() for s in lines if s.strip() and not s.startswith("#")]


def _index() -> list[dict]:
    if not INDEX.exists():
        return []
    return [json.loads(x) for x in INDEX.read_text(encoding="utf-8").splitlines() if x.strip()]


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


async def page(request: Request) -> FileResponse:
    return FileResponse(STATIC / "record.html")


async def list_sentences(request: Request) -> JSONResponse:
    speaker, dialect = request.query_params.get("speaker", ""), request.query_params.get("dialect", "")
    done = {r["sentence_id"] for r in _index() if r["speaker"] == speaker and r["dialect"] == dialect}
    return JSONResponse({"dialects": DIALECTS,
                         "sentences": [{"id": i, "text": t, "done": i in done} for i, t in enumerate(sentences())]})


async def stats(request: Request) -> JSONResponse:
    per = defaultdict(lambda: {"clips": 0, "seconds": 0.0, "speakers": set()})
    for r in _index():
        d = per[r["dialect"]]
        d["clips"] += 1
        d["seconds"] += r.get("duration_s", 0)
        d["speakers"].add(r["speaker"])
    return JSONResponse({k: {"clips": v["clips"], "minutes": round(v["seconds"] / 60, 1), "speakers": len(v["speakers"])}
                         for k, v in sorted(per.items())})


async def save(request: Request) -> JSONResponse:
    form = await request.form(max_part_size=MAX_BYTES)
    speaker, dialect = (form.get("speaker") or "").strip(), (form.get("dialect") or "").strip().upper()
    if form.get("consent") != "yes":
        return _error(400, "consent is required")
    if not SPEAKER.match(speaker):
        return _error(422, "speaker: 2-32 letters, digits, - or _ (use a pseudonym, not your full name)")
    if dialect not in DIALECTS:
        return _error(422, f"dialect must be one of {sorted(DIALECTS)}")
    try:
        sid = int(form.get("sentence_id"))
        text = sentences()[sid]
    except (TypeError, ValueError, IndexError):
        return _error(422, "unknown sentence_id")
    upload = form.get("audio")
    data = await upload.read() if hasattr(upload, "read") else b""
    if not data or len(data) > MAX_BYTES:
        return _error(400, "no audio or file too big")
    if not _guard.ok(None, text, data):
        return _error(422, "this sentence or audio overlaps the CSS test set and cannot be used for training")
    try:
        audio = await run_in_threadpool(load_audio, data)
    except Exception as exc:
        return _error(400, f"could not decode audio: {exc.__class__.__name__}")
    dur = len(audio) / SAMPLE_RATE
    if not 0.8 <= dur <= 30:
        return _error(422, f"take is {dur:.1f} s; keep it between 1 and 30 s")
    if float(np.abs(audio).max(initial=0)) < 0.01:
        return _error(422, "the take is silent; check the microphone")

    rel = Path(dialect) / speaker / f"{sid:03d}.wav"
    path = RECORDINGS / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm)
    entry = {"audio": rel.as_posix(), "text": text, "sentence_id": sid, "speaker": speaker, "dialect": dialect,
             "duration_s": round(dur, 2), "consent": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with _lock:
        rows = [r for r in _index() if r["audio"] != entry["audio"]]  # a re-take replaces the old one
        rows.append(entry)
        INDEX.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return JSONResponse({"saved": entry["audio"], "duration_s": entry["duration_s"]})
