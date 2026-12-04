"""run_pipeline: per-step runs and locks, the circuit breaker's effect on later steps, and the parent status."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from bag_corpus.application.context import Context, StepResult
from bag_corpus.application.pipeline import Step, run_pipeline
from bag_corpus.domain.ports import SiteUnavailable

from fakes import InMemoryCorpus, make_context

ALL = ("pages", "press_releases", "documents", "export", "index")


def ok(status: str = "succeeded") -> Callable[[Context], StepResult]:
    def action(ctx: Context) -> StepResult:
        return StepResult(status=status)
    return action


def raising(exc: Exception) -> Callable[[Context], StepResult]:
    def action(ctx: Context) -> StepResult:
        raise exc
    return action


def run(corpus: InMemoryCorpus, settings, steps: list[Step], **kwargs) -> dict[str, StepResult]:  # noqa: ANN001, ANN003
    return run_pipeline(corpus, steps, trigger="test", params={"x": 1},
                        make_context=lambda run_id: make_context(settings, run_id), **kwargs)


def parent_run(corpus: InMemoryCorpus) -> dict:
    [parent] = [r for r in corpus.runs.values() if r["kind"] == "pipeline"]
    return parent


def statuses(results: dict[str, StepResult]) -> dict[str, str]:
    return {name: r.status for name, r in results.items()}


def test_each_step_runs_as_a_child_run_of_the_pipeline(corpus, settings) -> None:  # noqa: ANN001
    seen: list[int] = []

    def record(ctx: Context) -> StepResult:
        seen.append(ctx.run_id)
        return StepResult(status="succeeded", stats={"pages": 3})

    run(corpus, settings, [Step("pages", record), Step("export", ok())])

    parent = parent_run(corpus)
    children = [r for r in corpus.runs.values() if r["parent_run_id"] == parent["id"]]
    assert [(r["kind"], r["status"]) for r in children] == [("pages", "succeeded"), ("export", "succeeded")]
    assert seen == [children[0]["id"]]
    assert children[0]["stats"] == {"pages": 3}
    assert parent["status"] == "succeeded"
    assert parent["stats"]["pages"] == {"status": "succeeded", "pages": 3}


def test_a_step_locked_by_another_run_is_skipped(corpus, settings) -> None:  # noqa: ANN001
    corpus.hold_lock_elsewhere("pages")

    results = run(corpus, settings, [Step("pages", raising(AssertionError("must not run"))), Step("export", ok())])

    assert statuses(results) == {"pages": "skipped", "export": "succeeded"}
    assert results["pages"].note == "another run holds this step"
    assert [r["kind"] for r in corpus.runs.values()] == ["pipeline", "export"]


def test_step_locks_are_released_even_when_a_step_fails(corpus, settings) -> None:  # noqa: ANN001
    run(corpus, settings, [Step("pages", raising(ValueError("boom"))), Step("export", ok())])

    assert not corpus.holds_lock("pages") and not corpus.holds_lock("export")


def test_site_unavailable_skips_later_network_steps_but_export_and_index_still_run(corpus, settings) -> None:  # noqa: ANN001
    steps = [Step("pages", raising(SiteUnavailable("25 failed requests in a row"))),
             Step("press_releases", raising(AssertionError("must not run"))),
             Step("documents", raising(AssertionError("must not run"))),
             Step("export", ok()), Step("index", ok())]

    results = run(corpus, settings, steps)

    assert statuses(results) == {"pages": "aborted", "press_releases": "skipped", "documents": "skipped",
                                 "export": "succeeded", "index": "succeeded"}
    assert results["press_releases"].note == "site unavailable earlier in this run"
    pages_run = next(r for r in corpus.runs.values() if r["kind"] == "pages")
    assert (pages_run["status"], pages_run["error"]) == ("aborted", "25 failed requests in a row")
    assert parent_run(corpus)["status"] == "failed"


def test_a_failing_step_is_recorded_and_the_next_step_still_runs(corpus, settings) -> None:  # noqa: ANN001
    results = run(corpus, settings, [Step("pages", raising(KeyError("slug"))), Step("press_releases", ok())])

    assert statuses(results) == {"pages": "failed", "press_releases": "succeeded"}
    assert results["pages"].note == "KeyError: 'slug'"
    assert parent_run(corpus)["status"] == "failed"


@pytest.mark.parametrize(("step_statuses", "overall"), [
    (["succeeded", "succeeded"], "succeeded"),
    (["succeeded", "partial"], "partial"),
    (["skipped", "succeeded"], "succeeded"),
    (["skipped", "skipped"], "skipped"),
    (["partial", "failed"], "failed"),
])
def test_parent_status_aggregates_the_steps(corpus, settings, step_statuses: list[str], overall: str) -> None:  # noqa: ANN001
    steps = [Step(name, ok(status)) for name, status in zip(ALL, step_statuses, strict=False)]

    run(corpus, settings, steps)

    assert parent_run(corpus)["status"] == overall


def test_on_finish_runs_after_the_parent_run_is_closed(corpus, settings) -> None:  # noqa: ANN001
    seen: list[str] = []

    run(corpus, settings, [Step("export", ok())], on_finish=lambda: seen.append(parent_run(corpus)["status"]))

    assert seen == ["succeeded"]


def test_a_step_closes_runs_a_dead_process_left_running(corpus, settings) -> None:  # noqa: ANN001
    dead = corpus.start_run("pages", trigger="test", params={})

    run(corpus, settings, [Step("pages", ok())])

    assert corpus.runs[dead]["status"] == "aborted"


def test_an_interrupted_step_closes_its_run_and_releases_its_lock(corpus, settings) -> None:  # noqa: ANN001
    with pytest.raises(KeyboardInterrupt):
        run(corpus, settings, [Step("pages", raising(KeyboardInterrupt()))])

    [pages] = [r for r in corpus.runs.values() if r["kind"] == "pages"]
    assert pages["status"] == "aborted" and not corpus.holds_lock("pages")
    assert parent_run(corpus)["status"] != "running"
