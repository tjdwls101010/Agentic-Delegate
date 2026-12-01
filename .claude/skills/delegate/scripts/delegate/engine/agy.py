"""The Antigravity engine: an `agy` stream-json session per run, the prompt written to stdin through the run's inbox, stdin closed once every message written has its result, and a conversation id that agy names at init. Owns how a turn's settings are resolved and re-sent (a resumed conversation keeps none of them), which result answers the run (only a SUCCESS one: an ERROR result that ends a session can carry an earlier turn's answer), and how its events read as a header, a status row and log lines.

A tool call that needs an approval nobody can give is auto-denied and ends the turn there, with SUCCESS and no answer; such a turn is `possibly_blocked`. Whether a failure was the account's limit is not decided here: agy's words for a used-up limit have not been captured, so such a run is `failed`, and its header shows the model's group as `/usage` read it right after.
"""

from __future__ import annotations

import os
import re
import threading
import uuid as uuidlib
from pathlib import Path

from delegate.agy_cli import EFFORTS, EXPECTED_PERMISSION, PROFILES, VERIFIED_VERSION, VERSION_FLOOR, VERSION_FLOOR_TEXT, agy_version, blocked_turns, build_argv, conversation_id, encode_user_message, log_rows, model_list, profile_exceptions, read_events, render_rows, settings_summary, summarize, turn_text, usage, user_deny_rules, user_settings, version_floor_check
from delegate.claude_cli import PARENT_IDENTITY
from delegate.errors import Refusal
from delegate.git import add_detached
from delegate.registry import TERMINAL, close, enqueue, is_live, newest_on, read_meta, reap, registry_args, supervisor_alive, take, update_meta, worker_alive
from delegate.util import invocation, iso, now, timings

from .stdin import StdinWriter

NAME = "agy"
# What the engine calls the conversation a run continues, in messages.
NOUN = "conversation"
# Whether a run can ask for a priority service tier (`--priority`).
TAKES_PRIORITY = False
STDIN = "pipe"
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
FILES_NOTE = "files_changed lists the paths agy's write and edit steps finished without an error; files a shell command wrote are not in it, and an absolute path outside the directory can be agy's own plan artifact"
BLOCKED_NOTE = "a tool call needing approval was auto-denied and ended the turn with no answer; read permission_denials, and decide by the action denied and what the work needs"


# -- settings -----------------------------------------------------------------


def read_schema(path, command):
    import json

    p = Path(path).expanduser()
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except OSError as e:
        raise Refusal(f"--schema {path}: {e.strerror or e}", arguments=True, help=f"{command} --help")
    except ValueError as e:
        raise Refusal(f"--schema {path} is not JSON: {e}", arguments=True, help=f"{command} --help")
    if not isinstance(obj, dict):
        raise Refusal(f"--schema {path} must hold a JSON object", arguments=True, help=f"{command} --help")
    return json.dumps(obj, ensure_ascii=False)


def check_model_effort(model, effort, models, command):
    """Refuse a model or effort agy does not offer, as `agy models` lists them: a model slug that takes efforts needs one of them (or a slug that carries one), an effort-carrying slug takes no other effort, a model that takes none takes no --effort. Nothing is checked when the list cannot be read."""
    if not models or not model:
        return
    for m in models:
        if model in m["slugs"]:
            carried = m["efforts"][m["slugs"].index(model)]
            if effort and effort != carried:
                raise Refusal(f"model {model!r} carries effort {carried!r}; --effort {effort} conflicts with it", arguments=True, help=f"{command} --help", model=model, hint=f"pass --model {m['model']} --effort {effort}, or drop --effort")
            return
        if model == m["model"]:
            if m["efforts"] and not effort:
                raise Refusal(f"--effort is required for {model!r}, which takes {', '.join(m['efforts'])}: there is no default effort", arguments=True, help=f"{command} --help", valid_efforts=m["efforts"])
            if m["efforts"] and effort not in m["efforts"]:
                raise Refusal(f"model {model!r} does not take effort {effort!r}", arguments=True, help=f"{command} --help", valid_efforts=m["efforts"])
            if not m["efforts"] and effort:
                raise Refusal(f"model {model!r} takes no effort; drop --effort", arguments=True, help=f"{command} --help", model=model)
            return
    raise Refusal(f"unknown model {model!r}: not one `agy models` lists", arguments=True, help=f"{command} --help", known_models=sorted({m["model"] for m in models} | {s for m in models for s in m["slugs"]}), hint="`models --engine agy` lists each model with its efforts")


