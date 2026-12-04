"""Shared helpers: .env loading, paths, the dataset, and text normalization for scoring.

Keys come from the shell first, then from .env next to this file:
    ELEVENLABS_API_KEY   text-to-speech, voice search, Scribe speech-to-text
    HF_API_KEY           Whisper on Hugging Face serverless
    LLM_BASE_URL, LLM_API_KEY, LLM_NAME   Apertus via the Keera gateway (correct.py)
"""

import hashlib
import json
import os
import re
import subprocess
import unicodedata
from pathlib import Path

ROOT = Path(__file__).parent
AUDIO = ROOT / "audio"
RUNS = ROOT / "runs"
REAL_DATA = ROOT.parent / "input-data" / "data"
REAL_REFS = ROOT.parent / "testing-stt" / "references.json"

_ENV = ROOT / ".env"
if _ENV.exists():
    for line in _ENV.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("'\""))
if os.environ.get("HF_API_KEY"):
    os.environ.setdefault("HF_TOKEN", os.environ["HF_API_KEY"])

ELEVEN_API = "https://api.elevenlabs.io/v1"


def need(var: str) -> str:
    val = os.environ.get(var)
    if not val:
        raise SystemExit(f"{var} is not set. Put it in {_ENV} or in your environment.")
    return val


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_dataset() -> list[dict]:
    """One item per (dialect, question) from dataset.json, e.g. id 'bern_04'.
    Each has id, dialect, lang, question, theme, reference, tts_text, key_terms."""
    data = read_json(ROOT / "dataset.json")
    items = []
    for dialect, lang in data["dialects"].items():
        for qid, q in data["questions"].items():
            items.append({"id": f"{dialect}_{qid}", "dialect": dialect, "lang": lang, "question": qid,
                          "theme": q["theme"], "reference": q[lang]["reference"], "key_terms": q[lang]["key_terms"],
                          "tts_text": q["tts"][dialect]})
    return items


GENDERS = ("m", "f")


def load_clips() -> list[dict]:
    """Every synthetic clip: each dataset item twice, male (<id>_m) and female (<id>_f).
    A clip keeps the item's fields; 'id' is the clip id, 'item_id' the question id."""
    return [{**item, "id": f"{item['id']}_{g}", "item_id": item["id"], "gender": g}
            for item in load_dataset() for g in GENDERS]


def load_real() -> list[dict]:
    """The 10 real test clips, in the same shape as synthetic items (reference = Standard German / French)."""
    refs = read_json(REAL_REFS)
    out = []
    for cid, r in refs.items():
        if cid.startswith("_"):
            continue
        out.append({"id": cid, "dialect": r["dialect"].lower(), "lang": r["lang"], "reference": r["text"],
                    "key_terms": r["key_terms"], "audio": REAL_DATA / f"{cid}.wav", "source": "real"})
    return out


def audio_path(item_id: str) -> Path:
    return AUDIO / f"{item_id}.wav"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def norm(s: str) -> str:
    """Same normalization as testing-stt/evaluate.py, so scores are comparable."""
    s = unicodedata.normalize("NFC", s).lower().replace("ß", "ss")
    s = re.sub(r"(?<=\d)['’ .](?=\d{3}\b)", "", s)  # 1’000 / 1'000 / 1 000 / 1.000 -> 1000
    s = re.sub(r"[^\w\s-]", " ", s).replace("-", " ")
    return re.sub(r"\s+", " ", s).strip()


# "acht Jahre" and "8 Jahre" are both right. Only small numbers, and never "ein/eine/un/une", which are articles.
_NUMBER_WORDS = {
    **dict(zip("null zwei drei vier fünf sechs sieben acht neun zehn elf zwölf".split(),
               ["0", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"])),
    **dict(zip("zéro deux trois quatre cinq six sept huit neuf dix onze douze".split(),
               ["0", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"])),
}


def numbers(s: str) -> list[str]:
    """Every number in a text after normalization, e.g. ['300', '1000']."""
    return re.findall(r"\d+", " ".join(_NUMBER_WORDS.get(w, w) for w in norm(s).split()))
