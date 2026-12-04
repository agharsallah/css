"""Use cases: collect CMS pages and press releases, keeping a version whenever their content changes."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from bag_corpus.application.context import Context, StepResult
from bag_corpus.domain.model import ChangeKind, Language, PageKey, PageLocator, PageSnapshot, SourceKind
from bag_corpus.domain.ports import (
    FetchDisallowed,
    NoContent,
    PageRepository,
    PageSource,
    RunLog,
    SiteGateway,
    SiteUnavailable,
)

PROGRESS_EVERY = 100


def _store_raw(ctx: Context, snapshot: PageSnapshot, kind: str):  # noqa: ANN202
    ext = snapshot.raw_format or "json"
    return lambda: ctx.blobs.put(snapshot.raw, kind=kind, extension=ext) if snapshot.raw else (None, None)


def _limit_per_language(locators: list[PageLocator], limit: int) -> list[PageLocator]:
    taken: dict[Language, int] = {}
    out = []
    for loc in locators:
        if taken.get(loc.lang, 0) < limit:
            out.append(loc)
            taken[loc.lang] = taken.get(loc.lang, 0) + 1
    return out


def harvest_pages(
    ctx: Context, site: PageSource, repo: PageRepository, runs: RunLog, *,
    langs: Sequence[Language], limit: int | None = None, force: bool = False, site_marker: str | None = None,
    step: str = "pages", source: SourceKind = SourceKind.PAGE,
) -> StepResult:
    """Fetch every page of the inventory once. A complete sweep (no ``limit``) also tombstones pages that the
    site no longer lists for ``removed_after_missing_runs`` sweeps in a row. When the site has published
    nothing since the last complete sweep, the run stops after one request. When discovery already knows a
    page's id and last change (a sitemap's lastmod) and the stored version has that date, the page is not
    fetched again (``force`` fetches everything)."""
    log = ctx.log.bind(step=step)
    result = StepResult(status="succeeded")
    last = runs.last_run(step)
    if (not force and limit is None and site_marker and last and last.get("site_marker") == site_marker
            and (last.get("stats") or {}).get("complete")):
        result.status = "skipped"
        result.note = f"site unchanged since run {last['id']} (lastPublish {site_marker})"
        log.info("pages.skipped_unchanged_site", since_run=last["id"])
        return result

    locators = site.page_locators(langs)
    result.stats["discovered"] = len(locators)
    if limit is not None:
        locators = _limit_per_language(locators, limit)
    complete = limit is None
    result.stats["attempted"] = len(locators)

    for n, loc in enumerate(locators, 1):
        if not force and loc.hint_id and loc.hint_updated_at:
            key = PageKey(source, loc.hint_id)
            if repo.current_source_updated_at(key) == loc.hint_updated_at:
                repo.touch(key, run_id=ctx.run_id)
                result.stats["not_modified"] += 1
                ctx.progress(n, len(locators), phase=step, **result.stats)
                continue
        try:
            snapshot = site.fetch_page(loc)
        except SiteUnavailable:
            raise
        except NoContent:
            result.stats["no_content"] += 1
            continue
        except FetchDisallowed:
            result.stats["disallowed"] += 1
            continue
        except Exception as exc:  # noqa: BLE001 - one bad page must not stop the sweep
            result.error(loc.url, exc)
            continue
        if snapshot is None:
            result.stats["not_found"] += 1
            continue
        saved = repo.save_snapshot(snapshot, run_id=ctx.run_id, store_raw=_store_raw(ctx, snapshot, "pages"))
        result.stats[saved.change.value] += 1
        if saved.change is not ChangeKind.UNCHANGED:
            log.info(f"page.{saved.change.value}", key=str(snapshot.key), url=snapshot.url, version=saved.version_no)
        if snapshot.metadata.get("unknown_components"):
            result.stats["pages_with_unknown_components"] += 1
        ctx.progress(n, len(locators), phase=step, **result.stats)
        if n % PROGRESS_EVERY == 0:
            log.info(f"{step}.progress", done=n, total=len(locators), **{k: v for k, v in result.stats.items()
                                                                       if isinstance(v, int)})

    attempted = len(locators)
    error_ratio = result.stats["errors"] / attempted if attempted else 0
    if complete and attempted and error_ratio < 0.02:
        removed = repo.mark_missing(source, run_id=ctx.run_id, langs=langs,
                                    threshold=ctx.settings.removed_after_missing_runs)
        result.stats["removed"] = len(removed)
        for key in removed:
            log.info("page.removed", key=str(key))
    elif complete:
        result.note = "too many errors to judge removals: none recorded"
    result.status = result.final_status(attempted=attempted)
    result.stats["complete"] = int(complete and result.status == "succeeded")
    return result


def harvest_press_releases(
    ctx: Context, site: SiteGateway, repo: PageRepository, runs: RunLog, *,
    langs: Sequence[Language], since: datetime | None = None, limit: int | None = None,
) -> StepResult:
    """List BAG's press releases newer than the last run (minus an overlap for late edits) and store new or
    edited ones. The first run backfills from ``news_backfill_since``."""
    log = ctx.log.bind(step="press_releases")
    result = StepResult(status="succeeded")
    if since is None:
        last = runs.last_run("press_releases", statuses=("succeeded", "partial"))
        if last:
            since = last["started_at"] - timedelta(days=ctx.settings.news_overlap_days)
        else:
            since = datetime.fromisoformat(ctx.settings.news_backfill_since).replace(tzinfo=UTC)
    result.stats["since"] = since.isoformat()  # type: ignore[assignment]
    attempted = 0
    for lang in langs:
        for n, hit in enumerate(site.press_releases(lang, since)):
            if limit is not None and n >= limit:
                break
            attempted += 1
            result.stats["listed"] += 1
            key = PageKey(SourceKind.PRESS_RELEASE, hit.external_id)
            if hit.updated_at and repo.current_source_updated_at(key) == hit.updated_at:
                repo.touch(key, run_id=ctx.run_id)
                result.stats[ChangeKind.UNCHANGED.value] += 1
                continue
            try:
                snapshot = site.fetch_press_release(hit)
            except SiteUnavailable:
                raise
            except Exception as exc:  # noqa: BLE001
                result.error(f"{hit.lang}/{hit.external_id}", exc)
                continue
            if snapshot is None:
                result.stats["not_found"] += 1
                continue
            if snapshot.metadata.get("revoked"):
                result.stats["revoked"] += 1
                continue
            saved = repo.save_snapshot(snapshot, run_id=ctx.run_id,
                                       store_raw=_store_raw(ctx, snapshot, "press_releases"))
            result.stats[saved.change.value] += 1
            if saved.change is not ChangeKind.UNCHANGED:
                log.info(f"press_release.{saved.change.value}", key=str(snapshot.key), title=snapshot.title[:80])
            ctx.progress(attempted, None, phase=f"press releases ({lang.value})", **result.stats)
            if attempted % PROGRESS_EVERY == 0:
                log.info("press_releases.progress", lang=lang.value, done=attempted)
    result.status = result.final_status(attempted=attempted)
    return result
