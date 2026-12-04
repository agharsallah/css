"""Prompt budget: keep every call within a configured size, cutting the least important context first.

Token counts are estimated from characters (`chars_per_token`, ~3.5 for German/French): the gateway has no
tokenizer endpoint, and an estimate that errs on the small side is enough to keep prompts short and fast.
Apertus has a 262k context, so the budget is about latency, cost and focus, not about the hard limit.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Budgeter:
    chars_per_token: float = 3.5

    def tokens(self, text: str) -> int:
        return int(len(text) / self.chars_per_token) + 1

    def chars(self, tokens: int) -> int:
        return int(tokens * self.chars_per_token)

    def fit_items(self, items: list[str], max_tokens: int, *, keep: str = "first") -> list[str]:
        """The longest run of items (whole items only) within max_tokens. keep="first" keeps the best-ranked
        (evidence sorted by relevance); keep="last" keeps the most recent (conversation turns)."""
        ordered = items if keep == "first" else list(reversed(items))
        out, used = [], 0
        for item in ordered:
            cost = self.tokens(item)
            if used + cost > max_tokens:
                break
            out.append(item)
            used += cost
        return out if keep == "first" else list(reversed(out))

    def clip(self, text: str, max_tokens: int) -> str:
        """Cut one text to max_tokens at a sentence or line boundary when possible."""
        limit = self.chars(max_tokens)
        if len(text) <= limit:
            return text
        cut = text[:limit]
        for sep in ("\n", ". ", " "):
            pos = cut.rfind(sep)
            if pos > limit * 0.6:
                return cut[: pos + 1].rstrip() + " …"
        return cut + " …"
