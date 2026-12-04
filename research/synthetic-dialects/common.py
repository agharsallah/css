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


# Two datasets:
#   questions  dataset.json: 10 questions written for this module, asked in 5 varieties  -> audio/
#   evals50    evals50.json: 50 cases picked from the team's eval set (../../evals/cases) -> audio/evals50/
DATASETS = ("questions", "evals50")
EVALS_CASES = ROOT.parent.parent / "evals" / "cases"

# Eval-set language code -> voice group in voices.json
VARIETY_GROUP = {
    "gsw-BS": "basel", "gsw-BE": "bern", "gsw-VS": "wallis", "gsw-LU": "innerschweiz", "gsw-ZH": "zuerich",
    "gsw-SG": "ostschweiz", "gsw-AG": "aargau", "gsw-GR": "graubuenden",
    "de-CH": "hochdeutsch", "fr-CH": "romandie", "it-CH": "ticino", "en": "english",
}

# Words the bot needs to hear right. Used as key terms when a dataset gives none.
GLOSSARY = [
    "franchise", "selbstbehalt", "prämie", "prämien", "grundversicherung", "zusatzversicherung", "krankenkasse",
    "versicherung", "rechnung", "leistungsabrechnung", "spital", "hausarztmodell", "telmed", "generikum",
    "prämienverbilligung", "unfallversicherung", "versichertenkarte", "ahv", "taggeld", "spitex", "physiotherapie",
    "psychotherapie", "notfall", "quote-part", "assurance", "facture", "hôpital", "franchigia", "aliquota",
    "cassa malati", "fattura", "premio", "ambulanza", "deductible", "insurance", "bill",
]


def audio_dir(data: str = "questions") -> Path:
    return AUDIO if data == "questions" else AUDIO / data


def dataset_file(data: str = "questions") -> Path:
    return ROOT / ("dataset.json" if data == "questions" else f"{data}.json")


def _load_questions() -> list[dict]:
    data = read_json(ROOT / "dataset.json")
    items = []
    for dialect, lang in data["dialects"].items():
        for qid, q in data["questions"].items():
            items.append({"id": f"{dialect}_{qid}", "dialect": dialect, "lang": lang, "question": qid,
                          "theme": q["theme"], "reference": q[lang]["reference"], "key_terms": q[lang]["key_terms"],
                          "tts_text": q["tts"][dialect]})
    return items


def _load_evals50() -> list[dict]:
    cases = {}
    for f in sorted(EVALS_CASES.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                c = json.loads(line)
                cases[c["id"]] = c
    items = []
    for pick in read_json(ROOT / "evals50.json")["cases"]:
        c = cases.get(pick["id"])
        if c is None:
            raise SystemExit(f"evals50.json lists {pick['id']}, which is not in {EVALS_CASES}.")
        turn = c["turns"][0]
        reference = turn.get("std_de") or turn["user"]  # Swiss German is scored against Standard German
        variety = pick.get("as", c["lang"])  # a case from another dialect can be re-voiced: "as" + "tts"
        group = VARIETY_GROUP[variety]
        # The dialect goes first in the id, so every file says which dialect it is: basel_A-016_f.wav
        items.append({"id": f"{group}_{c['id']}", "case_id": c["id"], "dialect": group, "variety": variety,
                      "lang": variety.split("-")[0].replace("gsw", "de"), "theme": f"{c['id']}: {pick['why']}",
                      "behaviour": turn["behaviour"], "reference": reference, "tts_text": pick.get("tts", turn["user"]),
                      "key_terms": [g for g in GLOSSARY if f" {g} " in f" {norm(reference)} "] + numbers(reference)})
    return items


def load_dataset(data: str = "questions") -> list[dict]:
    """One item per spoken question. Each has id, dialect (voice group), lang (de/fr/it/en), theme,
    reference (what a good transcript says), tts_text (what the voice reads), key_terms."""
    if data not in DATASETS:
        raise SystemExit(f"Unknown dataset {data!r}; use one of {DATASETS}.")
    return _load_questions() if data == "questions" else _load_evals50()


GENDERS = ("m", "f")


def load_clips(data: str = "questions") -> list[dict]:
    """Every synthetic clip: each dataset item twice, male (<id>_m) and female (<id>_f).
    A clip keeps the item's fields; 'id' is the clip id, 'item_id' the question id."""
    return [{**item, "id": f"{item['id']}_{g}", "item_id": item["id"], "gender": g}
            for item in load_dataset(data) for g in GENDERS]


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


def audio_path(clip_id: str, data: str = "questions") -> Path:
    return audio_dir(data) / f"{clip_id}.wav"


TARGET_DBFS = -20.0  # speech level every clip is brought to; some voices (Lea) come out 15-20 dB quieter
PEAK_MAX_DBFS = -1.0


def normalize_wav(path: Path, target: float = TARGET_DBFS) -> float:
    """Bring the speech in a 16-bit mono WAV to `target` dBFS (RMS over voiced 20 ms frames, so pauses do not
    count), never letting a peak go above -1 dBFS. Rewrites the file in place; returns the gain in dB."""
    import math
    import wave
    from array import array

    with wave.open(str(path)) as w:
        params, pcm = w.getparams(), array("h", w.readframes(w.getnframes()))
    n = params.framerate // 50
    floor = (32768 * 10 ** (-50 / 20)) ** 2
    energies = [e for e in (sum(x * x for x in pcm[i:i + n]) / n for i in range(0, len(pcm) - n, n)) if e > floor]
    if not energies:
        return 0.0
    level = 10 * math.log10(sum(energies) / len(energies) / 32768 ** 2)
    peak = 20 * math.log10(max(1, max(abs(x) for x in pcm)) / 32768)
    gain = min(target - level, PEAK_MAX_DBFS - peak)
    if abs(gain) < 0.1:
        return 0.0
    f = 10 ** (gain / 20)
    out = array("h", (max(-32768, min(32767, round(x * f))) for x in pcm))
    with wave.open(str(path), "wb") as w:
        w.setparams(params)
        w.writeframes(out.tobytes())
    return round(gain, 1)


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
    s = re.sub(r"(?<=\d)['’ .,](?=\d{3}\b)", "", s)  # 1’000 / 1'000 / 1 000 / 1.000 / 1,000 (English) -> 1000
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
