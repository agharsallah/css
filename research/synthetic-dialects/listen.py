"""Write audio/listen.html: every question with its dialect text and a player for the male and female clip.

    uv run python listen.py      # then open audio/listen.html in a browser
"""

import html

from common import AUDIO, load_dataset, read_json


def main():
    manifest = read_json(AUDIO / "manifest.json") if (AUDIO / "manifest.json").exists() else {}
    rows, dialect = [], None
    for item in load_dataset():
        if item["dialect"] != dialect:
            dialect = item["dialect"]
            rows.append(f"<tr><th colspan=4 class=d>{dialect.capitalize()}</th></tr>")
        cells = []
        for g in ("m", "f"):
            cid = f"{item['id']}_{g}"
            if (AUDIO / f"{cid}.wav").exists():
                voice = html.escape((manifest.get(cid, {}).get("voice_name") or "").split(" - ")[0])
                cells.append(f"<td><audio controls preload=none src='{cid}.wav'></audio><div class=v>{voice}</div></td>")
            else:
                cells.append("<td>–</td>")
        rows.append(f"<tr><td><b>{item['id']}</b><div class=v>{item['theme']}</div></td>"
                    f"<td class=t>{html.escape(item['tts_text'])}<div class=r>{html.escape(item['reference'])}</div></td>"
                    + "".join(cells) + "</tr>")
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Synthetic dialect clips</title><style>
body{{font-family:system-ui,sans-serif;margin:2em;color:#222}} table{{border-collapse:collapse}}
td,th{{padding:8px 12px;border-bottom:1px solid #ddd;vertical-align:top;text-align:left}}
th.d{{background:#f3f3f3;font-size:1.1em;padding-top:16px}} .t{{max-width:520px}}
.r{{color:#777;font-size:.85em;margin-top:4px}} .v{{color:#777;font-size:.8em}}
</style></head><body><h2>Synthetic dialect clips</h2>
<p>Dialect text that the voice reads, with the Standard German / French reference below it in grey.</p>
<table><tr><th>Clip</th><th>Text</th><th>Male</th><th>Female</th></tr>{''.join(rows)}</table></body></html>"""
    (AUDIO / "listen.html").write_text(page, encoding="utf-8")
    print(f"open {AUDIO / 'listen.html'}")


if __name__ == "__main__":
    main()
