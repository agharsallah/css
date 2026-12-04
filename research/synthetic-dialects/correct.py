"""Accuracy lever 1: let Apertus clean up STT transcripts with an insurance glossary.

    uv run python correct.py --run runs/<ts>                  # every engine in the run
    uv run python correct.py --run runs/<ts> --engine scribe

Writes raw/<engine>+llm.json next to the original, so evaluate.py scores both side by side.
Uses the OpenAI-compatible Keera gateway: LLM_BASE_URL, LLM_API_KEY, LLM_NAME (default apertus-v1-5-70b).

The model may only fix misheard words and spelling. It must not invent or "repair" numbers: a wrong number
in a transcript should make the bot ask back, not silently become another number. evaluate.py checks that
numbers did not get worse.
"""

import argparse
import os
from pathlib import Path

import httpx

from common import load_clips, load_real, need, read_json, write_json

GLOSSARY = [
    "Franchise", "Selbstbehalt", "Prämie", "Grundversicherung", "Zusatzversicherung", "Arztrechnung",
    "Arztpraxis", "Leistungsabrechnung", "Versichertennummer", "Kalenderjahr", "CSS", "Krankenkasse",
    "franchise", "quote-part", "prime", "assurance de base", "facture", "numéro d'assuré",
]

SYSTEM = {
    "de": (
        "Du korrigierst automatische Transkripte von Anrufen bei einer Schweizer Krankenversicherung. "
        "Die Anrufer sprechen Schweizerdeutsch; das Transkript soll in Standarddeutsch sein. "
        "Korrigiere nur falsch erkannte Wörter, Fachbegriffe und Rechtschreibung. Fachbegriffe: "
        + ", ".join(GLOSSARY[:12]) + ". "
        "Ändere keine Zahlen und erfinde keine Inhalte. Wenn eine Zahl unplausibel wirkt, lass sie stehen. "
        "Antworte nur mit dem korrigierten Transkript, ohne Kommentar."
    ),
    "fr": (
        "Tu corriges des transcriptions automatiques d'appels à une assurance maladie suisse. "
        "Corrige seulement les mots mal reconnus, les termes techniques et l'orthographe. Termes: "
        + ", ".join(GLOSSARY[12:]) + ". "
        "Ne change aucun nombre et n'invente rien. Réponds uniquement avec la transcription corrigée."
    ),
}


def languages(run_dir: Path) -> dict:
    mpath = run_dir / "manifest.json"
    data = read_json(mpath).get("data", "questions") if mpath.exists() else "questions"
    return {c["id"]: c["lang"] for c in load_clips(data)} | {r["id"]: r["lang"] for r in load_real()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--engine", nargs="*", help="default: every engine in the run without +llm")
    ap.add_argument("--model", default=os.environ.get("LLM_NAME", "apertus-v1-5-70b"))
    args = ap.parse_args()

    run_dir = Path(args.run)
    base = need("LLM_BASE_URL").rstrip("/")
    client = httpx.Client(headers={"Authorization": f"Bearer {need('LLM_API_KEY')}"}, timeout=120)
    lang = languages(run_dir)
    files = [f for f in sorted((run_dir / "raw").glob("*.json")) if "+llm" not in f.stem]
    if args.engine:
        files = [f for f in files if f.stem in args.engine]
    for f in files:
        out = f.with_name(f"{f.stem}+llm.json")
        if out.exists():
            print(f"skip {out.name} (exists)")
            continue
        res = read_json(f)
        print(f"\n=== {f.stem} -> {out.name}")
        rows = {}
        for cid, row in res["clips"].items():
            if lang.get(cid) not in SYSTEM:  # Italian and English have no prompt yet: keep them as they are
                rows[cid] = row
                continue
            r = client.post(f"{base}/chat/completions", json={
                "model": args.model, "temperature": 0,
                "messages": [{"role": "system", "content": SYSTEM[lang[cid]]},
                             {"role": "user", "content": row["text"]}],
            })
            r.raise_for_status()
            fixed = r.json()["choices"][0]["message"]["content"].strip()
            rows[cid] = {**row, "text": fixed, "before": row["text"]}
            print(f"  {cid:24} {fixed[:100]}")
        write_json(out, {"engine": f"{res['engine']}+llm", "llm": args.model, "clips": rows})
    print(f"\nnext: uv run python evaluate.py --run {run_dir}")


if __name__ == "__main__":
    main()
