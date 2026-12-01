"""How a worker is started: the argv for one `agy` stream-json session, the settings each profile lays over the user's, the line a message goes in as, and what every turn's prompt is prefixed with.

`--settings` replaces each `permissions` list of the user's settings.json that it names (measured with agy 1.5.20: an `allow` given here drops the user's `allow`, a `deny` given here drops the user's `deny`), so a profile that sets `deny` carries the user's own deny rules along with its own. The terminal sandbox mounts `write_file` allow paths read-write and `read_file` allow paths read-only, which is how ~/.cache becomes writable for a sandboxed shell.
"""

from __future__ import annotations

import json
import os

PROFILES = ("read-only", "write", "full")
# The efforts `agy --effort` takes.
EFFORTS = ("low", "medium", "high", "xhigh", "max")

# The `toolPermission` init reports for each profile; another value means the run did not start in its profile.
EXPECTED_PERMISSION = {"read-only": "proceed-in-sandbox", "write": "proceed-in-sandbox", "full": "always-proceed"}

# Every profile: a plan artifact never waits for a review nobody can give, whatever the user's settings say.
COMMON = {"artifactReviewPolicy": "always-proceed"}

PREAMBLE = (
    "[Run context: you are a non-interactive worker started by another agent (the caller), which reads only your final message. "
    "Nobody can answer a question or a permission prompt during your turn, so when something is ambiguous, take the most reasonable reading, act on it, and state what you assumed. "
    "Make the final message self-contained: what you did, what you found, what you changed, and what you could not do and why. "
    "Do not commit, create branches, push, open pull requests or merge unless the prompt asks you to; list the files you changed instead. "
    "You cannot start other workers.]"
)
GROUP_PREAMBLE = "[You are member {index} of {size} in group {name}, started together on related tasks; the others work in parallel and you will not see their work.]"
WORKTREE_PREAMBLE = "[You are working in a git worktree at {path}, not the caller's checkout. It was created from commit {base}; the caller's tree has {uncommitted} uncommitted file(s) that are not here.]"


def profile_settings(profile, *, home, user_deny=()):
    """The settings one profile lays over the user's, as the JSON object `--settings` takes."""
    cache = f"write_file({home}/.cache)"
    if profile == "read-only":
        permissions = {"deny": ["write_file(*)", *user_deny], "allow": ["read_file(*)", cache]}
        return {"permissions": permissions, "toolPermission": "proceed-in-sandbox", "enableTerminalSandbox": True, "agentMode": "", **COMMON}
    if profile == "write":
        return {"permissions": {"allow": ["read_file(*)", cache]}, "toolPermission": "proceed-in-sandbox", "enableTerminalSandbox": True, **COMMON}
    if profile == "full":
        return dict(COMMON)
    raise ValueError(f"unknown profile {profile!r}")


def build_argv(settings, *, conversation=None, schema_path=None, home=None, user_deny=()):
    """The argv for one turn's process. Every turn carries the whole profile, model, effort and schema: a resumed conversation keeps none of them. Slash commands stay off, so a message starting with `/` reaches the model as text — a `/model` sent mid-session ends it."""
    profile = settings["profile"]
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}")
    argv = ["agy", "--input-format", "stream-json", "--output-format", "stream-json", "--disable-slash-commands"]
    if settings.get("model"):
        argv += ["--model", settings["model"]]
    if settings.get("effort"):
        argv += ["--effort", settings["effort"]]
    if schema_path:
        argv += ["--json-schema", str(schema_path)]
    if conversation:
        argv += ["--conversation", conversation]
    if profile == "write":
        argv += ["--mode", "accept-edits"]
    if profile == "full":
        argv += ["--dangerously-skip-permissions"]
    argv += ["--settings", json.dumps(profile_settings(profile, home=home or os.path.expanduser("~"), user_deny=user_deny), ensure_ascii=False)]
    return argv


def encode_user_message(text):
    """One stdin line for `--input-format stream-json`."""
    return json.dumps({"event": "user", "message": {"content": text}}, ensure_ascii=False) + "\n"


def turn_text(prompt, *, group=None, worktree=None):
    """What a turn's message carries: the run context, then a group member's group and checkout, then the prompt. agy has no system prompt of the caller's, so every turn says it again."""
    parts = [PREAMBLE]
    if group and group.get("size", 0) > 1:
        parts.append(GROUP_PREAMBLE.format(**group))
    if worktree:
        parts.append(WORKTREE_PREAMBLE.format(path=worktree["path"], base=(worktree.get("base") or "?")[:12], uncommitted="an unknown number of" if worktree.get("uncommitted") is None else worktree["uncommitted"]))
    return "\n\n".join(parts + [prompt])