def settings(flags, record=None, *, command="start", cwd=None):
    """The settings for one turn: each from the flags, else from the conversation's last recorded run, and for a new conversation or one the registry never saw from the flags alone — there is no default model or effort. A model taken up now is checked against `agy models` with its effort; one inherited is not, so a model gone from the list cannot block resuming an old conversation. A new --model does not inherit the recorded effort: the new model's rule applies."""
    if flags.get("priority"):
        raise Refusal("--priority is a codex setting; agy has no service tier to request", arguments=True, help=f"{command} --help")
    record = record or {}
    resume = bool(flags.get("resume"))
    out = {"engine": NAME}
    out["profile"] = flags.get("profile") or record.get("profile")
    if not out["profile"]:
        if resume and not record:
            raise Refusal("this conversation is not in the registry, so its profile is unknown; pass --profile", arguments=True, help="resume --help")
        out["profile"] = "write"
    if out["profile"] not in PROFILES:
        raise Refusal(f"unknown profile {out['profile']!r}", arguments=True, help=f"{command} --help")
    out["model"] = flags.get("model") or record.get("model")
    new_model = bool(flags.get("model")) and flags.get("model") != record.get("model")
    out["effort"] = flags.get("effort") or (None if new_model else record.get("effort"))
    if not out["model"]:
        why = "this conversation is not in the registry and agy keeps no model for it" if resume else "there is no default model"
        raise Refusal(f"--model is required: {why}; `agy models` lists them", arguments=True, help=f"{command} --help")
    if out["effort"] and out["effort"] not in EFFORTS:
        raise Refusal(f"effort {out['effort']!r} is not one agy takes: {', '.join(EFFORTS)}", arguments=True, help=f"{command} --help", valid_efforts=list(EFFORTS))
    if flags.get("model") or flags.get("effort"):
        check_model_effort(out["model"], out["effort"], model_list(), command)
    out["schema_text"] = read_schema(flags["schema"], command) if flags.get("schema") else record.get("schema_text")
    out["changed"] = {k: record[k] for k in ("profile", "model", "effort") if record and record.get(k) and record.get(k) != out[k]}
    return out


def check_installed():
    problem = version_floor_check()
    if problem:
        raise Refusal(problem)


def new_native_id():
    """An agy conversation id is chosen by agy and reported at init."""
    return None


def check_native_id(ref):
    if not UUID.match(ref or ""):
        raise Refusal(f"{ref!r} is not an agy conversation id (a UUID), so there is no conversation to resume", arguments=True, help="resume --help")


def discover_native_id(run_dir):
    events, _ = read_events(Path(run_dir) / "events.jsonl")
    return conversation_id(events)


def unregistered_note():
    return "this conversation was not in the registry; it now runs under the profile, model and effort you gave, recorded from now on"


def worktree_plan(repo, name, base, main):
    """A group member's checkout as this skill cuts it, as for codex: detached at `<run>/wt` from `base` when the run is published."""
    return {"engine": NAME, "name": name, "path": None, "branch": None, "base": base, "repo": repo, "main": main}


def worktree_taken(plan):
    return None


