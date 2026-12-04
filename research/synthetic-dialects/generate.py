"""Generate the synthetic clips with ElevenLabs text-to-speech: every question once male, once female.

    uv run python generate.py --dry-run            # what would be generated, and how many characters it costs
    uv run python generate.py --pilot              # first question of each dialect only, listen before going on
    uv run python generate.py --data evals50       # the 50 cases picked from the team's eval set -> audio/evals50/
    uv run python generate.py                      # every clip not generated yet (100 = 50 questions x 2 voices)
    uv run python generate.py --only bern          # one dialect
    uv run python generate.py --gender f           # only the female versions
    uv run python generate.py --ids bern_02 wallis_07_f --force   # regenerate questions or single clips

Reads dataset.json (texts) and voices.json (model, male/female voices per dialect, settings).
Writes audio/<id>_m.wav and audio/<id>_f.wav (16 kHz mono, what Whisper wants) and audio/manifest.json,
which records the voice, model, settings, seed, text hash and ElevenLabs request id of every clip.
Clips that already exist are skipped, so a rerun only pays for what is missing.
"""

import argparse
import time
import wave
from datetime import datetime, timezone

import httpx

from common import (DATASETS, ELEVEN_API, ROOT, audio_dir, load_clips, load_dataset, need, normalize_wav, read_json,
                    sha256_bytes, sha256_file, write_json)


def pcm_rate(fmt: str) -> int:
    if not fmt.startswith("pcm_"):
        raise SystemExit(f"output_format {fmt!r}: use a pcm_* format (e.g. pcm_16000) so clips are written as WAV.")
    return int(fmt.split("_")[1])


def write_wav(path, pcm: bytes, rate: int) -> float:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)  # ElevenLabs pcm_* is signed 16-bit little-endian mono
        w.setframerate(rate)
        w.writeframes(pcm)
    return len(pcm) / 2 / rate


def tts(client: httpx.Client, cfg: dict, voice_id: str, text: str) -> tuple[bytes, str | None]:
    body = {"text": text, "model_id": cfg["model_id"], "voice_settings": cfg["voice_settings"]}
    if cfg.get("seed") is not None:
        body["seed"] = cfg["seed"]
    for attempt in range(4):
        r = client.post(f"/text-to-speech/{voice_id}", params={"output_format": cfg["output_format"]}, json=body)
        if r.status_code == 429 and attempt < 3:  # concurrency or rate limit
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise SystemExit(f"ElevenLabs {r.status_code}: {r.text[:400]}")
        return r.content, r.headers.get("request-id")
    raise SystemExit("ElevenLabs kept returning 429.")


def voice_for(cfg: dict, clip: dict, position: int) -> str | None:
    voices = (cfg["voices"].get(clip["dialect"]) or {}).get(clip["gender"]) or []
    return voices[position % len(voices)] if voices else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="dialect to generate (basel, bern, wallis, innerschweiz, romandie)")
    ap.add_argument("--ids", nargs="*", help="question ids (bern_02) or clip ids (bern_02_f)")
    ap.add_argument("--gender", choices=["m", "f"])
    ap.add_argument("--pilot", action="store_true", help="only the first question of each dialect")
    ap.add_argument("--force", action="store_true", help="regenerate even if the clip exists")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--model", help="override model_id from voices.json (e.g. to compare models)")
    ap.add_argument("--out", help="write to this folder instead of the dataset's audio folder")
    ap.add_argument("--data", default="questions", choices=DATASETS,
                    help="questions (dataset.json, audio/) or evals50 (evals50.json, audio/evals50/)")
    args = ap.parse_args()

    cfg = read_json(ROOT / "voices.json")
    if args.model:
        cfg["model_id"] = args.model
    out_dir = (ROOT / args.out) if args.out else audio_dir(args.data)
    manifest_path = out_dir / "manifest.json"

    # Position of each question within its voice group, so the same question always gets the same voice.
    position, seen = {}, {}
    for item in load_dataset(args.data):
        position[item["id"]] = seen.get(item["dialect"], 0)
        seen[item["dialect"]] = position[item["id"]] + 1

    clips = load_clips(args.data)
    if args.only:
        clips = [c for c in clips if c["dialect"] == args.only]
    if args.gender:
        clips = [c for c in clips if c["gender"] == args.gender]
    if args.ids:
        clips = [c for c in clips if c["id"] in args.ids or c["item_id"] in args.ids]
    if args.pilot:
        clips = [c for c in clips if position[c["item_id"]] == 0]
    todo = [c for c in clips if args.force or not (out_dir / f"{c['id']}.wav").exists()]

    missing = sorted({f"{c['dialect']}/{c['gender']}" for c in todo if not voice_for(cfg, c, 0)})
    chars = sum(len(c["tts_text"]) for c in todo)
    print(f"{len(todo)} clips to generate ({len(clips) - len(todo)} already exist), {chars} characters of credit, "
          f"model {cfg['model_id']}.")
    if args.dry_run:
        for c in todo:
            print(f"  {c['id']:20} {voice_for(cfg, c, position[c['item_id']]) or '-':22} {c['tts_text'][:70]}")
        if missing:
            print(f"No voice set yet for: {', '.join(missing)} (edit voices.json).")
        return
    if missing:
        raise SystemExit(f"No voice in voices.json for: {', '.join(missing)}.")

    rate = pcm_rate(cfg["output_format"])
    manifest = read_json(manifest_path) if manifest_path.exists() else {}
    client = httpx.Client(base_url=ELEVEN_API, headers={"xi-api-key": need("ELEVENLABS_API_KEY")}, timeout=120)
    for c in todo:
        voice_id = voice_for(cfg, c, position[c["item_id"]])
        pcm, request_id = tts(client, cfg, voice_id, c["tts_text"])
        path = out_dir / f"{c['id']}.wav"
        secs = write_wav(path, pcm, rate)
        gain = normalize_wav(path)  # same speech level for every voice
        manifest[c["id"]] = {
            "gain_db": gain,
            "file": path.relative_to(ROOT).as_posix(), "item_id": c["item_id"], "gender": c["gender"],
            "audio_sha256": sha256_file(path), "duration_s": round(secs, 2),
            "voice_id": voice_id, "voice_name": cfg.get("_voices", {}).get(voice_id),
            "model_id": cfg["model_id"], "output_format": cfg["output_format"],
            "seed": cfg.get("seed"), "voice_settings": cfg["voice_settings"],
            "tts_text_sha256": sha256_bytes(c["tts_text"].encode("utf-8")), "chars": len(c["tts_text"]),
            "request_id": request_id, "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        write_json(manifest_path, manifest)  # after every clip, so an interrupted run keeps what it paid for
        print(f"  {c['id']:20} {secs:5.1f}s  {cfg.get('_voices', {}).get(voice_id, voice_id)}")
    print(f"done. Listen in {out_dir}, then: uv run python transcribe.py")


if __name__ == "__main__":
    main()
