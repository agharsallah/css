"""harvest_pages and harvest_press_releases against FakeSite and InMemoryCorpus."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from bag_corpus.application.harvest import harvest_pages, harvest_press_releases
from bag_corpus.domain.model import Language, PageKey, SourceKind
from bag_corpus.domain.ports import FetchDisallowed, NoContent, SiteUnavailable

from fakes import T0, FakeSite, InMemoryCorpus, make_hit, make_snapshot, run_step

DE = [Language.DE]


@pytest.fixture
def site() -> FakeSite:
    return FakeSite()


def sweep(corpus: InMemoryCorpus, site: FakeSite, settings, *, limit: int | None = None,  # noqa: ANN001
          marker: str | None = None, force: bool = False):  # noqa: ANN202
    return run_step(corpus, settings, "pages", lambda ctx: harvest_pages(
        ctx, site, corpus, corpus, langs=DE, limit=limit, force=force, site_marker=marker), site_marker=marker)


def publish_all(site: FakeSite, *snapshots) -> None:  # noqa: ANN002
    for snapshot in snapshots:
        site.publish(snapshot)


def page_key(external_id: str) -> PageKey:
    return PageKey(SourceKind.PAGE, external_id)


# ---------------------------------------------------------------- pages: versions
def test_first_sweep_stores_every_page_as_new(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1"))
    site.publish(make_snapshot("ld_2"))

    result = sweep(corpus, site, settings)

    assert result.status == "succeeded"
    assert (result.stats["discovered"], result.stats["new"], result.stats["complete"]) == (2, 2, 1)
    assert corpus.version_count(page_key("ld_1")) == 1


def test_second_sweep_with_identical_content_adds_no_version(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1"))
    sweep(corpus, site, settings)

    result = sweep(corpus, site, settings)

    assert (result.stats["unchanged"], result.stats["new"], result.stats["changed"]) == (1, 0, 0)
    assert corpus.version_count(page_key("ld_1")) == 1


def test_whitespace_only_change_adds_no_version(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1", markdown="# T\n\nBody.\n"))
    sweep(corpus, site, settings)
    site.publish(make_snapshot("ld_1", markdown="# T\n\n\n\nBody.   \n\n"))

    assert sweep(corpus, site, settings).stats["unchanged"] == 1


def test_content_change_creates_version_2(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1", markdown="# T\n\nOld advice.\n"))
    sweep(corpus, site, settings)
    site.publish(make_snapshot("ld_1", markdown="# T\n\nNew advice.\n"))

    result = sweep(corpus, site, settings)

    assert result.stats["changed"] == 1
    assert corpus.version_count(page_key("ld_1")) == 2
    [row] = corpus.export_rows()
    assert (row["version_no"], row["markdown"]) == (2, "# T\n\nNew advice.\n")


def test_raw_payload_is_kept_only_for_new_versions(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1", raw=b'{"v": 1}'))
    sweep(corpus, site, settings)
    sweep(corpus, site, settings)

    stored = list((settings.raw_dir / "pages").rglob("*.json.gz"))
    assert len(stored) == 1


# ---------------------------------------------------------------- pages: skipping an unchanged site
def test_sweep_is_skipped_when_site_marker_unchanged_since_last_complete_sweep(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1"))
    sweep(corpus, site, settings, marker="1796382589194")
    site.requests.clear()

    result = sweep(corpus, site, settings, marker="1796382589194")

    assert result.status == "skipped"
    assert site.requests == []


def test_sweep_runs_when_the_site_published_since(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1"))
    sweep(corpus, site, settings, marker="100")

    assert sweep(corpus, site, settings, marker="200").status == "succeeded"


def test_sweep_runs_when_the_last_sweep_with_that_marker_was_a_sample(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1"))
    sweep(corpus, site, settings, marker="100", limit=5)

    assert sweep(corpus, site, settings, marker="100").status == "succeeded"


def test_force_sweeps_an_unchanged_site(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1"))
    sweep(corpus, site, settings, marker="100")

    assert sweep(corpus, site, settings, marker="100", force=True).status == "succeeded"


# ---------------------------------------------------------------- pages: removals
def test_page_missing_for_threshold_complete_sweeps_is_tombstoned(corpus, site, settings) -> None:  # noqa: ANN001
    assert settings.removed_after_missing_runs == 2
    keep, gone = make_snapshot("ld_1"), make_snapshot("ld_2")
    site.publish(keep)
    site.publish(gone)
    sweep(corpus, site, settings)
    site.unpublish(gone)

    first_miss = sweep(corpus, site, settings)
    removed_after_first = corpus.is_removed(gone.key)
    second_miss = sweep(corpus, site, settings)

    assert (first_miss.stats["removed"], removed_after_first) == (0, False)
    assert second_miss.stats["removed"] == 1
    assert corpus.is_removed(gone.key) and not corpus.is_removed(keep.key)
    assert [r["external_id"] for r in corpus.export_rows()] == ["ld_1"]


def test_a_page_that_reappears_is_live_again(corpus, site, settings) -> None:  # noqa: ANN001
    page = make_snapshot("ld_1")
    site.publish(make_snapshot("ld_0"))
    site.publish(page)
    sweep(corpus, site, settings)
    site.unpublish(page)
    sweep(corpus, site, settings)
    sweep(corpus, site, settings)
    site.publish(page)

    sweep(corpus, site, settings)

    assert not corpus.is_removed(page.key)
    assert corpus.version_count(page.key) == 1


def test_sample_sweeps_never_tombstone(corpus, site, settings) -> None:  # noqa: ANN001
    keep, gone = make_snapshot("ld_1"), make_snapshot("ld_2")
    site.publish(keep)
    site.publish(gone)
    sweep(corpus, site, settings)
    site.unpublish(gone)

    sweep(corpus, site, settings, limit=10)
    sweep(corpus, site, settings, limit=10)
    result = sweep(corpus, site, settings, limit=10)

    assert "removed" not in result.stats
    assert result.stats["complete"] == 0
    assert not corpus.is_removed(gone.key)


def test_limit_applies_per_language(corpus, site, settings) -> None:  # noqa: ANN001
    publish_all(site, *(make_snapshot(f"ld_{lang}{i}", lang=lang) for lang in (Language.DE, Language.FR)
                         for i in range(3)))

    result = run_step(corpus, settings, "pages", lambda ctx: harvest_pages(
        ctx, site, corpus, corpus, langs=[Language.DE, Language.FR], limit=2))

    assert (result.stats["discovered"], result.stats["attempted"]) == (6, 4)


# ---------------------------------------------------------------- pages: failures
def test_no_content_and_disallowed_are_counted_not_errors(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1"))
    site.pages[("de", "listing")] = NoContent("a listing")
    site.pages[("de", "private")] = FetchDisallowed("robots.txt")
    site.pages[("de", "deleted")] = None

    result = sweep(corpus, site, settings)

    assert result.status == "succeeded"
    assert (result.stats["no_content"], result.stats["disallowed"], result.stats["not_found"]) == (1, 1, 1)
    assert result.stats["errors"] == 0


def test_a_failing_page_is_recorded_and_the_sweep_goes_on(corpus, site, settings) -> None:  # noqa: ANN001
    site.pages[("de", "a-broken")] = RuntimeError("collector answered 502")
    site.publish(make_snapshot("ld_1"))

    result = sweep(corpus, site, settings)

    assert result.status == "partial"
    assert result.stats["new"] == 1
    assert result.errors == [{"at": "https://www.bag.admin.ch/de/a-broken",
                              "error": "RuntimeError: collector answered 502"}]


def test_too_many_errors_suspend_removals(corpus, site, settings) -> None:  # noqa: ANN001
    gone = make_snapshot("ld_2")
    site.publish(make_snapshot("ld_1"))
    site.publish(gone)
    sweep(corpus, site, settings)
    site.unpublish(gone)
    site.pages[("de", "a-broken")] = RuntimeError("boom")

    sweep(corpus, site, settings)
    result = sweep(corpus, site, settings)

    assert result.note == "too many errors to judge removals: none recorded"
    assert not corpus.is_removed(gone.key)


def test_site_unavailable_stops_the_sweep(corpus, site, settings) -> None:  # noqa: ANN001
    site.pages[("de", "a")] = SiteUnavailable("25 failed requests")
    site.publish(make_snapshot("ld_b", slug="b"))

    with pytest.raises(SiteUnavailable):
        sweep(corpus, site, settings)
    assert ("page", "b") not in site.requests


def test_page_with_unknown_components_is_counted(corpus, site, settings) -> None:  # noqa: ANN001
    site.publish(make_snapshot("ld_1", metadata={"unknown_components": {"fancy-box": 1}}))

    assert sweep(corpus, site, settings).stats["pages_with_unknown_components"] == 1


# ---------------------------------------------------------------- press releases
def press(corpus: InMemoryCorpus, site: FakeSite, settings, **kwargs):  # noqa: ANN001, ANN202
    return run_step(corpus, settings, "press_releases",
                    lambda ctx: harvest_press_releases(ctx, site, corpus, corpus, langs=DE, **kwargs))


def release(external_id: str, *, updated_at: datetime, body: str = "Body.", **kwargs):  # noqa: ANN003, ANN201
    return make_snapshot(external_id, source=SourceKind.PRESS_RELEASE, source_updated_at=updated_at,
                         markdown=f"# PR\n\n{body}\n", **kwargs)


def test_new_press_release_is_fetched_and_stored(corpus, site, settings) -> None:  # noqa: ANN001
    site.hits[Language.DE] = [make_hit("bag_1", updated_at=T0)]
    site.releases["bag_1"] = release("bag_1", updated_at=T0)

    result = press(corpus, site, settings)

    assert (result.status, result.stats["listed"], result.stats["new"]) == ("succeeded", 1, 1)
    assert corpus.version_count(PageKey(SourceKind.PRESS_RELEASE, "bag_1")) == 1


def test_press_release_detail_is_not_refetched_when_updated_at_is_unchanged(corpus, site, settings) -> None:  # noqa: ANN001
    site.hits[Language.DE] = [make_hit("bag_1", updated_at=T0)]
    site.releases["bag_1"] = release("bag_1", updated_at=T0)
    press(corpus, site, settings)
    site.requests.clear()

    result = press(corpus, site, settings)

    assert result.stats["unchanged"] == 1
    assert ("press_release", "bag_1") not in site.requests


def test_edited_press_release_is_refetched_and_versioned(corpus, site, settings) -> None:  # noqa: ANN001
    site.hits[Language.DE] = [make_hit("bag_1", updated_at=T0)]
    site.releases["bag_1"] = release("bag_1", updated_at=T0)
    press(corpus, site, settings)
    edited = T0 + timedelta(hours=3)
    site.hits[Language.DE] = [make_hit("bag_1", updated_at=edited)]
    site.releases["bag_1"] = release("bag_1", updated_at=edited, body="Corrected figures.")

    result = press(corpus, site, settings)

    assert result.stats["changed"] == 1
    assert corpus.version_count(PageKey(SourceKind.PRESS_RELEASE, "bag_1")) == 2


def test_revoked_and_withdrawn_press_releases_are_not_stored(corpus, site, settings) -> None:  # noqa: ANN001
    site.hits[Language.DE] = [make_hit("bag_1"), make_hit("bag_2")]
    site.releases["bag_1"] = release("bag_1", updated_at=T0, metadata={"revoked": True})
    site.releases["bag_2"] = None

    result = press(corpus, site, settings)

    assert (result.stats["revoked"], result.stats["not_found"], result.stats["new"]) == (1, 1, 0)
    assert list(corpus.export_rows()) == []


def test_first_press_run_backfills_then_later_runs_overlap_the_last_start(corpus, site, settings) -> None:  # noqa: ANN001
    press(corpus, site, settings)
    first_start = corpus.last_run("press_releases")["started_at"]

    press(corpus, site, settings)

    assert site.since_requested == [datetime(2000, 1, 1, tzinfo=UTC), first_start - timedelta(days=14)]


def test_press_release_limit_applies_per_language(corpus, site, settings) -> None:  # noqa: ANN001
    site.hits[Language.DE] = [make_hit(f"bag_{i}") for i in range(5)]
    site.releases.update({f"bag_{i}": release(f"bag_{i}", updated_at=T0) for i in range(5)})

    assert press(corpus, site, settings, limit=2).stats["listed"] == 2


def test_failing_press_release_is_an_error_not_an_abort(corpus, site, settings) -> None:  # noqa: ANN001
    site.hits[Language.DE] = [make_hit("bag_1"), make_hit("bag_2")]
    site.releases["bag_1"] = RuntimeError("press release answered 500")
    site.releases["bag_2"] = release("bag_2", updated_at=T0)

    result = press(corpus, site, settings)

    assert (result.status, result.stats["errors"], result.stats["new"]) == ("partial", 1, 1)
