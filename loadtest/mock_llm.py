"""An OpenAI-compatible stand-in for Apertus, with a configurable latency, for load tests.

The pipeline's own cost (routing, retrieval, checks, memory, JSON) is measured without hammering the shared
Apertus gateway. MOCK_LLM_LATENCY_MS (default 1500) is per call; the answer-engine makes 2 calls per question
(understand, compose), 3 for a dialect. The real per-call latency is in results/README (from live traces).

    uv run uvicorn mock_llm:app --port 8099 --workers 4
"""

from __future__ import annotations

import asyncio
import json
import os
import random

from fastapi import FastAPI, Request

app = FastAPI()
LATENCY = float(os.environ.get("MOCK_LLM_LATENCY_MS", "1500")) / 1000
JITTER = float(os.environ.get("MOCK_LLM_JITTER", "0.3"))

UNDERSTAND = {"standalone_question": "Was ist die Franchise?", "behaviour": "ANSWER", "slots": {},
              "queries": ["Franchise Selbstbehalt"], "simplify": False}
COMPOSE = {"behaviour": "ANSWER",
           "display_text": "Die Franchise ist der Betrag, den Sie pro Kalenderjahr zuerst selbst bezahlen [1]. "
                           "Danach zahlen Sie 10 % Selbstbehalt, höchstens CHF 700 pro Jahr [1].",
           "speech_text": "Die Franchise ist der Betrag, den Sie pro Jahr zuerst selbst bezahlen. Danach zahlen "
                          "Sie zehn Prozent Selbstbehalt, höchstens 700 Franken pro Jahr.",
           "citations": [1], "follow_up_question": None, "next_step": {"type": "none", "label": ""},
           "uncertainty": None}
DIALECT = {"speech_text": "D Franchise isch dr Betrag, wo Dir pro Joor zerscht sälber zaalet."}


def step_of(body: dict) -> str:
    first = body["messages"][0]["content"]
    if "Task: understand" in first:
        return "understand"
    if "Task: say it in Swiss German" in first:
        return "dialect"
    return "compose"


@app.post("/v1/chat/completions")
async def chat(request: Request) -> dict:
    body = await request.json()
    await asyncio.sleep(max(0.0, LATENCY * (1 + random.uniform(-JITTER, JITTER))))
    content = {"understand": UNDERSTAND, "dialect": DIALECT}.get(step_of(body), COMPOSE)
    return {"model": body.get("model", "mock"), "choices": [
        {"message": {"role": "assistant", "content": json.dumps(content, ensure_ascii=False)},
         "finish_reason": "stop"}], "usage": {"prompt_tokens": 1000, "completion_tokens": 120, "total_tokens": 1120}}
