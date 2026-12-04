"""Accuracy lever 0: rewrite Swiss German as Standard German, after STT, without any model.

    uv run python dialect.py --run runs/<ts>                 # every engine in the run
    uv run python dialect.py --run runs/<ts> --engine scribe

STT engines like Scribe write Swiss German as it is spoken ("Ich ha e Rächnig vo 800 Franke übercho"),
while the bot and the references want Standard German ("Ich habe eine Rechnung von 800 Franken bekommen").
This maps dialect words to Standard German with a lexicon and a few spelling rules. It is deterministic,
free, instant, and runs offline, so it can sit in front of the LLM step (correct.py) or replace it.

Only German clips are touched; Standard German input passes through almost unchanged (evaluate.py shows
the 'hochdeutsch' group, so a rule that hurts Standard German shows up there).
It never changes numbers.

Writes raw/<engine>+dialect.json next to the original, so evaluate.py scores both side by side.
The lexicon is general Swiss German; it was tuned on the 'questions' set only, and evals50 is the held-out test.
"""

import argparse
import re
from pathlib import Path

from common import load_clips, load_real, read_json, write_json

# Phrases first (lowercase, matched on word boundaries).
PHRASES = {
    "bis wenn": "bis wann", "git's": "gibt es", "git’s": "gibt es", "gits": "gibt es", "isch es": "ist es",
    "wie viu": "wie viel", "wie vill": "wie viel", "wievill": "wie viel", "wieviu": "wie viel",
    "müemer": "müssen wir", "mümmer": "müssen wir", "chömmer": "können wir", "hämmer": "haben wir",
    "simmer": "sind wir", "hesch": "hast du", "chasch": "kannst du", "muesch": "musst du", "wotsch": "willst du",
    "bruuchi": "brauche ich", "bruchi": "brauche ich", "hani": "habe ich", "bini": "bin ich", "chani": "kann ich",
    "muessi": "muss ich", "mussi": "muss ich", "söui": "soll ich", "sölli": "soll ich", "zahli": "zahle ich",
    "ir": "in der", "uf de": "auf die", "für d": "für die",
}