def prepare(meta, prompt, *, group_info=None, worktree_info=None, origin=None):
    """(argv, the first message's text). A fresh group member's checkout is cut here, under the publish lock. The profile's settings are written into every turn's argv, the user's deny rules with them for read-only."""
    s = meta["settings"]
    run_dir = Path(meta["run_dir"])
    wt = meta.get("worktree")
    if wt and meta["kind"] == "start" and not wt.get("path"):
        path = run_dir / "wt"
        ok, err = add_detached(wt["repo"], path, wt["base"])
        if not ok:
            raise Refusal(f"could not create the checkout for this member: {err}", base=wt["base"], path=str(path))
        meta["worktree"] = {**wt, "path": str(path)}
        meta["cwd"] = meta["launch_cwd"] = str(path)
        if worktree_info is not None:
            worktree_info = {**worktree_info, "path": str(path)}
    schema_path = None
    if s.get("schema_text") is not None:
        schema_path = run_dir / "schema.json"
        schema_path.write_text(s["schema_text"], encoding="utf-8")
    deny = (user_deny_rules() or []) if s["profile"] == "read-only" else ()
    argv = build_argv(s, conversation=meta.get("native_id") if meta["kind"] == "resume" else None, schema_path=schema_path, user_deny=deny)
    return argv, turn_text(prompt, group=group_info, worktree=worktree_info)


def extra_meta(cwd, s):
    # The inbox takes a message only while stdin is open; the first message goes in through it.
    return {"stdin_open": True, "messages": [], "profile_exceptions": profile_exceptions(s["profile"])}


def after_publish(run_dir, text, prompt):
    enqueue(run_dir, str(uuidlib.uuid4()), text, kind="prompt", head=prompt)


def started(meta):
    return bool(meta.get("init"))


def not_started_note():
    return "agy has not reported its init yet — a resumed conversation can take a minute; `status --run` shows why if it fails"


def reply_fields(meta):
    init = meta.get("init") or {}
    return {"permission_mode": init.get("permission_mode"), "mode_mismatch": meta.get("mode_mismatch"), "profile_exceptions": meta.get("profile_exceptions") or [], "model": meta["settings"].get("model"), "cwd": init.get("cwd") or meta["cwd"]}


def live_instead(run_id, meta, runs_dir):
    """What to do instead of starting another run on a conversation that has a live one: send to it while its stdin is open; otherwise wait for it, or stop it first."""
    extra = registry_args(runs_dir)
    if meta.get("state") in ("starting", "running") and meta.get("stdin_open") and supervisor_alive(meta):
        return {"instead": invocation("send", run_id, "<message>", *extra), "why": "the run is live and still reads messages: one sent now runs as its next turn"}
    return {"instead": invocation("result", "--run", run_id, "--wait", *extra), "or": f"{invocation('stop', '--run', run_id, *extra)}, then resume", "why": "two sessions on one conversation would mix their turns; wait for this one, or stop it (the conversation stays resumable) and resume"}


SEND_LIMIT = 16


def send_instead(run_id, meta, runs_dir):
    """What to do instead of a send the run cannot take: never pointing back at send unless another run of the conversation is live and reading."""
    extra = registry_args(runs_dir)
    if meta.get("state") in TERMINAL and not worker_alive(meta):
        newest_dir = newest_on(runs_dir, NAME, meta["native_id"]) if meta.get("native_id") else None
        newest = reap(newest_dir) if newest_dir else meta
        if newest.get("run_id") != run_id and is_live(newest):
            return {**live_instead(newest["run_id"], newest, runs_dir), "why": f"run {run_id} has ended, but its conversation goes on in the live run {newest['run_id']}"}
        if not meta.get("native_id"):
            return {"instead": invocation("status", "--run", run_id, *extra), "why": "the run ended before agy named its conversation, so there is nothing to resume: its status says why it failed; start a new run with the message"}
        return {"instead": invocation("resume", run_id, "<message>", *extra), "why": "the run has ended; resume continues its conversation"}
    return {"instead": invocation("result", "--run", run_id, "--wait", *extra), "or": f"{invocation('stop', '--run', run_id, *extra)}, then resume", "why": "the run no longer reads messages: every message it took has its answer, or its supervisor is gone"}


