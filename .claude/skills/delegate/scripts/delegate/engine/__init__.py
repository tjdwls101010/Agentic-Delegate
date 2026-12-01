"""The engine contract: each engine is a module offering the same names, which every other feature reaches through `adapter(name)`, never by importing an engine's CLI unit itself.

An adapter owns, for its engine: `NAME`; `NOUN` (what it calls the conversation a run continues: session, thread); `STDIN` ("pipe" when messages go in on stdin, "devnull" otherwise); `TAKES_PRIORITY` (whether a run can ask for a priority service tier); `settings(flags, record, command=, cwd=)` → engine-tagged settings (`engine`, `profile`, `model`, `effort`, `changed`, and the engine's own); `check_installed()`; `new_native_id()` (an id chosen before launch, or None when the engine names the run after it starts); `check_native_id(ref)`; `discover_native_id(run_dir)` (the native id a run's events name, for a run whose meta does not); `unregistered_note()`; `prepare(meta, prompt, group_info=, worktree_info=, origin=)` → (argv, the first message's text), called under the publish lock with the run's meta, which it may complete with where the run works; `worktree_plan(repo, name, base, main)` and `worktree_taken(plan)` (a group member's own checkout: where it will be and whether it can be made fresh); `extra_meta(cwd, settings)`; `after_publish(run_dir, text, prompt)`; `started(meta)` and `not_started_note()`; `reply_fields(meta)`; `live_instead(run_id, meta, runs_dir)`; `send(run_dir, meta, message, interrupt=, runs_dir=)` → the reply, or Refusal with `instead` where the engine takes no message mid-turn; `is_worker_command(command)`; `worker_env(base_env, markers)`; `driver(run_dir, meta, proc)` → an object with `bind(pump)`, `feed(event)`, `after_feed(event)`, `tick()`, `outcome(meta, returncode, stderr_tail)` (under the run's lock) and `ended(meta)` (after the outcome is recorded, outside the lock: where a call to the engine's CLI may go); `view(run_dir, meta)` (see `claude.view` for its keys); `attention(meta, view, at)`; `log_lines(view)`; `quota(model, runs_dir)` → the account's limits now (`state` ok, exhausted or unknown, `scope`, `resets_at`, `observed_at`, `source`); `same_engine(quota, cwd, profile, runs_dir)` → a start on this same engine that its other limits still allow, or None; `models()` → what can be chosen; `diagnose(cwd)` → `{report, blockers, warnings}`.

The three things the shared layer keeps apart come from here: whether the run has ended (its recorded state), whether its process is alive (its recorded worker pid), and whether its answer is ready (`view(...)["decided"]`)."""

__all__ = ["ENGINES", "boot_time", "MARKER", "PROFILES", "adapter", "handover", "noun", "inside_worker", "record_stopped", "signal_ladder", "supervise", "sweep_group"]

from delegate.errors import Refusal

from . import agy, claude, codex
from .process import MARKER, boot_time, inside_worker, record_stopped, run_supervisor, signal_ladder, sweep_group

# Permission profiles share their names across engines so a mixed group's default profile means something to every member; each engine's --help says what a name allows there.
PROFILES = ("read-only", "write", "full")
ENGINES = {"claude": claude, "codex": codex, "agy": agy}


def adapter(name):
    """The adapter for engine `name`; Refusal (exit 2) for an engine this skill does not drive."""
    if name not in ENGINES:
        raise Refusal(f"unknown engine {name!r}: one of {', '.join(ENGINES)}", arguments=True, help="start --help")
    return ENGINES[name]


def noun(name):
    """What engine `name` calls the conversation a run continues, for messages; a generic word for an engine this skill does not drive (a run another version of it recorded), so a refusal about such a run still says what to do."""
    return ENGINES[name].NOUN if name in ENGINES else "conversation"


def handover(engine_name, cwd, runs_dir, profile=None, *, ran=False, same_engine=None):
    """The way over when `engine_name`'s limit is used up: a start on another engine in the same directory, under the same profile (`start` defaults to write, so a read-only review handed over must not become a writer). Which engine is the caller's to choose: `instead` holds `<engine>`, and `engines` the others. `ran` says a run of it had already worked, so the brief must say where it stopped. `same_engine` is the engine's own way over (another of its limits), carried as is."""
    from delegate.registry import registry_args
    from delegate.util import invocation

    others = [n for n in ENGINES if n != engine_name]
    why = f"`instead` is a template: fill <engine> with one of `engines`, and <model>, <effort> and <prompt>, before running it. Another engine draws on other limits than {engine_name}; the model family is the model's, not the engine's, so pick a model of another family when this was to be an independent check"
    if ran:
        why += ". Tell the new worker where this one stopped (its last message is above) and that any change it left is an unverified draft"
    out = {"instead": invocation("start", "--engine", "<engine>", "--model", "<model>", "--effort", "<effort>", "--profile", profile or "<profile>", "--cwd", cwd, "<prompt>", *registry_args(runs_dir)), "engines": others, "why": why}
    if same_engine:
        out["same_engine"] = same_engine
    return out


def supervise(run_dir):
    """The detached supervisor's entry: drive the run in `run_dir` with its engine's adapter until it ends."""
    from delegate.registry import read_meta

    return run_supervisor(run_dir, adapter(read_meta(run_dir)["engine"]))