WORDS = {
    # pronouns, articles, possessives
    "i": "ich", "ig": "ich", "d": "die", "dr": "der", "ds": "das", "s": "das", "e": "eine", "en": "einen",
    "em": "dem", "es": "es", "ne": "eine", "'ne": "eine", "as": "eine",
    "mi": "mein", "min": "mein", "mis": "mein", "mini": "meine", "minere": "meiner", "mire": "meiner", "mim": "meinem",
    "dini": "deine", "dis": "dein", "sini": "seine", "sis": "sein", "ihri": "ihre",
    "üses": "unser", "euses": "unser", "üse": "unser", "euse": "unser", "üsi": "unsere", "eusi": "unsere",
    "unseri": "unsere", "öich": "euch", "ech": "euch",
    # verbs: sein, haben, modals
    "isch": "ist", "ish": "ist", "sind": "sind", "gsi": "gewesen", "gsii": "gewesen",
    "ha": "habe", "han": "habe", "hä": "habe", "hann": "habe", "het": "hat", "hed": "hat", "hät": "hat", "hätt": "hat",
    "händ": "haben", "hend": "haben", "hän": "haben", "hei": "haben",
    "mues": "muss", "muess": "muss", "mueß": "muss", "mös": "muss", "müess": "muss", "mües": "muss", "müss": "muss",
    "müend": "müssen", "mönd": "müssen", "mien": "müssen",
    "cha": "kann", "chan": "kann", "chann": "kann", "chönd": "können", "chöi": "können", "chöne": "können",
    "chönnt": "könnte", "chönt": "könnte", "chönnti": "könnte",
    "wett": "möchte", "wetti": "möchte", "möcht": "möchte", "wott": "will", "wotti": "will",
    "söll": "soll", "söu": "soll", "sött": "sollte", "sötti": "sollte", "derf": "darf", "dörf": "darf",
    "bruche": "brauche", "bruuche": "brauche", "bruch": "brauche", "bruuch": "brauche", "bruucht": "braucht",
    "brucht": "braucht",
    # other verbs
    "übercho": "bekommen", "öbercho": "bekommen", "becho": "bekommen", "überchoo": "bekommen", "cho": "kommen",
    "chum": "komme", "chume": "komme", "chunt": "kommt", "chunnt": "kommt",
    "gang": "gehe", "gah": "gehen", "gaa": "gehen", "goh": "gehen", "go": "gehen", "gönd": "gehen", "gohne": "gehe",
    "zahle": "zahlen", "zahlu": "zahlen", "zaale": "zahlen", "zaat": "zahlt", "zaut": "zahlt", "zahlet": "zahlt",
    "schicke": "schicken", "schickä": "schicken", "mache": "machen", "macht": "macht", "frage": "fragen",
    "wächsle": "wechseln", "wechsle": "wechseln", "mälde": "melden", "melde": "melden", "ändere": "ändern",
    "kündige": "kündigen", "beantrage": "beantragen", "ireiche": "einreichen", "iireiche": "einreichen",
    "schaffe": "arbeite", "schaff": "arbeite", "warte": "warten", "wüsse": "wissen", "wisse": "wissen",
    "säge": "sagen", "verstah": "verstehen", "gseh": "gesehen", "ghört": "gehört", "gmacht": "gemacht",
    "gfragt": "gefragt", "gfrogt": "gefragt", "gschickt": "geschickt", "gmeldet": "gemeldet", "zügle": "umgezogen",
    "git": "gibt", "choschtet": "kostet", "koschtet": "kostet", "chostet": "kostet", "kostet": "kostet",
    "bedüütet": "bedeutet", "bedüetet": "bedeutet", "bedütet": "bedeutet", "verletzt": "verletzt",
    "studier": "studiere", "verdien": "verdiene",
    # adverbs, particles, prepositions
    "nöd": "nicht", "nüd": "nicht", "nid": "nicht", "ned": "nicht", "nit": "nicht", "nüt": "nichts", "nünt": "nichts",
    "öppis": "etwas", "öpis": "etwas", "eppis": "etwas", "öppe": "etwa", "öpe": "etwa", "eppe": "etwa",
    "au": "auch", "ou": "auch", "no": "noch", "nonig": "noch nicht", "scho": "schon", "schoo": "schon",
    "jetz": "jetzt", "itz": "jetzt", "iz": "jetzt", "etz": "jetzt", "denn": "dann", "dänn": "dann", "när": "dann",
    "wänn": "wenn", "wia": "wie", "wär": "wer", "weli": "welche", "welli": "welche", "weles": "welches",
    "welä": "welche", "wieso": "wieso",
    "uf": "auf", "uff": "auf", "vo": "von", "bim": "beim", "us": "aus", "dur": "durch", "zue": "zu", "bi": "bei",
    "näbe": "neben", "näbu": "neben", "zrugg": "zurück", "zrügg": "zurück", "dött": "dort", "döt": "dort",
    "det": "dort", "dert": "dort", "hüt": "heute", "morn": "morgen", "geschter": "gestern", "spöter": "später",
    "zersch": "zuerst", "zerscht": "zuerst", "zuerscht": "zuerst", "sälber": "selber", "säuber": "selber",
    "glich": "gleiche", "gliich": "gleiche", "vill": "viel", "vöu": "viel", "viu": "viel", "wöu": "viel",
    "nume": "nur", "immer": "immer", "fasch": "fast", "fascht": "fast", "mau": "mal", "mol": "mal", "moll": "mal",
    "u": "und", "oder": "oder", "drü": "drei", "zwöi": "zwei", "zwei": "zwei", "sächsi": "sechs", "sächs": "sechs",
    "nächscht": "nächste", "nächschte": "nächste", "näschte": "nächste", "nächsti": "nächste",
    "offe": "offen", "offu": "offen", "ungfähr": "ungefähr", "höchschtens": "höchstens",
    # nouns
    "johr": "Jahr", "joor": "Jahr", "johre": "Jahre", "chind": "Kind", "chinder": "Kinder",
    "chrankekasse": "Krankenkasse", "krankekasse": "Krankenkasse", "krankechasse": "Krankenkasse",
    "chrankechasse": "Krankenkasse", "chasse": "Kasse", "rächnig": "Rechnung", "rechnig": "Rechnung",
    "rächnung": "Rechnung", "rächnige": "Rechnungen", "rechnige": "Rechnungen",
    "franke": "Franken", "frangge": "Franken", "franku": "Franken", "franko": "Franken", "stutz": "Franken",
    "choste": "Kosten", "koschte": "Kosten", "koste": "Kosten", "köschte": "Kosten", "choschte": "Kosten",
    "koschto": "Kosten", "selbsthalt": "Selbstbehalt", "sälbsthalt": "Selbstbehalt", "sälbstbehalt": "Selbstbehalt",
    "dokter": "Arzt", "doktor": "Arzt", "wuche": "Woche", "wuchä": "Woche", "stund": "Stunden",
    "monet": "Monat", "moni": "Monat", "chnüü": "Knie", "chnü": "Knie", "mueter": "Mutter", "vatter": "Vater",
    "ätti": "Vater", "maa": "Mann", "adrässe": "Adresse", "gäld": "Geld", "gäud": "Geld",
    "unterlage": "Unterlagen", "onderlage": "Unterlagen", "leischtig": "Leistung", "meitschi": "Tochter",
    "meitli": "Tochter", "teilziit": "Teilzeit", "husarzt": "Hausarzt", "huasarzt": "Hausarzt",
    "hutarzt": "Hautarzt", "huatarzt": "Hautarzt", "husarztmodell": "Hausarztmodell",
    "huasarztmodell": "Hausarztmodell", "apothek": "Apotheke", "medikamänt": "Medikament",
    "versichertekarte": "Versichertenkarte", "versichertekarta": "Versichertenkarte", "usland": "Ausland",
}