def send(run_dir, meta, message, *, interrupt, runs_dir):
    """Queue `message` for a live run whose stdin is still open and wait briefly for the supervisor to write it. agy runs it as the next turn, after the one under way; it has no way to end a turn for a message, so `interrupt` is refused."""
    import time as _time

    run_id = meta["run_id"]
    extra = registry_args(runs_dir)
    if meta.get("state") in TERMINAL or not meta.get("stdin_open") or not supervisor_alive(meta):
        raise Refusal(f"run {run_id} is {meta.get('state')} and no longer reads messages", run_id=run_id, state=meta.get("state"), **send_instead(run_id, meta, runs_dir))
    if interrupt:
        # Stop-then-resume needs the conversation id, which agy names only at its init.
        way = {"or": f"{invocation('stop', '--run', run_id, *extra)}, then {invocation('resume', run_id, '<message>', *extra)}"} if meta.get("native_id") else {}
        raise Refusal(f"run {run_id} is an agy run, which cannot end a turn for a message", run_id=run_id, state=meta.get("state"), instead=invocation("result", "--run", run_id, "--wait", *extra), **way, why="agy runs a message only after the turn under way ends; send it without --interrupt to have it run next, or stop the turn (the conversation stays resumable) and resume with it")
    if meta.get("state") in TERMINAL or not meta.get("stdin_open") or not supervisor_alive(meta):
        raise Refusal(f"run {run_id} is {meta.get('state')} and no longer reads messages", run_id=run_id, state=meta.get("state"), **send_instead(run_id, meta, runs_dir))
    uid = str(uuidlib.uuid4())
    why = enqueue(run_dir, uid, message, priority="next", kind="send", limit=SEND_LIMIT)
    if why == "closed":
        meta = reap(run_dir)
        raise Refusal(f"run {run_id} closed its stdin before the message could be queued", run_id=run_id, state=meta.get("state"), **send_instead(run_id, meta, runs_dir))
    if why == "limit":
        raise Refusal(f"run {run_id} already took {SEND_LIMIT} messages, the most one run accepts", run_id=run_id, instead=f"{invocation('result', '--run', run_id, '--wait', *extra)}, then resume", why="start another turn with resume once this run ends")
    end = now() + timings()["send_wait"]
    delivered = False
    while now() < end:
        m = next((x for x in read_meta(run_dir).get("messages") or [] if x.get("uuid") == uid), None)
        if m and m.get("delivered_at"):
            delivered = True
            break
        _time.sleep(0.05)
    reply = {"run_id": run_id, "engine": NAME, "message_uuid": uid, "priority": "next", "delivered": delivered}
    if not delivered:
        reply["note"] = "queued but not yet written to agy; `status --run` shows it under `undelivered` if the supervisor dies first"
    return reply


def is_worker_command(command):
    """Whether a `ps` command line is the agy this skill starts, so a pid reused by another program is never signalled."""
    return "agy" in (command or "") and "stream-json" in (command or "")


def worker_env(base_env, markers):
    env = {k: v for k, v in base_env.items() if k not in PARENT_IDENTITY}
    env.update(markers)
    return env


# -- the supervisor's driver --------------------------------------------------


