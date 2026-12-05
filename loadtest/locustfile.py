"""Voicebot traffic: most users ask one of a few dozen frequent questions, some ask something new.

    uv run locust -f locustfile.py --headless -u 50 -r 10 -t 60s --host http://127.0.0.1:8040 --csv results/run

FREQUENT_SHARE (default 0.8) of the questions come from the 50 most common Evals questions (Standard German, as
privacy-filter and guardrails hand them on); the rest are made unique, so they always miss the cache.
"""

from __future__ import annotations

import json
import os
import random
import uuid
from pathlib import Path

from locust import HttpUser, between, task

CASES = Path(__file__).resolve().parent.parent / "Evals" / "all_cases.jsonl"
FREQUENT_SHARE = float(os.environ.get("FREQUENT_SHARE", "0.8"))
LOCALES = ["de-CH", "de-CH", "de-CH", "fr-CH", "it-CH", "en"]


def frequent_questions(n: int = 50) -> list[str]:
    out = []
    for line in CASES.read_text(encoding="utf-8").splitlines():
        case = json.loads(line) if line.strip() else None
        if case and case.get("difficulty") == "common" and not case.get("multi_turn"):
            t = case["turns"][0]
            if t.get("behaviour") in ("ANSWER", "GUIDE"):
                out.append(t.get("std_de") or t["user"])
    return out[:n]


QUESTIONS = frequent_questions()
PASS = {"verdict": "PASS", "injection_suspected": False, "rule": "apertus", "llm_checked": True}


class Caller(HttpUser):
    wait_time = between(1, 3)  # a person reads / listens between questions

    @task
    def ask(self) -> None:
        frequent = random.random() < FREQUENT_SHARE
        text = random.choice(QUESTIONS) if frequent else f"{random.choice(QUESTIONS)} (Fall {uuid.uuid4().hex[:6]})"
        self.client.post("/v1/answer", name="/v1/answer [frequent]" if frequent else "/v1/answer [new]",
                         json={"text": text, "locale": "de-CH", "guard": PASS, "channel": "text"})
