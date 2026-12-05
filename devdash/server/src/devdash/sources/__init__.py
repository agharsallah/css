"""The registered sources, in start order (a source may read the ones before it). Adding a source: one file in this
folder (see base.py for the interface) and one line here.
"""

from __future__ import annotations

from .base import Context, Source
from .config import ConfigSource
from .errors import ErrorsSource
from .eval_runs import EvalRunsSource
from .git import GitSource
from .guard_eval import GuardEvalSource
from .health import HealthSource
from .knowledge_eval import KnowledgeEvalSource
from .logs import LogsSource
from .plan import PlanSource
from .traces import TracesSource

SOURCES: list[type[Source]] = [
    TracesSource,  # /api/traces: runs table, trace detail, sessions, stats, service map
    LogsSource,  # /api/logs: tail + error groups
    ErrorsSource,  # /api/errors: trace and log failures grouped by signature
    HealthSource,  # /api/health: every service's health, breakers
    EvalRunsSource,  # /api/evals: orchestrator evals, dialect suite, calibrations; list/compare/trends over all
    GuardEvalSource,  # guardrails-eval runs (index.json)
    KnowledgeEvalSource,  # knowledge-api retrieval eval results
    GitSource,  # /api/git
    ConfigSource,  # /api/config: services, prompts, judge, locales, responses, features
    PlanSource,  # /api/plan: E2E_PLAN.md
]

__all__ = ["SOURCES", "Context", "Source"]
