"""Text out of downloaded files, as Markdown.

PDF goes through pymupdf4llm (headings, lists and tables kept; optional extra ``pdf``, AGPL-licensed PyMuPDF);
without it, PDFs are stored but not extracted. OCR is off by default: a scanned PDF without a text layer is
recorded as ``empty`` (turn it on with BAGCORPUS_PDF_OCR=true when Tesseract is installed). DOCX is read with
the standard library (paragraphs only).

Extraction is CPU-bound (~6-8 PDF pages per second per core) while downloads are deliberately slow, so the
documents step runs it in worker processes; the extractor is therefore a small picklable object.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import zipfile

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def pdf_support() -> bool:
    try:
        import pymupdf4llm  # noqa: F401
    except ImportError:
        return False
    return True


class DefaultExtractor:
    def __init__(self, *, ocr: bool = False) -> None:
        self.ocr = ocr
        self._pdf = pdf_support()
        self.name = "pymupdf4llm" + ("+ocr" if ocr else "") if self._pdf else "basic"

    def supports(self, mime_type: str) -> bool:
        return (mime_type == PDF and self._pdf) or mime_type in (DOCX, "text/plain", "text/csv")

    def extract(self, data: bytes, mime_type: str) -> tuple[str, int | None]:
        if mime_type == PDF:
            return self._pdf_markdown(data)
        if mime_type == DOCX:
            return _docx_text(data), None
        return data.decode("utf-8", errors="replace"), None

    def _pdf_markdown(self, data: bytes) -> tuple[str, int | None]:
        import pymupdf
        import pymupdf4llm

        # the layout parser prints progress to stdout and stderr: keep it out of logs and CLI output
        with (open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink),
              pymupdf.open(stream=io.BytesIO(data), filetype="pdf") as doc):
            pages = doc.page_count
            md = pymupdf4llm.to_markdown(doc, show_progress=False, use_ocr=self.ocr)
        md = re.sub(r"\n{3,}", "\n\n", md).strip()
        return (md + "\n" if md else ""), pages


def _docx_text(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        xml = zf.read("word/document.xml").decode("utf-8", errors="replace")
    out = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        # <w:t> or <w:t xml:space=…> only: a bare <w:t[^>]*> also matches <w:tc>, <w:tr>, <w:tbl…> and leaks XML
        text = "".join(re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", p, re.S))
        if text.strip():
            out.append(text.strip())
    return "\n\n".join(out) + ("\n" if out else "")
