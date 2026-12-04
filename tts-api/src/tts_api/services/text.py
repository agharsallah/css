"""Text checks before synthesis. Lessons from research/testing-tts are encoded here as warnings."""

import re
import unicodedata

from tts_api.catalog.schema import LocaleSpec
from tts_api.core.errors import EmptyTextError, TextTooLongError
from tts_api.core.models import InputVariety

NEGATION = re.compile(r"\b(kei\w*|nicht|ke|nüt|nöd|nid|nit|ned|nie|ne\s+\w+\s+pas|non)\b", re.IGNORECASE)


def prepare_text(text: str, max_chars: int) -> str:
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        raise EmptyTextError("Text is empty after whitespace normalization.")
    if len(text) > max_chars:
        raise TextTooLongError(f"Text has {len(text)} characters; the limit is {max_chars}. Split it into sentences.")
    return text


def warnings_for(text: str, spoken: LocaleSpec, input_variety: InputVariety, safe_mode: bool) -> list[str]:
    """Non-blocking warnings returned in the X-TTS-Warnings header."""
    out = []
    if spoken.kind == "dialect":
        if input_variety == InputVariety.standard:
            out.append("standard-text-for-dialect: text is Standard German; it will not sound like dialect. "
                       "Translate it to dialect first, or use locale de-CH.")
        if not safe_mode and NEGATION.search(text):
            out.append("negation-in-dialect: dialect synthesis lost a negation in testing; consider safe_mode=true "
                       "for safety-critical sentences.")
    return out
