"""Reading structured data out of a model's text answer."""

import json
import re
from typing import Any

from .errors import ResponseError


def extract_json(text: str) -> Any:
    """Read the JSON in a model answer, tolerating ```json fences and a sentence before or after it.

    Raises ResponseError if there is no valid JSON object or array in the text.
    """
    text = re.sub(r"```(?:json)?", "", text).strip()
    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    if not starts:
        raise ResponseError("no JSON in the model's answer")
    start = min(starts)
    end = text.rfind("}" if text[start] == "{" else "]")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ResponseError("the model's answer is not valid JSON") from exc