class Driver:
    """What the supervisor asks of an agy run: deliver queued messages to stdin, record init, close stdin once every message written has a result, mark `finishing` when the process outlives stdin, and conclude the outcome."""

    def __init__(self, run_dir, meta, proc):
        from .process import log

        self.run_dir = run_dir
        self.meta = meta
        self.proc = proc
        self.pump = None
        self.init = None
        self.cid = None
        self.results = 0
        self.seen_init = False
        self.stdin_open = True
        self.closed_at = None
        self.last_status = None
        self.finishing = False
        self.profile = meta["settings"]["profile"]
        self.writer = StdinWriter(proc.stdin, lambda e: log(run_dir, f"stdin write failed: {e}"), lambda uid: confirm_written(run_dir, uid))

    def bind(self, pump):
        self.pump = pump

    def feed(self, e):
        if not e:
            return
        if e.get("event") == "init" and self.init is None:
            d = e.get("init") or {}
            self.init = {"conversation_id": e.get("conversation_id"), "model": d.get("model"), "cwd": d.get("cwd"), "permission_mode": d.get("permission_mode")}
            self.cid = self.cid or e.get("conversation_id")
        elif e.get("event") == "result":
            self.results += 1
            self.last_status = (e.get("result") or {}).get("status")
            self.cid = self.cid or (e.get("result") or {}).get("conversation_id") or None

    def after_feed(self, e):
        return None

    def _deliver(self, msg):
        self.writer.put(msg["uuid"], encode_user_message(msg["text"]).encode("utf-8"))

    def _lines_read(self):
        with self.pump.lock:
            return self.pump.lines

    def _should_close(self, meta):
        handed = [m for m in meta.get("messages") or [] if m.get("after_line") is not None]
        if not handed or self.writer.busy():
            return False
        with self.pump.lock:
            results = self.results
        # agy answers its messages one turn each, in order: the session is done once there are as many results as messages written.
        return results >= len(handed)

    def tick(self):
        from .process import log

        run_dir = self.run_dir
        if self.stdin_open:
            try:
                for m in take(run_dir, self._deliver, self._lines_read):
                    log(run_dir, f"delivered {m['kind']} {m['uuid']}")
            except (BrokenPipeError, OSError) as e:
                log(run_dir, f"stdin write failed: {e}")
        with self.pump.lock:
            init, cid, last_status = self.init, self.cid, self.last_status
        if init and not self.seen_init:
            self.seen_init = True
            changes = {"init": init, "native_id": cid, "state": "running", "mode_mismatch": init["permission_mode"] != EXPECTED_PERMISSION.get(self.profile)}
            update_meta(run_dir, lambda m: m.update({k: v for k, v in changes.items() if k != "state" or m.get("state") not in TERMINAL}))
        if self.stdin_open:
            if close(run_dir, self._should_close):
                self.stdin_open = False
                self.closed_at = now()
                log(run_dir, "stdin closed")
                self.writer.close()
        elif not self.finishing and last_status == "SUCCESS" and self.proc.poll() is None and now() - self.closed_at >= timings()["exit_grace"]:
            # The answer is in (a SUCCESS result) and agy is past the second it takes to exit: it is finishing a background task of the turn.
            self.finishing = True
            update_meta(run_dir, lambda m: m.update({"state": "finishing", "finishing_since": now()}) if m.get("state") not in TERMINAL else None)

    def outcome(self, meta, returncode, stderr_tail):
        events, unparsed = read_events(Path(self.run_dir) / "events.jsonl")
        summary = summarize(events)
        messages = meta.get("messages") or []
        fields = {"exit_code": returncode, "ended_at": now(), "unparsed_events": unparsed, "undelivered": [m["uuid"] for m in messages if m.get("delivered_at") is None]}
        if summary["init"] and not meta.get("init"):
            fields.update({"init": summary["init"], "mode_mismatch": summary["init"]["permission_mode"] != EXPECTED_PERMISSION.get(self.profile)})
        if summary["conversation_id"] and not meta.get("native_id"):
            fields["native_id"] = summary["conversation_id"]
        last = summary["results"][-1] if summary["results"] else None
        tail = stderr_tail.splitlines()[-1][:300] if stderr_tail else ""
        if last is None:
            state, error = "failed", f"agy exited {returncode} without a result" + (f": {tail}" if tail else "")
        elif last["status"] == "SUCCESS" and returncode == 0:
            state, error = "completed", None
        elif last["status"] == "SUCCESS":
            state, error = "failed", f"agy exited {returncode} after its answer" + (f": {tail}" if tail else "")
        elif last["error"] == "interrupted" or last["finished_reason"] == "interrupted":
            state, error = "interrupted", "interrupted"
        elif last["status"] in ("WAITING", "RUNNING"):
            state, error = "failed", f"agy ended the turn {last['status']}: it waits for something nobody here can give"
        else:
            state, error = "failed", (str(last["error"] or last["status"] or "error").strip()[:600])
        fields.update({"state": state, "error": error})
        return fields

    def ended(self, meta):
        """Outside the run's lock, once the outcome is recorded: a failed run gets its model's usage group as `/usage` reads it now, so the header can show whether the limit may be the cause — a diagnosis, never the verdict."""
        if meta.get("state") != "failed":
            return
        q = quota(meta["settings"].get("model"))
        update_meta(self.run_dir, lambda m: m.update({"quota_after": {**q, "observed_at": iso(q.get("observed_at")), "resets_at": iso(q.get("resets_at"))}}))


def confirm_written(run_dir, uid):
    from delegate.registry import confirm

    confirm(run_dir, uid)


def driver(run_dir, meta, proc):
    return Driver(run_dir, meta, proc)


