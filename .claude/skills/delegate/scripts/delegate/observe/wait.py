"""Waiting on runs: until each has ended, or until one needs attention that was not there when the wait began."""

from __future__ import annotations

import time

from delegate.registry import TERMINAL, find_run, resolve_runs_dir, update_meta, worker_alive
from delegate.util import now, timings

from .rows import attention, last_event_at, load
from .snapshot import snapshot_of


def failed(meta):
    """Ended without completing, with nothing of it still running — and not because someone stopped it."""
    return meta.get("state") in TERMINAL and meta.get("state") != "completed" and not worker_alive(meta) and not meta.get("stop_requested")


def keys(item):
    """What identifies an attention item that names messages (a turn that ended unanswered): its reason with each message; None for one that names none (a stall, a retry), whose reason alone says it."""
    return {f"{item['reason']}:{u}" for u in item["uuids"]} if item.get("uuids") else None


def claim(run_dir, meta, items):
    """The items of `items` that no wait has reported yet, marked reported on the run in the same step under its lock, so of two waits under way at once only one returns each — and a wait that returns an item always marked it."""
    wanted = set().union(*(keys(a) for a in items))
    if not wanted - set(meta.get("attention_reported") or []):
        return []
    won = set()

    def mark(m):
        done = set(m.get("attention_reported") or [])
        won.update(wanted - done)
        m["attention_reported"] = sorted(done | wanted)

    update_meta(run_dir, mark)
    # Each item as this wait won it: only the messages no wait reported before.
    out = []
    for a in items:
        mine = [u for u in a["uuids"] if f"{a['reason']}:{u}" in won]
        if mine:
            out.append({**a, "uuids": mine})
    return out


def wait(run_dirs, timeout=None):
    """Block until every run in `run_dirs` has ended, a new attention appears on any of them, one of several ends in failure, or `timeout` seconds pass. Returns (reason, {run_dir: [attention…]}) with reason `ended`, `attention`, `member_failed` or `timeout`.

    Attention already present when the wait begins does not end it, so waiting again waits for something new; in a wait on several runs, attention that names messages (a turn that ended unanswered) ends it once per message, live or ended, even when it came before the wait began, and never twice even for two waits under way at once; a stall counts afresh from the start of the wait. A failure ends a wait on several runs at once, since the others may be worth stopping or redirecting while they still run (a group whose codex member ran out of its limit) — each failure once: a wait that returns for it marks it reported on the run, so a failure that came between two waits, or before the first, is still returned by the next one, and none is returned twice, even by two waits under way at once."""
    t = timings()
    began = now()
    seen, seen_keys, failed_before = {}, {}, set()
    for d in run_dirs:
        meta, v = load(d)
        at_start = attention(meta, v, last_event_at(d, meta), began)
        seen[d] = {a["reason"] for a in at_start if a["reason"] != "stalled"}
        # For a single run, attention that names messages is new when it names a message it did not name when the wait began.
        seen_keys[d] = set().union(*(keys(a) or set() for a in at_start))
        if failed(meta) and meta.get("failure_reported"):
            failed_before.add(d)
    while True:
        at = now()
        ended = True
        fresh, newly_failed, candidates = {}, [], {}
        for d in run_dirs:
            meta, v = load(d)
            # A run whose worker still writes after its supervisor died has not ended.
            if meta.get("state") not in TERMINAL or worker_alive(meta):
                ended = False
            elif failed(meta) and d not in failed_before:
                newly_failed.append(d)
            current = attention(meta, v, last_event_at(d, meta), at, since=began)
            reasons = {a["reason"] for a in current}
            seen[d] &= reasons
            many = len(run_dirs) > 1
            # In a wait on several runs, attention that names messages is reported once per message, by whichever wait claims it first; the rest keeps the one-run rule: new since the wait began.
            new = [a for a in current if not keys(a) and a["reason"] not in seen[d]] if meta.get("state") not in TERMINAL else []
            if not many and meta.get("state") not in TERMINAL:
                new += [a for a in current if keys(a) and keys(a) - seen_keys[d]]
            tracked = [a for a in current if many and keys(a)]
            if tracked:
                candidates[d] = (meta, tracked)
            if new:
                fresh[d] = new
        if ended:
            return "ended", {}
        # Claimed only now, when this wait will return what it claims.
        for d, (meta, tracked) in candidates.items():
            won = claim(d, meta, tracked)
            if won:
                fresh[d] = fresh.get(d, []) + won
        if fresh:
            return "attention", fresh
        if newly_failed and len(run_dirs) > 1:
            claimed = []
            for d in newly_failed:
                # Checked and marked under the run's lock, so of two waits under way at once only one reports the failure.
                update_meta(d, lambda m, d=d: None if m.get("failure_reported") else (claimed.append(d), m.__setitem__("failure_reported", True)))
            failed_before.update(newly_failed)
            if claimed:
                return "member_failed", {}
        if timeout is not None and at - began >= timeout:
            return "timeout", {}
        time.sleep(max(t["poll"], 0.05))


def wait_ended(*, cwd, ref, runs_dir=None, on_attention=None):
    """Block until the run `ref` names has ended, whatever attention it needs meanwhile. `on_attention(items)` is called with each attention reason as it appears; a reason that lasts — one long stall — is reported once, and again only after it has cleared. Returns the ended run's `snapshot`."""
    run_dir = find_run(resolve_runs_dir(cwd, runs_dir), ref)
    t = timings()
    reported = set()
    while True:
        meta, v = load(run_dir)
        if meta.get("state") in TERMINAL and not worker_alive(meta):
            return snapshot_of(run_dir)
        current = attention(meta, v, last_event_at(run_dir, meta), now()) if meta.get("state") not in TERMINAL else []
        reasons = {a["reason"] for a in current}
        new = [a for a in current if a["reason"] not in reported]
        reported = reasons
        if new and on_attention:
            on_attention(new)
        time.sleep(max(t["poll"], 0.05))
