"""Read the data a Nuxt page ships in ``<script id="__NUXT_DATA__">`` (the ``devalue`` format).

devalue flattens a value graph into one array: index 0 is the root, containers hold indexes into the array,
negative numbers are sentinels (undefined, NaN, …), and ``["Reactive", i]``-style pairs wrap a value.
"""

from __future__ import annotations

import json
import re
from typing import Any

_SCRIPT = re.compile(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', re.S)
_WRAPPERS = {"Reactive", "ShallowReactive", "Ref", "ShallowRef", "EmptyRef", "EmptyShallowRef", "NuxtError"}
_SENTINELS = {-1: None, -2: None, -3: float("nan"), -4: float("inf"), -5: float("-inf"), -6: -0.0}


class NuxtPayloadError(ValueError):
    pass


def extract_payload(html: str) -> Any:
    match = _SCRIPT.search(html)
    if not match:
        raise NuxtPayloadError("no __NUXT_DATA__ script in the page")
    try:
        flat = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise NuxtPayloadError(f"__NUXT_DATA__ is not JSON: {exc}") from exc
    return decode(flat)


def decode(flat: list) -> Any:
    if not isinstance(flat, list) or not flat:
        raise NuxtPayloadError("devalue payload must be a non-empty array")
    memo: dict[int, Any] = {}

    def resolve(index: Any) -> Any:
        if not isinstance(index, int) or isinstance(index, bool):
            return index
        if index < 0:
            return _SENTINELS.get(index)
        if index in memo:
            return memo[index]
        value = flat[index]
        if isinstance(value, list):
            if value and isinstance(value[0], str):
                tag = value[0]
                if tag in _WRAPPERS:
                    memo[index] = resolve(value[1]) if len(value) > 1 else None
                    return memo[index]
                if tag in ("Date", "RegExp", "BigInt"):
                    memo[index] = value[1] if len(value) > 1 else None
                    return memo[index]
                if tag == "Set":
                    out_set: list = []
                    memo[index] = out_set
                    out_set.extend(resolve(i) for i in value[1:])
                    return out_set
                if tag == "Map":
                    out_map: dict = {}
                    memo[index] = out_map
                    items = value[1:]
                    for k, v in zip(items[::2], items[1::2], strict=False):
                        out_map[str(resolve(k))] = resolve(v)
                    return out_map
            out: list = []
            memo[index] = out
            out.extend(resolve(i) for i in value)
            return out
        if isinstance(value, dict):
            obj: dict = {}
            memo[index] = obj
            for k, v in value.items():
                obj[k] = resolve(v)
            return obj
        memo[index] = value
        return value

    return resolve(0)


def find_documents(payload: Any) -> list[dict]:
    """Every dict that looks like a Livingdocs document: ``metadata`` (dict) and ``content`` (list of components)."""
    found: list[dict] = []
    seen: set[int] = set()

    def walk(node: Any) -> None:
        if id(node) in seen:
            return
        if isinstance(node, dict):
            seen.add(id(node))
            content = node.get("content")
            if isinstance(node.get("metadata"), dict) and isinstance(content, list) and any(
                isinstance(c, dict) and "identifier" in c for c in content
            ):
                found.append(node)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            seen.add(id(node))
            for v in node:
                walk(v)

    walk(payload)
    return found