# -- reading a run --------------------------------------------------------------


def view(run_dir, meta):
    """The run's events read in the skill's terms; keys as `claude.view_of` gives them."""
    events, unparsed = read_events(Path(run_dir) / "events.jsonl")
    summary = summarize(events)
    live = meta.get("state") not in TERMINAL
    writing = worker_alive(meta)
    decided = (not live and not writing) or meta.get("state") == "finishing" or bool(meta.get("finishing_since"))
    last = summary["results"][-1] if summary["results"] else None
    # The answer is the last SUCCESS turn's: an ERROR result that ends a session never is. A run with none shows its latest message, as a stopped codex run does.
    chosen = next((r for r in reversed(summary["results"]) if r["status"] == "SUCCESS"), None)
    text = (chosen["response"] if chosen and decided else (summary["last_message"] or (chosen["response"] if chosen else ""))) or ""
    schema = (meta.get("settings") or {}).get("schema_text") is not None
    init = meta.get("init") or summary["init"] or {}
    cwd = init.get("cwd") or meta.get("cwd")
    messages = meta.get("messages") or []
    blocked = [messages[n - 1]["uuid"] if n - 1 < len(messages) else f"turn {n}" for n in blocked_turns(summary)]
    # agy answers the messages written to it one turn each, in order: the n-th result is the n-th written message's.
    # Written in full: a message whose write has not finished has no turn yet.
    written = [m for m in messages if m.get("delivered_at") is not None]
    handed = sum(1 for m in messages if m.get("after_line") is not None)
    # A blocked turn is settled once the answer is decided or another message follows it; until then the run may be about to end on it.
    settled_blocked = [messages[n - 1]["uuid"] for n in blocked_turns(summary) if n - 1 < len(messages) and (decided or n < handed)]
    ok = {n for n, r in enumerate(summary["results"]) if r["status"] == "SUCCESS"}
    answered_idx = max(ok) if ok else None
    # Unanswered: a written message whose turn ended without SUCCESS, and, once the answer is decided, every one still without a result.
    settled = len(written) if decided else len(summary["results"])
    unanswered = [m for n, m in enumerate(written) if n < settled and n not in ok]
    heads = lambda ms: [{"uuid": m.get("uuid"), "head": (m.get("head") or "")[:80]} for m in ms]
    header = {
        "answered": heads([written[answered_idx]]) if answered_idx is not None and answered_idx < len(written) else [],
        "unanswered": heads(unanswered),
        "last_message_unanswered": bool(written) and written[-1] in unanswered,
        "permission_denials": summary["denials"],
        "possibly_blocked": blocked or None,
        "files_changed_note": FILES_NOTE,
        "tool_calls": summary["tool_calls"],
        "turns": last["num_turns"] if last else None,
        "mode_mismatch": meta.get("mode_mismatch"),
        "profile_exceptions": meta.get("profile_exceptions") or [],
    }
    if meta.get("quota_after"):
        header["quota"] = meta["quota_after"]
    row = {
        "permission_mode": init.get("permission_mode"),
        "mode_mismatch": meta.get("mode_mismatch"),
        "permission_denials": summary["denials"],
        "tool_calls": summary["tool_calls"],
        "turns": last["num_turns"] if last else None,
        "messages": len(messages),
        "unanswered": [m.get("uuid") for m in unanswered],
        "undelivered": meta.get("undelivered") or [],
        "stdin_open": bool(meta.get("stdin_open")) and live,
        "profile_exceptions": meta.get("profile_exceptions") or [],
    }
    if meta.get("quota_after"):
        row["quota"] = meta["quota_after"]
    files = []
    for p in summary["files_written"]:
        try:
            files.append(str(Path(p).relative_to(cwd)) if cwd and os.path.isabs(p) else p)
        except ValueError:
            files.append(p)
    return {
        "text": text,
        "decided": decided,
        "json": chosen["structured_output"] if schema and chosen and decided else None,
        "schema": schema,
        "files_changed": files,
        "usage": summary["usage"],
        "last_message": summary["last_message"],
        "in_progress": summary["in_progress"] if live else [],
        "model": init.get("model") or (meta.get("settings") or {}).get("model"),
        "cwd": cwd,
        "rows": log_rows(events, rel_to=cwd),
        "unparsed": unparsed,
        "retrying": False,
        "writing": writing,
        "rate_limit": None,
        "header": header,
        "row": row,
        "native_id": summary["conversation_id"],
        "_blocked": settled_blocked,
    }


