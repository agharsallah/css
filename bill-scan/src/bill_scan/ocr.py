"""Step 1: the photo (or PDF) -> text, locally, with an open-source OCR model.

docTR (Mindee, Apache-2.0) runs on this machine: the bill never leaves it before privacy-filter has run.
Words are regrouped into rows by their position on the page, so a table row ("Konsultation 180.00 180.00
0.00 0.00") stays one line, as it is printed.

A PDF with a text layer can skip the OCR (`text_layer=True`): fast, for development. A photo always goes
through the OCR.
"""

from __future__ import annotations

import io
import statistics
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

PDF_DPI = 300
LOW_CONFIDENCE = 0.5  # a word under this is reported as unsure (amounts are then double-checked by the user)


@dataclass
class Word:
    text: str
    confidence: float
    x: float  # left edge, 0..1 of the page width
    y: float  # vertical centre, 0..1 of the page height
    h: float  # height, 0..1


@dataclass
class OcrResult:
    text: str
    engine: str
    pages: int
    mean_confidence: float | None = None
    unsure_words: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"engine": self.engine, "pages": self.pages, "mean_confidence": self.mean_confidence,
                "unsure_words": len(self.unsure_words)}


def load_pages(data: bytes, filename: str = "") -> list[np.ndarray]:
    """Image or PDF bytes -> RGB pages. The phone's EXIF rotation is applied."""
    if data[:4] == b"%PDF" or filename.lower().endswith(".pdf"):
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(data)
        return [np.asarray(page.render(scale=PDF_DPI / 72).to_pil().convert("RGB")) for page in pdf]
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    return [np.asarray(img)]


def pdf_text_layer(data: bytes) -> str:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    return "\n".join(page.get_textpage().get_text_range() for page in pdf).replace("\r\n", "\n").strip()


@lru_cache(maxsize=1)
def _doctr():
    try:
        from doctr.models import ocr_predictor
    except ImportError as exc:  # pragma: no cover - depends on the extra
        raise RuntimeError("docTR is not installed: uv sync --extra ocr") from exc
    # A phone photo is tilted: straighten the page first, so a table row stays one row. Per-word orientation is
    # off: on a straightened page it only flips words (an IBAN was read upside down).
    return ocr_predictor(det_arch="db_resnet50", reco_arch="crnn_vgg16_bn", pretrained=True,
                         assume_straight_pages=False, detect_orientation=True, straighten_pages=True,
                         export_as_straight_boxes=True, disable_crop_orientation=True)


def rows(words: list[Word]) -> list[str]:
    """Words -> printed lines: same row if the vertical centres are within half a word height."""
    lines: list[list[Word]] = []
    for w in sorted(words, key=lambda w: w.y):
        if lines and abs(w.y - statistics.mean(x.y for x in lines[-1])) < 0.5 * max(w.h, lines[-1][0].h):
            lines[-1].append(w)
        else:
            lines.append([w])
    return [" ".join(w.text for w in sorted(line, key=lambda w: w.x)) for line in lines]


def run_ocr(pages: list[np.ndarray]) -> OcrResult:
    result = _doctr()(pages)
    out, confs, unsure = [], [], []
    for page in result.pages:
        words = []
        for block in page.blocks:
            for line in block.lines:
                for w in line.words:
                    pts = np.asarray(w.geometry, dtype=float).reshape(-1, 2)  # 2 or 4 corner points
                    (x0, y0), (_x1, y1) = pts.min(axis=0), pts.max(axis=0)
                    words.append(Word(w.value, float(w.confidence), x0, (y0 + y1) / 2, y1 - y0))
                    confs.append(float(w.confidence))
                    if w.confidence < LOW_CONFIDENCE:
                        unsure.append(w.value)
        out.append("\n".join(rows(words)))
    return OcrResult(text="\n\n".join(out).strip(), engine="docTR db_resnet50 + crnn_vgg16_bn", pages=len(pages),
                     mean_confidence=round(statistics.mean(confs), 3) if confs else None, unsure_words=unsure)


def read_document(data: bytes, filename: str = "", *, text_layer: bool = False) -> OcrResult:
    """The whole step: bytes of a photo or PDF -> text."""
    is_pdf = data[:4] == b"%PDF" or filename.lower().endswith(".pdf")
    if text_layer and is_pdf:
        text = pdf_text_layer(data)
        if text:
            return OcrResult(text=text, engine="pdf text layer", pages=text.count("\f") + 1)
    return run_ocr(load_pages(data, filename))


def read_file(path: str | Path, *, text_layer: bool = False) -> OcrResult:
    path = Path(path)
    return read_document(path.read_bytes(), path.name, text_layer=text_layer)
