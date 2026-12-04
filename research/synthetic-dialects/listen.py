"""Write listen.html next to the clips: every question with its text and a player for the male and female clip.

    uv run python listen.py                  # audio/listen.html
    uv run python listen.py --data evals50   # audio/evals50/listen.html
"""

import argparse
import html

from common import DATASETS, audio_dir, load_dataset, read_json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="questions", choices=DATASETS)
    args = ap.parse_args()

    folder = audio_dir(args.data)
    manifest = read_json(folder / "manifest.json") if (folder / "manifest.json").exists() else {}
    items = load_dataset(args.data)
    if args.data != "questions":  # eval cases come in case order; group them by voice group for listening
        order = list(dict.fromkeys(i["dialect"] for i in items))
        items = sorted(items, key=lambda i: order.index(i["dialect"]))
    rows, dialect = [], None
    for item in items:
        if item["dialect"] != dialect:
            dialect = item["dialect"]
            label = dialect.capitalize() + (f" ({item['variety']})" if item.get("variety") else "")
            rows.append(f"<tr><th colspan=4 class=d>{html.escape(label)}</th></tr>")
        cells = []
        for g in ("m", "f"):
            cid = f"{item['id']}_{g}"
            if (folder / f"{cid}.wav").exists():
                voice = html.escape((manifest.get(cid, {}).get("voice_name") or "").split(" - ")[0])
                cells.append(f"<td><audio controls preload=none src='{cid}.wav'></audio><div class=v>{voice}</div></td>")
            else:
                cells.append("<td>–</td>")
        ref = item["reference"] if item["reference"] != item["tts_text"] else ""
        rows.append(f"<tr><td><b>{item['id']}</b><div class=v>{html.escape(item['theme'])}</div></td>"
                    f"<td class=t>{html.escape(item['tts_text'])}<div class=r>{html.escape(ref)}</div></td>"
                    + "".join(cells) + "</tr>")
    title = "Synthetic dialect clips" + ("" if args.data == "questions" else f" – {args.data}")
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{title}</title><style>
body{{font-family:system-ui,sans-serif;margin:2em;color:#222}} table{{border-collapse:collapse}}
td,th{{padding:8px 12px;border-bottom:1px solid #ddd;vertical-align:top;text-align:left}}
th.d{{background:#f3f3f3;font-size:1.1em;padding-top:16px}} .t{{max-width:520px}}
.r{{color:#777;font-size:.85em;margin-top:4px}} .v{{color:#777;font-size:.8em;max-width:260px}}
</style></head><body><h2>{title}</h2>
<p>Text that the voice reads, with the Standard German reference below it in grey (dialect clips only).</p>
<table><tr><th>Clip</th><th>Text</th><th>Male</th><th>Female</th></tr>{''.join(rows)}</table></body></html>"""
    (folder / "listen.html").write_text(page, encoding="utf-8")
    print(f"open {folder / 'listen.html'}")


if __name__ == "__main__":
    main()