def attention(meta, v, at):
    """agy's own reasons to look at a run, beside the stall every engine has: a turn the auto-denial ended with no answer (once the answer is decided), and a process still alive long after its answer."""
    t = timings()
    out = []
    if meta.get("state") == "finishing" and meta.get("finishing_since") and at - meta["finishing_since"] >= t["finishing_attention"]:
        out.append({"reason": "finishing", "since": iso(meta["finishing_since"]), "note": "the answer is in; agy is still running a background task of the turn"})
    # Once settled: agy's result comes a moment before its session ends, and a wait that returned on the run's last turn then would print a run still running.
    if v["_blocked"]:
        out.append({"reason": "possibly_blocked", "uuids": v["_blocked"], "note": BLOCKED_NOTE})
    return out


def log_lines(v):
    lines = render_rows(v["rows"])
    if v["unparsed"]:
        lines.append(f"unparsed lines={v['unparsed']}")
    return lines


# -- models and limits ----------------------------------------------------------

_QUOTA = {}
_QUOTA_LOCK = threading.Lock()


def _credits():
    s = user_settings()
    if s.get("error"):
        return "unknown"
    return "on" if (s.get("data") or {}).get("useG1Credits") else "off"


def quota_view(report, models, model, credits, at=None):
    """`/usage` as the skill reports it, for a run on `model`: the group that holds the model (matched by the display name `agy models` gives it), `exhausted` when that group alone is matched, a window of it is used up with a reset still to come, and no paid credits run past it. A model in no group or in several, or a reading that failed, is `unknown`; `open_groups` are the other groups with nothing used up, with the models of each, for a handover on this same engine."""
    at = at or now()
    base = {"scope": None, "resets_at": None, "observed_at": at, "source": "agy -p /usage", "credits": credits}
    if report.get("error"):
        return {**base, "state": "unknown", "groups": [], "why": report["error"]}
    groups = report["groups"]
    by_name = {}
    for m in models or []:
        by_name.setdefault(m["display_name"], m["model"])
    out_groups = [{"name": g["name"], "models": g["models"], "windows": g["windows"]} for g in groups]

    def full(g):
        return [w for w in g["windows"] if w.get("used_up") and w.get("resets_at") and w["resets_at"] > at]

    def has_room(g):
        # Room is claimed only on a reading of both windows, neither used up.
        return {w["window"] for w in g["windows"]} >= {"5h", "weekly"} and not any(w.get("used_up") for w in g["windows"])

    display = None
    if model:
        for m in models or []:
            if model == m["model"] or model in m["slugs"]:
                display = m["display_name"]
    matched = [g for g in groups if display and display in g["models"]]
    if len(matched) != 1:
        why = "no model named" if not model else (f"{model} is in no usage group" if not matched else f"{model} is in more than one usage group")
        return {**base, "state": "unknown", "groups": out_groups, "why": why}
    g = matched[0]
    used_up = full(g)
    exhausted = bool(used_up) and credits == "off"
    open_groups = [{"name": o["name"], "models": [by_name[n] for n in o["models"] if n in by_name]} for o in groups if o is not g and has_room(o)]
    out = {**base, "state": "exhausted" if exhausted else "ok", "scope": g["name"], "groups": out_groups, "open_groups": [o for o in open_groups if o["models"]]}
    if exhausted:
        out["resets_at"] = max(w["resets_at"] for w in used_up)
    return out


def quota(model=None, runs_dir=None):
    """The account's limits now, from `agy -p /usage` (no model call), read once per command and shared by every member of a batch."""
    with _QUOTA_LOCK:
        if "report" not in _QUOTA:
            _QUOTA["report"] = usage()
            _QUOTA["at"] = now()
            _QUOTA["credits"] = _credits()
        report, at, credits = _QUOTA["report"], _QUOTA["at"], _QUOTA["credits"]
    return quota_view(report, model_list(), model, credits, at)


