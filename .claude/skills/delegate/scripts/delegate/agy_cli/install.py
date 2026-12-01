"""The installed Antigravity CLI: where it is, its version against the floor this skill needs, the models `agy models` lists with their efforts, the usage groups `agy -p /usage` reports, and the user's settings.json — the parts of it that decide what a profile lets through.

Neither `agy models` nor `/usage` calls a model; both open the CLI's local sockets, so they fail inside a sandbox that forbids binding one.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from .argv import EFFORTS

# The version every stream field, profile setting and behaviour this skill relies on was measured with (stream-json input, `denied_actions`, `--disable-slash-commands`, `--settings` per session).
VERSION_FLOOR = (1, 5, 20)
VERIFIED_VERSION = (1, 5, 20)
USAGE_SECONDS = 15
MODELS_SECONDS = 30
# The epoch a never-used bucket reports as its reset.
NEVER = "1970-01-01T00:00:00Z"
# A label's effort in parentheses, as `agy models` prints it: "(High)", "(XHigh)".
LABEL_EFFORT = re.compile(r"^(?P<name>.+?) \((?P<effort>[A-Za-z]+)\)$")


def _text(v):
    return ".".join(str(x) for x in v)


VERSION_FLOOR_TEXT = _text(VERSION_FLOOR)


def agy_version():
    """{"path", "version", "parsed", "error"} of the `agy` on PATH."""
    path = shutil.which("agy")
    if not path:
        return {"path": None, "version": None, "parsed": None, "error": "agy is not on PATH; install the Antigravity CLI"}
    try:
        proc = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"path": path, "version": None, "parsed": None, "error": f"agy --version failed: {e}"}
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", proc.stdout or "")
    if proc.returncode != 0 or not m:
        return {"path": path, "version": (proc.stdout or "").strip() or None, "parsed": None, "error": f"agy --version exited {proc.returncode}: {(proc.stderr or proc.stdout or '').strip()[:200]}"}
    parsed = tuple(int(x) for x in m.groups())
    return {"path": path, "version": _text(parsed), "parsed": parsed, "error": None}


def version_floor_check(info=None):
    """None when the installed agy meets the floor, otherwise why not, as one sentence."""
    info = info or agy_version()
    if info["error"]:
        return info["error"]
    if info["parsed"] < VERSION_FLOOR:
        return f"agy {info['version']} is older than {VERSION_FLOOR_TEXT}, the oldest version whose stream and permission settings this skill relies on; update it with `agy update`"
    return None


def parse_models(text):
    """`agy models` (one `slug<TAB>label` per line) grouped by model: a slug whose suffix is an effort and whose label ends in that same effort in parentheses is that model at that effort; any other slug is a model that takes no effort (a label's parentheses can name something else). Each entry: `model` (the slug to pass with `--effort`), `display_name`, `efforts`, `slugs` (the effort-suffixed slugs, each usable without `--effort`)."""
    out, by_model = [], {}
    for line in (text or "").splitlines():
        if "\t" not in line:
            continue
        slug, label = (x.strip() for x in line.split("\t", 1))
        if not slug:
            continue
        m = LABEL_EFFORT.match(label)
        effort = m.group("effort").lower() if m else None
        if effort in EFFORTS and slug.endswith(f"-{effort}"):
            base, name = slug[: -len(effort) - 1], m.group("name")
        else:
            base, name, effort = slug, label, None
        entry = by_model.get(base)
        if entry is None:
            entry = by_model[base] = {"model": base, "display_name": name, "efforts": [], "slugs": []}
            out.append(entry)
        if effort:
            entry["efforts"].append(effort)
            entry["slugs"].append(slug)
    for entry in out:
        order = {e: i for i, e in enumerate(EFFORTS)}
        pairs = sorted(zip(entry["efforts"], entry["slugs"]), key=lambda p: order[p[0]])
        entry["efforts"], entry["slugs"] = [p[0] for p in pairs], [p[1] for p in pairs]
    return out


_MODELS = []


def model_list():
    """The models `agy models` lists, grouped (see `parse_models`), asked once per process; None when they cannot be read."""
    if _MODELS:
        return _MODELS[0]
    _MODELS.append(None)
    path = shutil.which("agy")
    if path:
        try:
            proc = subprocess.run([path, "models"], capture_output=True, text=True, errors="replace", timeout=MODELS_SECONDS, stdin=subprocess.DEVNULL)
            if proc.returncode == 0:
                _MODELS[0] = parse_models(proc.stdout) or None
        except (OSError, subprocess.TimeoutExpired):
            pass
    return _MODELS[0]


def _time(text):
    if not text or text == NEVER:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def parse_usage(answer):
    """`/usage`'s groups in the skill's terms: per group its `name`, `models` (the display names its description lists) and `windows` (`window` 5h or weekly, `used_percent`, `used_up` — decided on the fraction left, not the rounded percent —, `resets_at` in epoch seconds, None for a bucket never used, whose reset is the epoch). None when the answer holds no groups or is not the shape captured: a reading this skill cannot read is no reading."""
    try:
        if answer.get("status") != "SUCCESS":
            return None
        groups = answer["command"]["data"]["groups"]
        if not isinstance(groups, list):
            return None
        out = []
        for g in groups:
            desc = g.get("description")
            names = desc.split(":", 1)[1] if isinstance(desc, str) and ":" in desc else ""
            windows = []
            for b in g.get("buckets") or []:
                left = b.get("remaining_fraction")
                # A fraction outside [0, 1] (NaN included) or a window this skill does not know is not a reading.
                if isinstance(left, bool) or not isinstance(left, (int, float)) or not 0 <= left <= 1 or b.get("window") not in ("5h", "weekly"):
                    return None
                windows.append({"window": b["window"], "used_percent": round((1 - left) * 100, 1), "used_up": left <= 0, "resets_at": _time(b.get("reset_time")) if isinstance(b.get("reset_time"), str) else None})
            if not isinstance(g.get("name"), str):
                return None
            out.append({"name": g["name"], "models": [n.strip() for n in names.split(",") if n.strip()], "windows": windows})
        return out
    except (AttributeError, KeyError, TypeError):
        return None


def usage():
    """`agy -p /usage` now: {"groups"} or {"error", "auth_required"}. Without a login it prints a sign-in URL and waits, so a time limit ends it."""
    path = shutil.which("agy")
    if not path:
        return {"error": "agy is not on PATH", "auth_required": False}
    try:
        proc = subprocess.run([path, "-p", "/usage", "--output-format", "json"], capture_output=True, text=True, errors="replace", timeout=USAGE_SECONDS, stdin=subprocess.DEVNULL)
        out, err, code = proc.stdout or "", proc.stderr or "", proc.returncode
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = e.stderr.decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        code = None
    except OSError as e:
        return {"error": f"agy -p /usage failed: {e}", "auth_required": False}
    if "Authentication required" in out + err:
        return {"error": "agy is not logged in: `agy -p /usage` asked for a sign-in", "auth_required": True}
    try:
        groups = parse_usage(json.loads(out)) if code == 0 else None
    except ValueError:
        groups = None
    if groups is None:
        why = "did not answer in time" if code is None else (f"exited {code}" if code else "answered in a shape this skill does not read")
        return {"error": f"agy -p /usage {why} without usage groups: {(err or out).strip()[-300:]}", "auth_required": False}
    return {"groups": groups}


def settings_path(env=None):
    env = os.environ if env is None else env
    return Path(env.get("HOME") or os.path.expanduser("~")) / ".gemini" / "antigravity-cli" / "settings.json"


def user_settings(env=None):
    """The user's agy settings.json: {"path", "data"} — `data` None when there is none — or {"path", "error"} when it cannot be read."""
    path = settings_path(env)
    if not path.is_file():
        return {"path": str(path), "data": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as e:
        return {"path": str(path), "error": str(e)}
    return {"path": str(path), "data": data}


def user_deny_rules(env=None):
    """The user's own `permissions.deny` rules, which a profile that sets `deny` must carry along; None when the file cannot be read."""
    s = user_settings(env)
    if s.get("error"):
        return None
    rules = (((s.get("data") or {}).get("permissions") or {}).get("deny")) or []
    return [r for r in rules if isinstance(r, str)]


def profile_exceptions(profile, env=None):
    """What in the user's settings.json widens `profile`, one entry per setting: `setting`, `file`, `value`, `effect`. `--settings` replaces the allow and deny lists a profile names, so allow rules cannot widen read-only or write; what can is what no profile sets."""
    if profile == "full":
        return []
    s = user_settings(env)
    if s.get("error"):
        effect = "could not be read, so your deny rules are not carried into this profile, which replaces the deny list" if profile == "read-only" else "could not be read; what it sets that the profile does not set still applies"
        return [{"setting": "unreadable settings file", "file": s["path"], "value": None, "effect": effect}]
    data = s.get("data") or {}
    found = []
    if data.get("allowNonWorkspaceAccess"):
        found.append({"setting": "allowNonWorkspaceAccess", "file": s["path"], "value": data["allowNonWorkspaceAccess"], "effect": "lets the agent's file tools reach files outside the workspace, subject to the profile's rules"})
    return found


def settings_summary(env=None):
    """The settings.json keys that bear on a worker: `agentMode`, `toolPermission`, `useG1Credits` (paid credits after a limit), `allowNonWorkspaceAccess`, and how many permission rules of each kind."""
    s = user_settings(env)
    if s.get("error"):
        return {"path": s["path"], "error": s["error"]}
    data = s.get("data") or {}
    perms = data.get("permissions") or {}
    return {"path": s["path"], "exists": s.get("data") is not None, **{k: data.get(k) for k in ("agentMode", "toolPermission", "useG1Credits", "allowNonWorkspaceAccess")}, "permission_rules": {k: len(perms.get(k) or []) for k in ("allow", "ask", "deny")}}
