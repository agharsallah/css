"""Rebuild the CSS example benefit statement ("You receive / You pay") as test inputs for bill-scan.

Reproduces the public CSS explainer example (fictitious customer Petra Muster-Meier, "Example" watermark),
without the explainer callouts 1-4, so the bot has to work the numbers out itself.

Writes, next to this script:
  css_example_statement.pdf       clean A4 PDF with a text layer   (bill-scan scan ... --text-layer)
  css_example_statement_photo.jpg the same page as a phone photo   (bill-scan scan ...: goes through the OCR)

  uv run --with reportlab --with pypdfium2 --with pillow python samples/make_css_example.py
"""
from __future__ import annotations

import random
from pathlib import Path

from reportlab.lib.colors import Color, HexColor, black
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

HERE = Path(__file__).parent
PDF = HERE / "css_example_statement.pdf"
PHOTO = HERE / "css_example_statement_photo.jpg"
TEAL = HexColor("#1aa0c8")
W, H = A4


def qr_placeholder(c: canvas.Canvas, x: float, y: float, size: float, seed: int) -> None:
    """A QR-like block (random modules, three finder squares). It encodes nothing."""
    rnd, n = random.Random(seed), 21
    cell = size / n
    corners = [(0, 0), (0, n - 7), (n - 7, 0)]                          # top-left, top-right, bottom-left
    for i in range(n):
        for j in range(n):
            corner = next(((ci, cj) for ci, cj in corners if ci <= i < ci + 7 and cj <= j < cj + 7), None)
            if corner:
                ring = max(abs(i - corner[0] - 3), abs(j - corner[1] - 3))   # 3 = outer edge, 2 = white gap
                on = ring != 2
            else:
                on = rnd.random() < 0.5
            if on:
                c.rect(x + j * cell, y + (n - 1 - i) * cell, cell, cell, stroke=0, fill=1)


def text(c, x, y, s, size=9, bold=False, right=False):
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    (c.drawRightString if right else c.drawString)(x, y, s)


