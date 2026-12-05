"""Prepare the 2D avatar's art from the character sheet (source/sheet.jpg, three portraits on a flat background).

For each character: cut the portrait out (transparent), lift the brows out as their own layers, paint the mouth
and the brows out of the base (a smooth fill from the surrounding skin), measure the eyes, and sample the colours
the animated parts need (eyelid skin, lips, the line). Writes <id>.webp, <id>-brow-l.webp, <id>-brow-r.webp and
anchors.js (positions in the base image's pixels) next to this file.

    uv run --with numpy --with scipy --with pillow python avatar/2d/art/prepare.py
"""

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

HERE = Path(__file__).parent
HEIGHT = 900  # the base images' height in pixels

# Per character, in the cut-out's full-resolution pixels: the boxes of the brows and of the eyes (searched for the
# eye white), and the mouth as an ellipse (cx, cy, rx, ry) covering the lips and their corners.
FEATURES = {
    "lea": {"brows": [(252, 362, 368, 404), (442, 360, 562, 404)], "eyes": [(250, 405, 345, 470), (440, 405, 535, 470)],
            "mouth": (406, 606, 74, 32)},
    "chloe": {"brows": [(255, 288, 372, 342), (478, 286, 592, 342)], "eyes": [(270, 350, 385, 430), (455, 350, 570, 430)],
              "mouth": (426, 551, 94, 34)},
    "luca": {"brows": [(272, 290, 382, 340), (464, 284, 600, 336)], "eyes": [(285, 340, 400, 410), (470, 340, 585, 410)],
             "mouth": (438, 563, 86, 37), "stubble": True},
}