# -ig / -ich for -ung: Versicherig -> Versicherung, Leischtigsabrechig -> Leistungsabrechnung.
# Only nouns (capitalized, not at a sentence start) and never these adjectives.
_IG_KEEP = {"könig", "honig", "essig", "käfig", "pfennig", "wichtig", "richtig", "günstig", "fertig", "billig",
            "gültig", "zuständig", "nötig", "ledig", "ruhig", "einig", "wenig", "lustig", "vorsichtig", "selig"}
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")


def _case(src: str, dst: str) -> str:
    return dst[0].upper() + dst[1:] if src[:1].isupper() else dst


def _word(m: re.Match, text: str) -> str:
    w = m.group(0)
    low = w.lower()
    if low in WORDS:
        out = WORDS[low]
        prev = (text[:m.start()].rstrip().split()[-1:] or [""])[0].lower()
        if low == "bi":  # "ich bi" = "ich bin", otherwise "bei"
            out = "bin" if prev in ("ich", "i", "ig") else "bei"
        elif prev in ("ich", "i", "ig") and low.endswith("e") and out == low + "n":
            out = low  # "ich zahle" is already Standard German; only the infinitive gets -en
        return out if out[:1].isupper() else _case(w, out)
    sentence_start = not text[:m.start()].strip() or text[:m.start()].rstrip()[-1:] in ".?!"
    if w[:1].isupper() and not sentence_start and low not in _IG_KEEP:
        w2 = re.sub(r"(ig|ich)$", "ung", w) if re.search(r"[^aeiouäöü](ig|ich)$", low) and len(w) > 6 else w
        w2 = re.sub(r"(ig|ich)s", "ungs", w2) if re.search(r"(sicherig|leischtig|rächnig)s", w2.lower()) else w2
        w2 = re.sub(r"ig([A-ZÄÖÜa-zäöü])", lambda mm: "ung" + mm.group(1), w2) if "versicherig" in w2.lower() else w2
        w2 = w2.replace("Zuesatz", "Zusatz").replace("zuesatz", "zusatz").replace("Leischtig", "Leistung")
        w2 = w2.replace("abrechig", "abrechnung")
        w2 = re.sub(r"(Chr|Kr)anke(?!n)(?=\w)", "Kranken", w2)  # Chrankekasse -> Krankenkasse, never Krankenn
        return w2
    return w


def to_standard(text: str) -> str:
    """Swiss German transcript -> Standard German. Numbers and punctuation are left alone."""
    s = re.sub(r"\b([dD])['’](?=[^\W\d_])", lambda m: ("Die " if m.group(1) == "D" else "die "), text)
    s = re.sub(r"\b([sS])['’](?=[^\W\d_])", lambda m: ("Das " if m.group(1) == "S" else "das "), s)
    for src, dst in sorted(PHRASES.items(), key=lambda kv: -len(kv[0])):
        s = re.sub(rf"(?<![\w'’]){re.escape(src)}(?![\w'’])", lambda m, d=dst: _case(m.group(0), d), s,
                   flags=re.IGNORECASE)
    return _WORD.sub(lambda m: _word(m, s), s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--engine", nargs="*", help="default: every engine in the run without + in its name")
    args = ap.parse_args()

    run_dir = Path(args.run)
    mpath = run_dir / "manifest.json"
    data = read_json(mpath).get("data", "questions") if mpath.exists() else "questions"
    lang = {c["id"]: c["lang"] for c in load_clips(data)} | {r["id"]: r["lang"] for r in load_real()}
    files = [f for f in sorted((run_dir / "raw").glob("*.json")) if "+" not in f.stem]
    if args.engine:
        files = [f for f in files if f.stem in args.engine]
    for f in files:
        res = read_json(f)
        rows = {}
        for cid, row in res["clips"].items():
            fixed = to_standard(row["text"]) if lang.get(cid) == "de" else row["text"]
            rows[cid] = {**row, "text": fixed, "before": row["text"]}
        out = f.with_name(f"{f.stem}+dialect.json")
        write_json(out, {"engine": f"{res['engine']}+dialect", "clips": rows})
        changed = sum(r["text"] != r["before"] for r in rows.values())
        print(f"{out.name}: {changed} of {len(rows)} transcripts rewritten")
    print(f"next: uv run python evaluate.py --run {run_dir}")


if __name__ == "__main__":
    main()
