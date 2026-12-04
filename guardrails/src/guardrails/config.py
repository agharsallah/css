"""Settings of the guardrails. Each one has a default, so nothing has to be set.

The Apertus connection (LLM_BASE_URL, LLM_API_KEY) comes from the shared apertus-client, which reads the .env at
the repository root or in apertus-client/. Only what is specific to this module is here:

    GUARDRAILS_MODEL     Apertus model. Default: apertus-v1-5-70b (90 % on Yacine's eval set, 6 % over-blocking).
                         apertus-v1-5-8b is about 5x faster but blocks twice as many normal questions.
    GUARDRAILS_PROMPT    path to the prompt file. Default: guardrails/prompt.toml
    GUARDRAILS_FEWSHOT   Yacine's few-shot cases, used as worked examples. Default: Evals/fewshot.jsonl
    GUARDRAILS_TIMEOUT   seconds to wait for Apertus before giving up. Default: 20
    GUARDRAILS_FAIL_OPEN 1 = when Apertus is down or not configured, let messages through as PASS (rules only).
                         FOR LOCAL DEVELOPMENT ONLY. Default 0: fail closed, the verdict is HANDOVER.
"""

import os
from pathlib import Path

from apertus_client import MODEL_70B, load_dotenv

PROJECT_DIR = Path(__file__).resolve().parents[2]  # the guardrails/ folder
REPO_DIR = PROJECT_DIR.parent

load_dotenv()  # so the variables above can also be set in a .env file

MODEL = os.environ.get("GUARDRAILS_MODEL") or MODEL_70B
PROMPT_FILE = Path(os.environ.get("GUARDRAILS_PROMPT") or PROJECT_DIR / "prompt.toml")
# Only the few-shot split may go into a prompt; Evals/eval.jsonl is never shown to the model (honest scores).
FEWSHOT_FILE = Path(os.environ.get("GUARDRAILS_FEWSHOT") or REPO_DIR / "Evals" / "fewshot.jsonl")
# At most this many worked examples per behaviour label (0 = all of them). Fewer examples = fewer tokens per call.
FEWSHOT_PER_LABEL = int(os.environ.get("GUARDRAILS_FEWSHOT_PER_LABEL") or 0)
TIMEOUT_SECONDS = float(os.environ.get("GUARDRAILS_TIMEOUT") or 20)
# Fail closed by default: an unchecked message must never reach the Brain as PASS.
FAIL_OPEN = os.environ.get("GUARDRAILS_FAIL_OPEN", "0").strip().lower() in ("1", "true", "yes")