def build_pdf() -> None:
    c = canvas.Canvas(str(PDF), pagesize=A4)
    c.setTitle("CSS benefit statement - example (test fixture)")
    L = 22 * mm

    # sender, contact, logo
    for i, s in enumerate(["CSS", "Service Center", "P.O. Box 2550", "6002 Luzern"]):
        text(c, L, H - 25 * mm - i * 4.2 * mm, s, 9.5)
    text(c, L, H - 44 * mm, "info@css.ch", 9.5)
    text(c, L, H - 48.2 * mm, "www.css.ch", 9.5)
    mid = 108 * mm
    for i, (s, b) in enumerate([("Your direct contact", False), ("Contact Center", False),
                                ("Phone 0844 277 277", True), ("Monday to Friday, 8 - 18 Uhr", False)]):
        text(c, mid, H - 25 * mm - i * 4.2 * mm, s, 9.5, bold=b)
    c.setFillColor(TEAL)
    text(c, W - 22 * mm, H - 38 * mm, "CSS", 40, bold=True, right=True)
    c.setFillColor(black)

    # postage and recipient
    c.rect(mid + 22 * mm, H - 67 * mm, 24 * mm, 7.5 * mm)
    text(c, mid + 23.5 * mm, H - 64.5 * mm, "P.P.", 12, bold=True)
    text(c, mid + 34 * mm, H - 62.6 * mm, "CH-6002", 5.5)
    text(c, mid + 34 * mm, H - 65.4 * mm, "Luzern", 5.5)
    text(c, W - 30 * mm, H - 60 * mm, "144-44-123 / 001.50", 6.5, right=True)
    text(c, W - 30 * mm, H - 65 * mm, "POST CH AG", 6.5, right=True)
    c.line(mid + 22 * mm, H - 68 * mm, W - 30 * mm, H - 68 * mm)
    for i, s in enumerate(["Ms", "Petra Muster-Meier", "Musterstrasse 12", "1000 Lausanne"]):
        text(c, mid + 22 * mm, H - 76 * mm - i * 4.2 * mm, s, 9.5)
    qr_placeholder(c, W - 48 * mm, H - 92 * mm, 15 * mm, 1)

    # statement header box
    c.rect(L, H - 112 * mm, 82 * mm, 30 * mm)
    text(c, L + 2.5 * mm, H - 88.5 * mm, "BENEFIT STATEMENT", 11, bold=True)
    for i, (k, v) in enumerate([("Client number of beneficiary:", "144-44-123"),
                                ("Statement number:", "1 234 567 899"), ("Billing date:", "01.01.2022")]):
        text(c, L + 2.5 * mm, H - 97 * mm - i * 4.2 * mm, k, 9)
        text(c, L + 58 * mm, H - 97 * mm - i * 4.2 * mm, v, 9)
    qr_placeholder(c, L - 14 * mm, H - 122 * mm, 11 * mm, 2)

    # watermark
    c.saveState()
    c.setFillColor(Color(0.6, 0.6, 0.6, alpha=0.55))
    c.translate(mid + 5 * mm, H - 118 * mm)
    c.rotate(8)
    text(c, 0, 0, "Example", 44)
    c.restoreState()

    # overview table
    text(c, L, H - 127 * mm, "Your benefit statement - Overview", 9.5, bold=True)
    c1, c2, c3 = 155 * mm - 30 * mm, 155 * mm, W - 22 * mm
    top = H - 133 * mm
    text(c, c1, top - 5 * mm, "Invoice amount", 9.5, bold=True, right=True)
    text(c, c2, top - 5 * mm, "You receive", 9.5, bold=True, right=True)
    text(c, c3, top - 5 * mm, "You pay", 9.5, bold=True, right=True)
    c.setLineWidth(0.4)
    c.line(L, top - 7.5 * mm, c3, top - 7.5 * mm)
    rows = [("1", "Petra Muster-Meier", "Dr. med. Paul Musculus, Berne", "01.01.2022", "500.00", "180.00", "0.00"),
            ("2", "Petra Muster-Meier", "Laboratory Analyticus, Berne", "02.01.2022", "200.00", "0.00", "20.00")]
    y = top - 12.5 * mm
    for n, name, provider, date, inv, rec, pay in rows:
        c.setFillColor(HexColor("#a9d6ee"))
        c.rect(L + 2 * mm, y - 9.5 * mm, 6 * mm, 12 * mm, stroke=0, fill=1)
        c.setFillColor(black)
        text(c, L + 3.5 * mm, y, n, 9, bold=True)
        text(c, L + 12 * mm, y, name, 9.5, bold=True)
        text(c, L + 12 * mm, y - 4 * mm, provider, 9.5)
        text(c, L + 12 * mm, y - 8 * mm, date, 9.5)
        for col, val in ((c1, inv), (c2, rec), (c3, pay)):
            text(c, col, y - 8 * mm, val, 9.5, right=True)
        c.setDash(1, 2)
        c.line(L + 12 * mm, y - 10 * mm, c3, y - 10 * mm)
        c.setDash()
        y -= 14 * mm
    c.setLineWidth(1)
    c.line(L, y + 2.5 * mm, c3, y + 2.5 * mm)
    text(c, L + 12 * mm, y - 1.5 * mm, "Total CHF", 9.5, bold=True)
    for col, val in ((c1, "700.00"), (c2, "180.00"), (c3, "20.00")):
        text(c, col, y - 1.5 * mm, val, 9.5, right=True)

    # payout bar
    y -= 16 * mm
    c.setFillColor(HexColor("#a9d6ee"))
    c.rect(L, y - 2.5 * mm, c3 - L, 8 * mm, stroke=0, fill=1)
    c.setFillColor(black)
    text(c, L + 2 * mm, y, "You receive CHF", 9.5, bold=True)
    text(c, c3 - 2 * mm, y, "160.00", 9.5, bold=True, right=True)

    # breakdown
    y -= 15 * mm
    c.setLineWidth(0.8)
    c.rect(L, y - 15 * mm, 105 * mm, 19 * mm)
    text(c, L + 2 * mm, y, "This amount is made up as follows:", 9.5)
    for i, (k, v) in enumerate([("You receive:", "180.00"), ("You pay:", "-20.00"), ("", "160.00")]):
        if k:
            text(c, L + 2 * mm, y - (i + 1) * 4.2 * mm, k, 9.5)
        text(c, L + 100 * mm, y - (i + 1) * 4.2 * mm, v, 9.5, right=True)
    c.line(L + 82 * mm, y - 9.9 * mm, L + 100 * mm, y - 9.9 * mm)       # sum line above the 160.00
    qr_placeholder(c, L - 14 * mm, y - 24 * mm, 11 * mm, 3)

    # payment note
    y -= 30 * mm
    text(c, L, y, "You will receive the amount of CHF 160.00 in the next few days.", 9.5)
    text(c, L, y - 4.2 * mm, "CREDIT SUISSE, 8001 ZUERICH, CH1234567891234567891234, in the name of Muster Petra", 9.5)
    text(c, L, y - 14 * mm, "We suggest that you keep this statement.", 9.5)

    # side reference + fixture note
    c.saveState()
    c.translate(L - 8 * mm, 84 * mm)                                     # above the lower QR block
    c.rotate(90)
    text(c, 0, 0, "001-00000-00000-20027-00696", 6.5)
    c.restoreState()
    c.setFillColor(Color(0.45, 0.45, 0.45))
    text(c, L, 10 * mm, "Test fixture: reproduction of the public CSS example statement. Fictitious data, not a real "
         "document.", 6)
    c.showPage()
    c.save()


def build_photo() -> None:
    """Render the PDF and make it look like a phone photo: a slight tilt, shading, blur, noise, JPEG."""
    import numpy as np
    import pypdfium2 as pdfium
    from PIL import Image, ImageFilter

    page = pdfium.PdfDocument(str(PDF))[0].render(scale=200 / 72).to_pil().convert("RGB")
    rnd = np.random.default_rng(7)
    bg = Image.new("RGB", (int(page.width * 1.12), int(page.height * 1.08)), (92, 84, 76))   # a wooden table
    tilted = page.rotate(1.6, expand=True, fillcolor=(92, 84, 76), resample=Image.BICUBIC)
    bg.paste(tilted, ((bg.width - tilted.width) // 2, (bg.height - tilted.height) // 2))
    arr = np.asarray(bg).astype(np.float32)
    yy, xx = np.mgrid[0:arr.shape[0], 0:arr.shape[1]]
    shade = 0.82 + 0.18 * (xx / arr.shape[1]) * (1 - 0.3 * yy / arr.shape[0])   # uneven light
    arr = arr * shade[..., None] + rnd.normal(0, 6, arr.shape)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7))
    img.save(PHOTO, quality=78)


if __name__ == "__main__":
    build_pdf()
    build_photo()
    print(f"wrote {PDF.name} and {PHOTO.name}")
