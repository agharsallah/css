"""Local server for the avatar prototype. Standard library only.

    python server.py            # then open http://127.0.0.1:8030

Serves:
    /                      the web page (web/)
    /node_modules/...      three.js and TalkingHead, so nothing loads from a CDN (sovereign setup)
    /clips/<file>.wav      the synthetic Swiss German / French questions (research/synthetic-dialects/audio/evals50)
    GET  /api/cases        the evals50 cases: question, dialect, behaviour, reference answer, clip names
    POST /api/tts          {"text", "lang", "gender"} -> 16-bit PCM at 22050 Hz + word timings for lip sync

The ElevenLabs key (ELEVENLABS_API_KEY) stays on this machine: the browser never sees it.
Answers are cached in cache/, so replaying a case costs no credit.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent
REPO = ROOT.parent
WEB = ROOT / "web"
CACHE = ROOT / "cache"
CLIPS = REPO / "research" / "synthetic-dialects" / "audio" / "evals50"
PICKS = REPO / "research" / "synthetic-dialects" / "evals50.json"
CASES = REPO / "evals" / "cases"
AVATAR = WEB / "avatars" / "mpfb.glb"

MODEL = os.environ.get("AVATAR_TTS_MODEL", "eleven_v4")
SAMPLE_RATE = 22050  # TalkingHead's default pcmSampleRate
# The bot answers in Standard German or French with a light Swiss accent (voices from synthetic-dialects/voices.json).
VOICES = {
    ("de", "f"): "kMdYHZK2wkocJnpZxE08",  # Heidi - Unique and Clear, slight Swiss accent
    ("de", "m"): "TkdZIL3wb66JqM3JPjal",  # Thomas - Credible Swiss Business Narrator
    ("fr", "f"): "liiuwXIkU9JRzMLLqlt9",  # Nathalie - Swiss French
    ("fr", "m"): "7APv1upCOoKr8fIMQr3L",  # Thierry - Swiss French
}


def load_cases() -> list[dict]:
    """The evals50 cases with what the avatar needs: the question, its clip names and the answer to speak."""
    by_id = {}
    for f in sorted(CASES.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                c = json.loads(line)
                by_id[c["id"]] = c
    groups = {"gsw-BS": "basel", "gsw-BE": "bern", "gsw-VS": "wallis", "gsw-LU": "innerschweiz", "fr-CH": "romandie"}
    out = []
    for pick in json.loads(PICKS.read_text(encoding="utf-8"))["cases"]:
        c = by_id[pick["id"]]
        turn = c["turns"][0]
        variety = pick.get("as", c["lang"])
        dialect = groups.get(variety, variety)
        answer = turn.get("reference", "")
        # "Quelle: BAG." is shown on screen, not spoken
        m = re.search(r"\s*(Quelle|Quellen|Source|Sources)\s*:\s*(.+?)\.?\s*$", answer)
        source = m.group(2) if m else None
        spoken = answer[:m.start()].strip() if m else answer
        out.append({
            "id": c["id"], "dialect": dialect, "lang": "fr" if variety.startswith("fr") else "de",
            "behaviour": turn["behaviour"], "why": pick["why"],
            "question": pick.get("tts", turn["user"]), "question_std": turn.get("std_de"),
            "answer": spoken, "source": source,
            "clips": {g: f"/clips/{dialect}_{c['id']}_{g}.wav" for g in ("m", "f")
                      if (CLIPS / f"{dialect}_{c['id']}_{g}.wav").exists()},
        })
    return out


def words_from_alignment(al: dict) -> dict:
    """ElevenLabs character timings -> TalkingHead word timings (ms), plus each word's letter start times (ms),
    which web/lipsync.js uses to time the mouth shapes inside a word."""
    words, wtimes, wdurations, wchars = [], [], [], []
    cur, start, end, times = "", None, None, []

    def flush():
        words.append(cur); wtimes.append(round(start * 1000)); wdurations.append(round((end - start) * 1000))
        wchars.append([round(t * 1000) for t in times])

    for ch, s, e in zip(al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]):
        if ch.isspace():
            if cur:
                flush()
            cur, start, times = "", None, []
            continue
        if start is None:
            start = s
        cur += ch
        times.append(s)
        end = e
    if cur:
        flush()
    return {"words": words, "wtimes": wtimes, "wdurations": wdurations, "wchars": wchars}


def tts(text: str, lang: str, gender: str) -> dict:
    voice = VOICES[(lang, gender)]
    key = hashlib.sha256(f"{MODEL}|{voice}|{text}".encode()).hexdigest()[:24]
    out = speech(key, voice, text)
    # Video mode: a photoreal video of this answer, rendered in advance (research/longcat-avatar), named by the key
    if (WEB / "videos" / f"{key}.mp4").exists():
        out["video"] = f"/videos/{key}.mp4"
    return out


def speech(key: str, voice: str, text: str) -> dict:
    cached = CACHE / f"{key}.json"
    if cached.exists():
        out = json.loads(cached.read_text(encoding="utf-8"))
        if "a2f" not in out and bake_a2f(cached):
            out = json.loads(cached.read_text(encoding="utf-8"))
        return out
    api_key = os.environ.get("ELEVENLABS_API_KEY")
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY is not set")
    body = json.dumps({"text": text, "model_id": MODEL,
                       "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}).encode()
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps?output_format=pcm_{SAMPLE_RATE}",
        data=body, headers={"xi-api-key": api_key, "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.loads(r.read())
    al = data.get("normalized_alignment") or data["alignment"]
    out = {"audio": data["audio_base64"], "sampleRate": SAMPLE_RATE, **words_from_alignment(al)}
    CACHE.mkdir(exist_ok=True)
    cached.write_text(json.dumps(out), encoding="utf-8")
    if bake_a2f(cached):
        out = json.loads(cached.read_text(encoding="utf-8"))
    return out


def bake_a2f(path: Path) -> bool:
    """Add the Audio2Face mouth animation to a cached answer (a2f/bake.py, its own uv environment).
    Optional: without it (no uv, no model), the page falls back to the letter-based lip sync."""
    a2f = ROOT.resolve() / "a2f"
    try:
        r = subprocess.run(["uv", "run", "--project", str(a2f), "python", str(a2f / "bake.py"), str(path.resolve())],
                           cwd=a2f, capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"a2f: {e}")
        return False
    if r.returncode:
        print(f"a2f failed: {r.stderr.strip()[-500:]}")
    return r.returncode == 0


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(WEB), **kw)

    def log_message(self, fmt, *args):  # quieter: only errors
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def translate_path(self, path):
        clean = path.split("?", 1)[0]
        if clean.startswith("/node_modules/"):
            return str(_inside(ROOT, clean.lstrip("/")))
        if clean.startswith("/clips/"):
            return str(_inside(CLIPS, clean[len("/clips/"):]))
        return super().translate_path(path)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def guess_type(self, path):
        return "text/javascript" if str(path).endswith(".mjs") else super().guess_type(path)

    def _json(self, status: int, obj) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/cases"):
            return self._json(200, load_cases())
        return super().do_GET()

    def do_POST(self):
        if not self.path.startswith("/api/tts"):
            return self._json(404, {"error": "not found"})
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            lang = "fr" if req.get("lang") == "fr" else "de"
            gender = "m" if req.get("gender") == "m" else "f"
            text = str(req["text"])[:1500]
            return self._json(200, tts(text, lang, gender))
        except urllib.error.HTTPError as e:
            return self._json(502, {"error": f"ElevenLabs {e.code}: {e.read()[:300].decode(errors='replace')}"})
        except Exception as e:  # noqa: BLE001 - shown in the page, never the key
            return self._json(500, {"error": f"{type(e).__name__}: {e}"})


def _inside(base: Path, rel: str) -> Path:
    """base/rel, refusing `..` that leaves base. Checked on the normalised path, not the resolved one: pnpm links
    node_modules/* into the workspace store (../node_modules/.pnpm), and those links must still be served."""
    root = base.absolute()
    p = Path(os.path.normpath(root / rel))
    if root not in p.parents and p != root:
        return base / "__forbidden__"
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8030)
    args = ap.parse_args()
    if not AVATAR.exists():
        print(f"Avatar model missing: {AVATAR}. See README.md (Setup) for the download command.")
    if not (ROOT / "node_modules" / "@met4citizen" / "talkinghead").exists():
        print("TalkingHead missing: run  npm install  in this folder first.")
    print(f"open http://127.0.0.1:{args.port}")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
