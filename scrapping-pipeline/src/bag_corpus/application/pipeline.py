"""The pipeline: the steps of one run, in order, each recorded as its own crawl_run under a parent run.

    pages -> press_releases -> css_pages -> documents -> export -> index

Each step takes a Postgres advisory lock named after it: when the nightly run and the daytime news run
overlap, the second one skips the busy step instead of doing the work twice. When the site becomes unavailable
(circuit breaker), the remaining network steps are skipped but export and index still run on what is stored.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import structlog

from bag_corpus.application.context import Context, StepResult
from bag_corpus.domain.ports import RunLog, SiteUnavailable

STEPS = ("pages", "press_releases", "css_pages", "documents", "export", "index")
NETWORK_STEPS = {"pages", "press_releases", "css_pages", "documents"}

log = structlog.get_logger(__name__)


@dataclass
class Step:
    name: str
    action: Callable[[Context], StepResult]


def run_pipeline(
    runs: RunLog, steps: Sequence[Step], *, trigger: str, params: dict, make_context: Callable[[int], Context],
    on_finish: Callable[[], None] | None = None,
) -> dict[str, StepResult]:
    parent = runs.start_run("pipeline", trigger=trigger, params=params)
    log.info("pipeline.start", run_id=parent, steps=[s.name for s in steps], trigger=trigger)
    results: dict[str, StepResult] = {}
    site_down = False
    try:
        for step in steps:
            if site_down and step.name in NETWORK_STEPS:
                results[step.name] = StepResult(status="skipped", note="site unavailable earlier in this run")
                continue
            if not runs.try_lock(step.name):
                results[step.name] = StepResult(status="skipped", note="another run holds this step")
                log.info("step.locked", step=step.name)
                continue
            if interrupted := runs.close_interrupted(step.name):
                log.warning("step.closed_interrupted_runs", step=step.name, runs=interrupted)
            run_id = runs.start_run(step.name, trigger=trigger, params=params, parent=parent)
            ctx = make_context(run_id)
            log.info("step.start", step=step.name, run_id=run_id)
            try:
                result = step.action(ctx)
            except SiteUnavailable as exc:
                site_down = True
                result = StepResult(status="aborted", note=str(exc))
                log.error("step.site_unavailable", step=step.name, error=str(exc))
            except Exception as exc:  # noqa: BLE001 - recorded on the run, the next step still runs
                result = StepResult(status="failed", note=f"{type(exc).__name__}: {exc}")
                log.exception("step.failed", step=step.name)
            except BaseException:                 # KeyboardInterrupt, SystemExit: close the run, then leave
                runs.finish_run(run_id, status="aborted", stats={}, error="interrupted")
                runs.unlock(step.name)
                raise
            # finished before unlocking: a run that takes the lock next never sees this one as interrupted
            runs.finish_run(run_id, status=result.status, stats=result.as_stats(),
                            error=result.note if result.status in ("failed", "aborted") else None)
            runs.unlock(step.name)
            log.info("step.done", step=step.name, run_id=run_id, status=result.status,
                     **{k: v for k, v in result.stats.items() if isinstance(v, int)})
            results[step.name] = result
    finally:
        statuses = {r.status for r in results.values()}
        overall = ("failed" if statuses & {"failed", "aborted"} else
                   "partial" if "partial" in statuses else
                   "skipped" if statuses <= {"skipped"} else "succeeded")
        runs.finish_run(parent, status=overall,
                        stats={name: {"status": r.status, **r.as_stats()} for name, r in results.items()})
        log.info("pipeline.done", run_id=parent, status=overall)
        if on_finish:
            on_finish()
    return results
