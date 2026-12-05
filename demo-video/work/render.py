"""Deterministic render: step the film clock at 30 fps with window.__freeze and pipe each frame to ffmpeg.
Usage: uvx --from playwright python3 render.py rec/film_render.mp4 [fps]   (film server on :8766 must run)
Exact timing, so mix.py needs no sync flash for a file whose name contains "render"."""
import json, subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

out = Path(sys.argv[1]); fps = int(sys.argv[2]) if len(sys.argv) > 2 else 30
end = json.loads(Path("cut/cues.json").read_text())["end"] + 0.4
n = int(end * fps)
ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", str(fps),
                       "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(fps), str(out)],
                      stdin=subprocess.PIPE)
STEP = """async (t) => {
  window.__freeze(t);
  const vids = FILM.layers.filter(l => l.type === 'video' && l.active).map(l => l.media);
  await Promise.all(vids.map(v => v.seeking ? new Promise(r => { const d = setTimeout(r, 400); v.addEventListener('seeked', () => { clearTimeout(d); r(); }, { once: true }); }) : null));
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  return true;
}"""
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
    page.goto("http://127.0.0.1:8766/index.html?zoom=1&t=0", wait_until="load")
    page.evaluate("() => window.__ready")
    page.wait_for_function("() => window.__frozen === true")
    time.sleep(0.5)
    t_start = time.time()
    for i in range(n):
        page.evaluate(STEP, i / fps)
        ff.stdin.write(page.screenshot(type="jpeg", quality=93))
        if i % 300 == 0:
            print(f"{i}/{n} frames, {time.time() - t_start:.0f}s", flush=True)
    browser.close()
ff.stdin.close(); ff.wait()
print("wrote", out, n, "frames")