def same_engine(q, cwd, profile, runs_dir):
    """The start on this engine that another usage group still allows, or None: agy's groups run out apart, so a used-up group can leave the other's models. The family can change with the group."""
    groups = q.get("open_groups") or []
    if not groups:
        return None
    g = groups[0]
    return {"instead": invocation("start", "--engine", NAME, "--model", "<model>", "--profile", profile or "<profile>", "--cwd", cwd, "<prompt>", *registry_args(runs_dir)), "group": g["name"], "models": g["models"], "why": f"agy's {g['name']} group has its own limits and is not used up; its models can be of another family than the one refused. `instead` is a template: fill <model> with one of `models` and <prompt>, and add --effort for a model that takes one (`models --engine agy` lists them)"}


def models():
    """The models `agy models` lists, grouped by model with the efforts each takes and its usage group."""
    listed = model_list()
    if not listed:
        return {"models": None, "source": None, "error": "the model list could not be read (`agy models`)"}
    q = quota()
    groups = {n: g["name"] for g in q.get("groups") or [] for n in g["models"]}
    return {"models": [{**m, "group": groups.get(m["display_name"])} for m in listed], "source": "agy models", "error": None}


# -- doctor -----------------------------------------------------------------


def diagnose(cwd):
    """`{report, blockers, warnings}` for the agy engine: agy and its version, its login (as `/usage` answers), whether its sandbox can hold the profiles here, and the user's settings.json keys that bear on a worker."""
    import sys

    blockers, warnings = [], []
    info = agy_version()
    if not info["path"]:
        return {"report": {"path": None, "installed": False}, "blockers": [info["error"]], "warnings": []}
    if info["error"]:
        blockers.append(info["error"])
    elif info["parsed"] < VERSION_FLOOR:
        blockers.append(f"agy {info['version']} is older than {VERSION_FLOOR_TEXT}, which the skill needs; update it with `agy update`")
    elif info["parsed"] > VERIFIED_VERSION:
        warnings.append(f"agy {info['version']} is newer than {'.'.join(map(str, VERIFIED_VERSION))}, the version this skill was verified against; its stream or settings may have changed")
    report_usage = usage() if not info["error"] else {"error": "no agy", "auth_required": False}
    if report_usage.get("auth_required"):
        auth = {"ok": False, "detail": report_usage["error"]}
        blockers.append("agy is not logged in; run `agy` once in a terminal and sign in")
    elif report_usage.get("error"):
        auth = {"ok": None, "detail": report_usage["error"]}
        warnings.append(f"whether agy is logged in could not be read: {report_usage['error']}")
    else:
        auth = {"ok": True, "detail": None}
    if sys.platform != "darwin":
        warnings.append(f"the read-only and write profiles rely on agy's terminal sandbox, verified on macOS only; on {sys.platform} check `doctor` after a read-only run")
    q = quota_view(report_usage, model_list(), None, _credits()) if not report_usage.get("error") else {"state": "unknown", "groups": [], "why": report_usage.get("error")}
    for g in q.get("groups") or []:
        for w in g["windows"]:
            if (w.get("used_percent") or 0) >= 90:
                warnings.append(f"agy {g['name']} {w['window']} limit at {w['used_percent']:g}% (resets {iso(w.get('resets_at'))}); every agy worker on those models draws on it")
    exceptions = {p: profile_exceptions(p) for p in ("read-only", "write")}
    for p, items in exceptions.items():
        for item in items:
            warnings.append(f"agy {p}: {item['setting']} in {item['file']} — {item['effect']}")
    report = {"path": info["path"], "installed": True, "version": info["version"], "floor": VERSION_FLOOR_TEXT, "verified": ".".join(map(str, VERIFIED_VERSION)), "auth": auth, "platform": sys.platform, "settings": settings_summary(), "profile_exceptions": exceptions, "quota": {**q, "observed_at": iso(q.get("observed_at")), "resets_at": iso(q.get("resets_at"))}}
    return {"report": report, "blockers": blockers, "warnings": warnings}
