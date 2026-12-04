"""Bring every clip of a dataset to the same speech level (-20 dBFS, peaks at most -1 dBFS), in place.

    uv run python normalize.py                  # audio/
    uv run python normalize.py --data evals50   # audio/evals50/

generate.py already does this for new clips; this is for clips made before. Running it twice changes nothing.
The gain is added to the clip's gain_db in manifest.json, and audio_sha256 is updated.
"""

import argparse

from common import DATASETS, audio_dir, normalize_wav, read_json, sha256_file, write_json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="questions", choices=DATASETS)
    args = ap.parse_args()
    folder = audio_dir(args.data)
    mpath = folder / "manifest.json"
    manifest = read_json(mpath)
    for cid, entry in manifest.items():
        path = folder / f"{cid}.wav"
        if not path.exists():
            continue
        gain = normalize_wav(path)
        entry["gain_db"] = round(entry.get("gain_db", 0) + gain, 1)
        entry["audio_sha256"] = sha256_file(path)
        if gain:
            print(f"  {cid:24} {gain:+5.1f} dB  {(entry.get('voice_name') or '').split(' - ')[0]}")
    write_json(mpath, manifest)
    print(f"done: {folder}")


if __name__ == "__main__":
    main()
