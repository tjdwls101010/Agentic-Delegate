"""`status`: the listing of a project's runs, or one run's full row."""

from __future__ import annotations

from delegate.engine import ENGINES
from delegate.registry import find_run, is_live, iter_runs, reap, resolve_runs_dir

from .group import group_status, groups_summary
from .rows import LISTING_ROWS, listing_row, run_row


def status(*, cwd, ref=None, group=None, runs_dir=None):
    registry = resolve_runs_dir(cwd, runs_dir)
    if ref:
        return run_row(find_run(registry, ref))
    if group:
        return group_status(registry, group)
    runs = iter_runs(registry)
    live, done = [], []
    for d, _ in runs:
        meta = reap(d)
        (live if is_live(meta) else done).append(d)
    shown = live + [d for d in done[::-1][:LISTING_ROWS] if d not in live]
    others = {d: m for d, m in runs if m.get("engine") not in ENGINES}
    rows = [run_row(d) for d in shown if d not in others]
    live_ids = {d.rsplit("/", 1)[-1] for d in live}
    rate = sorted((r["rate_limit"] for r in rows if r.get("rate_limit")), key=lambda x: x.get("observed_at") or 0)
    return {
        "registry": registry,
        "live": [r["run_id"] for r in rows if r["run_id"] in live_ids],
        "runs": [listing_row(r) for r in rows],
        "runs_truncated": max(0, len(done) - LISTING_ROWS),
        "groups": groups_summary(registry),
        "rate_limit": rate[-1] if rate else None,
        # Runs of an engine this version does not drive: listed by id, since nothing else of them can be read.
        "other_engine_runs": [{"run_id": m.get("run_id"), "engine": m.get("engine")} for m in others.values()],
    }