def cut_portraits(sheet: Image.Image) -> dict[str, Image.Image]:
    a = np.asarray(sheet).astype(np.int16)
    bg = np.median(np.concatenate([a[:20].reshape(-1, 3), a[-20:].reshape(-1, 3)]), axis=0)
    near = np.sqrt(((a - bg) ** 2).sum(-1)) < 22
    lab, _ = ndimage.label(near)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    fg = ndimage.binary_fill_holes(ndimage.binary_opening(~np.isin(lab, list(border)), iterations=2))
    lab2, n2 = ndimage.label(fg)
    sizes = ndimage.sum(fg, lab2, range(1, n2 + 1))
    picks = sorted(np.argsort(sizes)[::-1][:3], key=lambda k: ndimage.find_objects((lab2 == k + 1).astype(int))[0][1].start)
    out = {}
    for name, k in zip(["lea", "chloe", "luca"], picks):
        m = lab2 == k + 1
        sl = ndimage.find_objects(m.astype(int))[0]
        y0, y1 = max(0, sl[0].start - 6), min(a.shape[0], sl[0].stop + 6)
        x0, x1 = max(0, sl[1].start - 6), min(a.shape[1], sl[1].stop + 6)
        alpha = Image.fromarray((m[y0:y1, x0:x1] * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
        crop = sheet.crop((x0, y0, x1, y1)).convert("RGBA")
        crop.putalpha(alpha)
        out[name] = crop
    return out


def inpaint(rgb: np.ndarray, mask: np.ndarray, iters: int = 900) -> np.ndarray:
    """A smooth (harmonic) fill of the masked pixels from their surroundings."""
    out = rgb.astype(np.float32).copy()
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = ys.min() - 2, ys.max() + 3, xs.min() - 2, xs.max() + 3
    sub, m = out[y0:y1, x0:x1], mask[y0:y1, x0:x1]
    ring = ndimage.binary_dilation(m, iterations=2) & ~m
    sub[m] = sub[ring].mean(axis=0)
    for _ in range(iters):
        avg = (np.roll(sub, 1, 0) + np.roll(sub, -1, 0) + np.roll(sub, 1, 1) + np.roll(sub, -1, 1)) / 4
        sub[m] = avg[m]
    out[y0:y1, x0:x1] = sub
    return out


def lum(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def hexc(c) -> str:
    return "#" + "".join(f"{int(round(v)):02x}" for v in c[:3])


def prepare(name: str, img: Image.Image, spec: dict) -> dict:
    rgba = np.asarray(img).astype(np.float32)
    rgb, alpha = rgba[..., :3], rgba[..., 3]
    H, W = alpha.shape
    yy, xx = np.mgrid[0:H, 0:W]
    paint = np.zeros((H, W), bool)
    anchors: dict = {}

    # brows: the dark pixels of each box, connected to its darkest middle; lifted out, painted out of the base
    brows = []
    for (bx0, by0, bx1, by1) in spec["brows"]:
        # the given box seeds the brow; the window around it (wider, a little taller) catches its ends
        x0, x1, y0, y1 = bx0 - 26, bx1 + 26, by0 - 6, by1 + 6
        box = rgb[y0:y1, x0:x1]
        skin = np.median(box.reshape(-1, 3)[lum(box).reshape(-1) > np.percentile(lum(box), 60)], axis=0)
        dark = np.sqrt(((box - skin) ** 2).sum(-1)) > 70
        lab, n = ndimage.label(dark)
        seed = np.zeros_like(dark)
        seed[6:-6, 26:-26] = True
        sizes = ndimage.sum(dark & seed, lab, range(1, n + 1))
        main = np.argmax(sizes) + 1
        keep = lab == main
        # other dark bits of the brow inside the seed box (a split end), not the hair coming in from the top
        for i in range(1, n + 1):
            part = lab == i
            if i != main and sizes[i - 1] > 12 and not part[0].any():
                keep |= part
        keep = ndimage.binary_closing(keep, iterations=2)
        soft = ndimage.binary_dilation(keep, iterations=2)
        m = np.zeros((H, W), bool)
        m[y0:y1, x0:x1] = soft
        paint |= ndimage.binary_dilation(m, iterations=2)
        a = ndimage.gaussian_filter(soft.astype(np.float32), 0.7) * 255
        sprite = np.dstack([box, a]).astype(np.uint8)
        brows.append((Image.fromarray(sprite, "RGBA"), (x0, y0), skin))

    # mouth: an ellipse over the lips; its colours first
    cx, cy, rx, ry = spec["mouth"]
    ell = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1
    inner = ((xx - cx) / (rx * 0.8)) ** 2 + ((yy - cy) / (ry * 0.75)) ** 2 <= 1
    pix = rgb[inner]
    L = lum(pix)
    line = pix[L <= np.percentile(L, 6)].mean(axis=0)
    lipsel = pix[(L > np.percentile(L, 20)) & (L < np.percentile(L, 70))]
    upper = rgb[inner & (yy < cy - ry * 0.15)]
    lower = rgb[inner & (yy > cy + ry * 0.2)]
    skinring = rgb[ndimage.binary_dilation(ell, iterations=8) & ~ndimage.binary_dilation(ell, iterations=3) & (alpha > 250)]
    # the mouth line and its corner dots curve up past the ellipse: add the dark strokes that touch it
    win = (np.abs(xx - cx) <= rx * 1.35) & (np.abs(yy - cy) <= ry * 1.6)
    darkm = win & (np.sqrt(((rgb - np.median(skinring, axis=0)) ** 2).sum(-1)) > 90) & (lum(rgb) < 120)
    labm, nm = ndimage.label(darkm)
    touch = set(np.unique(labm[ell & darkm])) - {0}
    strokes = np.isin(labm, list(touch))
    # the mouth line itself (the biggest stroke): where the seam really is, how far it curves up at the corners
    sizes_m = ndimage.sum(darkm, labm, range(1, nm + 1))
    main = max(touch, key=lambda i: sizes_m[i - 1])
    ly, lx = np.nonzero(labm == main)
    lx0, lx1 = lx.min(), lx.max()
    centre = np.abs(lx - (lx0 + lx1) / 2) < (lx1 - lx0) * 0.08
    ends = (lx < lx0 + (lx1 - lx0) * 0.1) | (lx > lx1 - (lx1 - lx0) * 0.1)
    seam_y = float(np.median(ly[centre]))
    curve = max(0.0, seam_y - float(np.median(ly[ends])))
    seam_x = (lx0 + lx1) / 2
    lower_col = None
    if spec.get("stubble"):
        # a beard around the mouth: paint out only the mouth's own lines (the long strokes), not the hairs beside
        # them, so the beard stays the drawing's own; a whole ellipse would leave a smooth patch in it
        big = [i for i in touch if sizes_m[i - 1] > 150]
        mouth_mask = ndimage.binary_dilation(np.isin(labm, big), iterations=5)
        # the small lower lip under the line: its own colour, painted out too (the rig draws it, moving)
        below = (np.abs(xx - seam_x) < (lx1 - lx0) * 0.4) & (yy > seam_y + 8) & (yy < seam_y + ry * 1.6)
        # the lip is darker and redder than the light skin around it; the beard's hairs are darker still
        ref = np.median(rgb[below], axis=0)
        redder = (rgb[..., 0] - rgb[..., 1]) > (ref[0] - ref[1]) + 6
        lip = below & redder & (lum(rgb) < lum(ref) - 14) & (lum(rgb) > 110)
        labl, nl = ndimage.label(lip)
        if nl:
            szl = ndimage.sum(lip, labl, range(1, nl + 1))
            crescent = labl == (np.argmax(szl) + 1)
            cy_, cx_ = np.nonzero(crescent)
            lower_col = np.median(rgb[crescent], axis=0)
            lip_info = {"dy": float(cy_.min() - seam_y), "h": float(cy_.max() - cy_.min()),
                        "hw": float((cx_.max() - cx_.min()) / 2)}
            mouth_mask |= ndimage.binary_dilation(crescent, iterations=4)
    else:
        mouth_mask = ell | ndimage.binary_dilation(strokes, iterations=4)
    paint |= mouth_mask

    # eyes: the eye white of each box; the lid colour above it, the cheek colour below
    eyes = []
    for (x0, y0, x1, y1) in spec["eyes"]:
        box = rgb[y0:y1, x0:x1]
        white = (lum(box) > 215) & (np.abs(box[..., 0] - box[..., 2]) < 25)
        white = ndimage.binary_closing(white, iterations=3)
        lab, n = ndimage.label(white)
        sizes = ndimage.sum(white, lab, range(1, n + 1))
        # the eye white can be split by the iris: keep the parts larger than a fifth of the biggest
        keep = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s > sizes.max() / 5])
        ys, xs = np.nonzero(keep)
        ex0, ex1, ey0, ey1 = xs.min() + x0, xs.max() + x0, ys.min() + y0, ys.max() + y0
        # the iris sits inside the white's box; the full opening is a little taller than the white
        ecx, ecy = (ex0 + ex1) / 2, (ey0 + ey1) / 2
        erx, ery = (ex1 - ex0) / 2 + 4, (ey1 - ey0) / 2 + 5
        lid = np.median(rgb[int(ey0 - 16):int(ey0 - 9), int(ecx - erx * 0.5):int(ecx + erx * 0.5)].reshape(-1, 3), axis=0)
        cheek = np.median(rgb[int(ey1 + 9):int(ey1 + 16), int(ecx - erx * 0.5):int(ecx + erx * 0.5)].reshape(-1, 3), axis=0)
        eyes.append({"cx": ecx, "cy": ecy, "rx": erx, "ry": ery, "lid": hexc(lid), "cheek": hexc(cheek)})

    base_rgb = inpaint(rgb, paint)
    # the lids' colour: the skin between the brow (painted out) and the eye's liner, from the painted base
    for e, (bx0, by0, bx1, by1) in zip(eyes, spec["brows"]):
        ytop = by1 + 2
        ybot = int(e["cy"] - e["ry"] - 12)
        if ybot <= ytop + 2:
            ytop = ybot - 6
        patch = base_rgb[ytop:ybot, int(e["cx"] - e["rx"] * 0.4):int(e["cx"] + e["rx"] * 0.4)].reshape(-1, 3)
        Lp = lum(patch)
        e["lid"] = hexc(np.median(patch[Lp >= np.percentile(Lp, 40)], axis=0))
    base = np.dstack([base_rgb, alpha]).clip(0, 255).astype(np.uint8)
    base_img = Image.fromarray(base, "RGBA")

    s = HEIGHT / H
    size = (round(W * s), HEIGHT)
    base_img.resize(size, Image.LANCZOS).save(HERE / f"{name}.webp", quality=88, method=6)
    out_brows = []
    for side, (sprite, (bx, by), _) in zip(["l", "r"], brows):
        sw, sh = max(1, round(sprite.width * s)), max(1, round(sprite.height * s))
        sprite.resize((sw, sh), Image.LANCZOS).save(HERE / f"{name}-brow-{side}.webp", quality=90, method=6)
        out_brows.append({"x": round(bx * s, 2), "y": round(by * s, 2), "w": sw, "h": sh})
    anchors = {
        "w": size[0], "h": size[1],
        "brows": out_brows,
        "eyes": [{k: (round(v * s, 2) if isinstance(v, float) or isinstance(v, (int, np.floating)) else v)
                  for k, v in e.items()} for e in eyes],
        "mouth": {"cx": round(seam_x * s, 2), "cy": round(seam_y * s, 2), "w": round(rx * 2 * s * 0.86, 2),
                  "curve": round(curve * s, 2),
                  **({"lip": {k: round(v * s, 2) for k, v in lip_info.items()}} if lower_col is not None else {})},
        "colors": {"line": hexc(line), "lips": hexc(np.median(lipsel, axis=0)), "upper": hexc(np.median(upper, axis=0)),
                   "lower": hexc(lower_col if lower_col is not None else np.median(lower, axis=0)), "skin": hexc(np.median(skinring, axis=0))},
    }
    return anchors


def main() -> None:
    sheet = Image.open(HERE / "source" / "sheet.jpg").convert("RGB")
    portraits = cut_portraits(sheet)
    data = {name: prepare(name, portraits[name], FEATURES[name]) for name in FEATURES}
    for e in data.values():
        for eye in e["eyes"]:
            for k in ("cx", "cy", "rx", "ry"):
                eye[k] = float(eye[k])
    js = ("// Written by prepare.py from source/sheet.jpg: the base images' size and where the animated parts sit,\n"
          "// in the base image's pixels; the colours they are drawn in.\n"
          f"export const ART = {json.dumps(data, indent=2)};\n")
    (HERE / "anchors.js").write_text(js, encoding="utf-8")
    print(json.dumps(data, indent=1))


if __name__ == "__main__":
    main()
