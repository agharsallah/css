"""Command line: sign-api serve | eval | vocab. Run `sign-api <command> --help`."""

from __future__ import annotations

import argparse
import json


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    from .settings import get_settings

    settings = get_settings()
    uvicorn.run("sign_api.api:app_factory", factory=True, host=args.host or settings.server.host,
                port=args.port or settings.server.port, reload=args.reload)


def cmd_eval(args: argparse.Namespace) -> None:
    from .service import SignService

    result = SignService.from_settings().evaluate()
    if args.json:
        print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))
        return
    print(f"{result.samples} samples, {result.glosses} glosses, {result.method}")
    print(f"accuracy {result.accuracy}  top-3 {result.top3_accuracy}")
    for gloss, acc in result.per_gloss.items():
        print(f"  {gloss:<18} {acc:.2f}")
    for a, b, n in result.confusions:
        print(f"  confused {a} -> {b}: {n}x")


def cmd_vocab(args: argparse.Namespace) -> None:
    from .service import SignService

    info = SignService.from_settings().vocabulary_info()
    print(f"{info.locale}: {info.trained_glosses}/{len(info.signs)} signs trained, {info.total_samples} samples")
    for s in info.signs:
        print(f"  {s.gloss:<18} {s.kind:<7} {s.samples:>3}  {s.text}")


def _importer_parts():
    from .importers.video import VideoLandmarker
    from .service import SignService
    from .settings import ROOT

    return SignService.from_settings(), VideoLandmarker(ROOT / "data" / "cache" / "models"), ROOT


def cmd_import_signsuisse(args: argparse.Namespace) -> None:
    from .importers.signsuisse import Signsuisse
    from .service import SignService
    from .settings import ROOT

    source = Signsuisse(ROOT / "config" / "sources" / "signsuisse.yaml", ROOT / "data" / "cache" / "signsuisse")
    if args.dry_run:
        service, landmarker = SignService.from_settings(), None
    else:
        service, landmarker, _ = _importer_parts()
    glosses = [g.strip() for g in args.glosses.split(",")] if args.glosses else None
    report = source.run(service, landmarker, glosses, keep_videos=args.keep_videos, dry_run=args.dry_run)
    print(f"planned {report['planned']}, imported {report['imported']}, already there {report['skipped_existing']}")
    if report["missing"]:
        print("not in Signsuisse (record these yourself or add a name in config/sources/signsuisse.yaml): "
              + ", ".join(report["missing"]))
    for f in report["failed"]:
        print(f"failed: {f}")


def cmd_import_videos(args: argparse.Namespace) -> None:
    from pathlib import Path

    from .importers.folder import import_folder

    service, landmarker, _ = _importer_parts()
    counts = import_folder(service, Path(args.folder), landmarker, signer=args.signer, dry_run=args.dry_run)
    for gloss, n in counts.items():
        print(f"  {gloss:<18} {n}")
    print(f"{sum(counts.values())} videos {'found' if args.dry_run else 'imported'}")


def cmd_demo_clips(args: argparse.Namespace) -> None:
    from pathlib import Path

    from .demo import write_demo_clips
    from .service import SignService
    from .settings import ROOT

    out = Path(args.out) if args.out else ROOT.parent / "frontend" / "public" / "demo"
    index = write_demo_clips(SignService.from_settings(), ROOT / "config" / "demo.yaml", out,
                             signer=args.signer or None)
    for e in index:
        state = f"missing samples: {', '.join(e['missing'])}" if e["missing"] else f"{e['frames']} frames"
        print(f"  {e['id']:<20} {' '.join(e['glosses']):<45} {state}")
    print(f"-> {out}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="sign-api", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("serve", help="run the HTTP API (default 127.0.0.1:8050)")
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p.add_argument("--reload", action="store_true")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("eval", help="cross-validated accuracy on the recorded samples")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("vocab", help="list the signs and their sample counts")
    p.set_defaults(func=cmd_vocab)

    p = sub.add_parser("import-signsuisse", help="import reference signs from the Signsuisse DSGS lexicon")
    p.add_argument("--glosses", help="comma-separated glosses (default: the whole vocabulary)")
    p.add_argument("--dry-run", action="store_true", help="only list what would be imported")
    p.add_argument("--keep-videos", action="store_true", help="keep the downloaded videos in data/cache")
    p.set_defaults(func=cmd_import_signsuisse)

    p = sub.add_parser("import-videos", help="import a folder of videos: <folder>/<GLOSS>/*.mp4")
    p.add_argument("folder")
    p.add_argument("--signer", help="pseudonymous signer id for these videos")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_import_videos)

    p = sub.add_parser("demo-clips", help="build the insurance demo clips (config/demo.yaml) for the frontend")
    p.add_argument("--signer", default="signsuisse", help="take samples of this signer first ('' = any)")
    p.add_argument("--out", help="output folder (default ../frontend/public/demo)")
    p.set_defaults(func=cmd_demo_clips)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
