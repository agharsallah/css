"""Record the film page with Playwright (Google Chrome, so mp4/h264 plays). Usage: python3 record.py rec/film_v9.webm
Run with: uvx --from playwright python3 record.py <out.webm>  (after: uvx --from playwright playwright install chromium is NOT needed: channel=chrome)."""
import shutil, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

out = Path(sys.argv[1]); out.parent.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])
    ctx = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1,
                              record_video_dir=str(out.parent / "_pw"), record_video_size={"width": 1920, "height": 1080})
    page = ctx.new_page()
    page.goto("http://127.0.0.1:8766/index.html?zoom=1", wait_until="load")
    page.evaluate("() => window.__ready")
    time.sleep(1.0)
    page.evaluate("() => window.__start()")
    t = time.time()
    while not page.evaluate("() => window.__done === true"):
        time.sleep(0.5)
        if time.time() - t > 150: raise SystemExit("film did not finish")
    time.sleep(1.0)
    video = page.video.path()
    ctx.close(); browser.close()
    shutil.move(video, out)
print("wrote", out)
