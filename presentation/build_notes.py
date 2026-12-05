#!/usr/bin/env python3
"""Build the speaker-notes pages from the decks: technical.html -> technical-notes.html, business.html -> business-notes.html,
technical-2min.html -> technical-2min-notes.html (each deck has its own target time, DECKS below).

Each notes page shows every slide as a thumbnail (fragments shown, counters at their final value), its title, its
planned seconds, the running total and the full script, plus a timing table and a rehearsal timer. It prints cleanly.
The decks themselves never display the script. Stdlib only:  python3 presentation/build_notes.py
"""
import html
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DECKS = {"technical.html": 240, "business.html": 240, "technical-2min.html": 120}   # deck -> target seconds
SLIDE = re.compile(r'(<section class="slide"[^>]*>)(.*?)</section>', re.S)


def attr(tag: str, name: str) -> str:
    m = re.search(rf'{name}="([^"]*)"', tag)
    return m.group(1) if m else ""


def fmt(sec: int) -> str:
    return f"{sec // 60}:{sec % 60:02d}"


def build(deck: str, TARGET: int) -> tuple[Path, int, int]:
    src = (HERE / deck).read_text(encoding="utf-8")
    head = src.split("<body", 1)[0]
    title = re.search(r"<title>(.*?)</title>", head).group(1)
    head = head.replace(f"<title>{title}</title>", f"<title>{title} · speaker notes</title>")
    slides, total = [], 0
    for tag, body in SLIDE.findall(src):
        notes = re.search(r'<aside class="notes">(.*?)</aside>', body, re.S)
        script = notes.group(1).strip() if notes else ""
        body = re.sub(r'<aside class="notes">.*?</aside>', "", body, flags=re.S)
        body = body.replace("<video ", "<video autoplay ")
        dur = int(attr(tag, "data-duration") or 0)
        total += dur
        slides.append((tag.replace('class="slide"', 'class="slide active"'), body, attr(tag, "data-title"), attr(tag, "data-sec") or "intro", dur, total, script))
    n = len(slides)
    rows = "".join(f'<tr><td>{i}</td><td>{html.escape(t)}</td><td class="r">{d} s</td><td class="r">{fmt(c)}</td></tr>'
                   for i, (_, _, t, _, d, c, _) in enumerate(slides, 1))
    cards = "".join(
        f'<div class="nv-card"><div class="nv-thumb"><div class="bgl" data-sec="{sec}"></div>{tag}{body}</section></div>'
        f'<div><div class="nv-meta"><span>Slide <b>{i}</b> / {n}</span><span><b>{d} s</b></span><span>running total <b>{fmt(c)}</b> / {fmt(TARGET)}</span></div>'
        f'<div class="nv-title">{html.escape(t)}</div><div class="nv-script">{script}</div></div></div>\n'
        for i, (tag, body, t, sec, d, c, script) in enumerate(slides, 1))
    spoken = [re.sub(r'<p class="cue[^"]*">.*?</p>', "", s[6], flags=re.S) for s in slides]   # cues are not read aloud
    words = sum(len(re.sub(r"<[^>]+>", "", t).split()) for t in spoken)
    page = (f'{head}<body class="notes-page">\n<div class="nv-timer" data-target="{TARGET}">0:00 / {fmt(TARGET)}</div>\n<div class="nv">'
            f"<h1>{html.escape(title)} · speaker notes</h1>"
            f'<div class="nv-sum">{n} slides · planned total <b>{total} s ({fmt(total)})</b> · target {fmt(TARGET)} · {words} spoken words · '
            f'present with <a href="{deck}">{deck}</a> (the script is read aloud there, never shown) · click the timer to rehearse · print with Cmd/Ctrl+P.<br>'
            f"Generated from {deck} by build_notes.py; edit the deck's notes, then run the script again.</div>"
            f'<table><tr><th>#</th><th>Slide</th><th class="r">Seconds</th><th class="r">Running total</th></tr>{rows}</table>\n'
            f'{cards}</div>\n<script src="deck.js"></script>\n</body>\n</html>\n')
    out = HERE / deck.replace(".html", "-notes.html")
    icon = re.compile(r'<link rel="icon"[^>]*>')          # a notes page keeps its own tab icon across rebuilds
    old = icon.search(out.read_text(encoding="utf-8")) if out.exists() else None
    if old:
        page = icon.sub(lambda _: old.group(0), page, count=1)
    out.write_text(page, encoding="utf-8")
    return out, n, total


if __name__ == "__main__":
    for d, target in DECKS.items():
        out, n, total = build(d, target)
        print(f"{out.name}: {n} slides, {total} s (target {target} s)")
