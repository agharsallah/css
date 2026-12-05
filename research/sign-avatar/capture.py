"""Render index.html frame by frame in headless Chrome and encode an mp4 (25 fps, no audio).

    uv run --with playwright python research/sign-avatar/capture.py [--frames 0,200,400] [--out NAME]

Serves the repo root on a free port, so the page can load /avatar/web/avatars/female.glb. Uses the installed
Chrome (no browser download). With --frames it only writes those frames as PNGs, for a quick look.
"""
import argparse
import functools
import http.server
import shutil
import socketserver
import subprocess
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def serve() -> int:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a: None
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", help="comma-separated frame numbers: PNGs only, no video")
    ap.add_argument("--out", default="a038_dsgs_avatar")
    args = ap.parse_args()
    port = serve()
    frames_dir = HERE / "outputs" / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.on("console", lambda m: print("page:", m.text))
        page.on("pageerror", lambda e: print("page error:", e))
        page.goto(f"http://127.0.0.1:{port}/research/sign-avatar/index.html?capture=1")
        page.wait_for_function("window.ready === true", timeout=120_000)
        n, fps = page.evaluate("window.frameCount"), page.evaluate("window.fps")
        todo = [int(x) for x in args.frames.split(",")] if args.frames else range(n)
        for i in range(max(todo) + 1):  # always in order: the motion is smoothed frame to frame
            page.evaluate(f"window.show({i})")
            if i in todo:
                page.screenshot(path=str(frames_dir / f"{i:05d}.png"))
            if i % 100 == 0:
                print(f"frame {i}/{n}", flush=True)
        browser.close()
    if args.frames:
        print(f"PNGs in {frames_dir}")
        return
    out = HERE / "outputs" / f"{args.out}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(frames_dir / "%05d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", str(out)],
                   check=True)
    shutil.rmtree(frames_dir)
    print(f"{n} frames -> {out}")


if __name__ == "__main__":
    main()
