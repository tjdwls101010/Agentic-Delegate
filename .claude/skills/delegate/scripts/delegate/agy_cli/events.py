"""agy's stream-json read back in the skill's terms: what a run reported (init, each turn's result, its tool steps), what it changed, what was denied, and its log rows.

Every field name of the stream lives here. A turn is the steps between one result and the next; a session that ends early (a stop, a bad model) may end with a result that has no init before it.
"""

from __future__ import annotations

import json
import os
import re

# Event names of the tools that write files, as the stream spells them (init's `tools` list spells them otherwise, e.g. `write_to_file`).
WRITE_TOOLS = ("write_file", "edit_file")
EXIT_LINE = re.compile(r"Command exited with code (-?\d+)")
# A tool error that is a permission decision rather than the tool failing.
PERMISSION = "permission check failed"
# A denial nobody could answer, which ends the turn where it happens; a deny rule's denial lets the turn go on.
SOFT = "user denied permission"


def read_events(path):
    """The parsed lines of an events file and how many lines were not JSON objects. A missing file is no events."""
    events, unparsed = [], 0
    try:
        f = open(path, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return [], 0
    with f:
        for line in f:
            if not line.strip():
                continue
            try:
                e = json.loads(line)
            except ValueError:
                unparsed += 1
                continue
            if isinstance(e, dict):
                events.append(e)
            else:
                unparsed += 1
    return events, unparsed


def conversation_id(events):
    """The conversation the events name, from the first event that carries one (a result with no init still does, unless the model was refused)."""
    for e in events:
        for v in (e.get("conversation_id"), (e.get("step_update") or {}).get("conversation_id"), (e.get("result") or {}).get("conversation_id")):
            if v:
                return v
    return None


def _target(name, params):
    params = params if isinstance(params, dict) else {}
    # Parameter names come in either case ("Path", "query").
    lower = {str(k).lower(): v for k, v in params.items()}
    if name == "run_command":
        return str(lower.get("commandline") or lower.get("command") or "").replace("\n", "\\n")[:300]
    for key in ("path", "absolutepath", "targetfile", "file", "query", "url", "searchpath", "directorypath"):
        if lower.get(key):
            return str(lower[key])
    return ", ".join(f"{k}={v}" for k, v in list(params.items())[:2])[:200]


def _result_info(r, index):
    r = r if isinstance(r, dict) else {}
    return {"index": index, "status": r.get("status"), "response": r.get("response") or "", "error": r.get("error"), "finished_reason": r.get("finished_reason"), "num_turns": r.get("num_turns"), "usage": r.get("usage") or {}, "structured_output": r.get("structured_output"), "denied_actions": r.get("denied_actions") or []}


def summarize(events):
    """The run as structure: `init` (model, cwd, permission_mode — None until it comes), `conversation_id`, `results` (each turn's result in order), `turns` (per turn its tool steps, agent text and denials), `files_written` (paths a write or edit step finished without an error), `denials`, `tool_calls`, `in_progress` (tool steps still running), `last_message`, `usage` (the last result's: agy's are cumulative over the conversation)."""
    init = None
    results = []
    turns = [{"tools": {}, "order": [], "text": {}, "denials": []}]
    for i, e in enumerate(events):
        kind = e.get("event")
        if kind == "init" and init is None:
            data = e.get("init") or {}
            init = {"conversation_id": e.get("conversation_id"), "model": data.get("model"), "cwd": data.get("cwd"), "permission_mode": data.get("permission_mode")}
        elif kind == "step_update":
            s = e.get("step_update") or {}
            turn = turns[-1]
            idx = s.get("step_index")
            if s.get("step_type") == "agent_response":
                turn["text"][idx] = turn["text"].get(idx, "") + (s.get("text_delta") or "")
            elif s.get("step_type") == "tool":
                info = s.get("tool_info") or {}
                name = s.get("tool_name") or info.get("name") or "?"
                if idx not in turn["tools"]:
                    turn["order"].append(idx)
                err = info.get("error") or None
                turn["tools"][idx] = {"name": name, "target": _target(name, info.get("parameters")), "state": s.get("state"), "error": (err or {}).get("message") if isinstance(err, dict) else (str(err) if err else None), "output": info.get("output"), "line": i}
        elif kind == "result":
            r = _result_info(e.get("result"), i)
            results.append(r)
            turns[-1]["result"] = r
            turns.append({"tools": {}, "order": [], "text": {}, "denials": []})
    if not turns[-1]["order"] and not turns[-1]["text"]:
        turns.pop()
    files, denials, in_progress, calls = [], [], [], 0
    for turn in turns:
        soft = False
        for idx in turn["order"]:
            t = turn["tools"][idx]
            if t["state"] == "ACTIVE":
                # A step its turn's result left ACTIVE (a turn interrupted mid-command) is not running any more.
                if not turn.get("result"):
                    in_progress.append({"tool": t["name"], "summary": t["target"]})
                continue
            calls += 1
            if t["state"] == "ERROR" and t["error"] and PERMISSION in t["error"]:
                d = {"tool": t["name"], "target": t["target"], "reason": t["error"].splitlines()[0][:300]}
                turn["denials"].append(d)
                soft = soft or SOFT in t["error"]
            elif t["state"] == "DONE" and t["name"] in WRITE_TOOLS and t["target"] and t["target"] not in files:
                files.append(t["target"])
        result = turn.get("result")
        if result and result["denied_actions"] and not soft:
            # The result names the action alone; a turn whose error step already names it says nothing more.
            turn["denials"] += [{"tool": a.get("action"), "target": None, "reason": "auto-denied: it needed approval nobody could give"} for a in result["denied_actions"] if isinstance(a, dict)]
        turn["soft_denied"] = soft or bool(result and result["denied_actions"])
        denials += turn["denials"]
    last_text = None
    for turn in turns:
        for idx in sorted(turn["text"], key=lambda x: (x is None, x)):
            if turn["text"][idx].strip():
                last_text = turn["text"][idx]
    return {"init": init, "conversation_id": conversation_id(events), "results": results, "turns": turns, "files_written": files, "denials": denials, "tool_calls": calls, "in_progress": in_progress, "last_message": last_text.strip() if last_text else None, "usage": results[-1]["usage"] if results else {}}


def blocked_turns(summary):
    """Turns that ended successfully with nothing said and a denial behind them: a tool call needing approval was auto-denied and ended the turn where it was."""
    return [n for n, turn in enumerate(summary["turns"], 1) if turn.get("result") and turn["result"]["status"] == "SUCCESS" and not turn["result"]["response"].strip() and turn["soft_denied"]]


def _rel(path, rel_to):
    if rel_to and isinstance(path, str) and (path == rel_to or path.startswith(rel_to.rstrip("/") + "/")):
        return os.path.relpath(path, rel_to)
    return path


def log_rows(events, rel_to=None):
    """One row per event that matters, in order: `kind` and its fields, for `log`."""
    rows = []
    texts, tools = {}, {}
    # Whether this turn already has a denial its error step named: the result's `denied_actions` repeats it without a target.
    soft = False
    for e in events:
        kind = e.get("event")
        if kind == "init":
            d = e.get("init") or {}
            rows.append({"kind": "init", "model": d.get("model"), "mode": d.get("permission_mode"), "cwd": d.get("cwd")})
        elif kind == "step_update":
            s = e.get("step_update") or {}
            idx = s.get("step_index")
            if s.get("step_type") == "agent_response":
                texts[idx] = texts.get(idx, "") + (s.get("text_delta") or "")
                if s.get("state") == "DONE" and texts[idx].strip():
                    rows.append({"kind": "msg", "text": texts[idx].strip()})
            elif s.get("step_type") == "tool":
                info = s.get("tool_info") or {}
                name = s.get("tool_name") or info.get("name") or "?"
                target = _target(name, info.get("parameters"))
                if s.get("state") == "ACTIVE":
                    tools[idx] = {"kind": "running", "tool": name, "summary": _rel(target, rel_to)}
                    continue
                tools.pop(idx, None)
                err = info.get("error")
                message = err.get("message") if isinstance(err, dict) else err
                if s.get("state") == "ERROR" and message and PERMISSION in message:
                    rows.append({"kind": "denied", "tool": name, "target": _rel(target, rel_to)})
                    soft = soft or SOFT in message
                elif s.get("state") == "ERROR":
                    rows.append({"kind": "error", "tool": name, "message": str(message or "")[:300]})
                elif name == "run_command":
                    m = EXIT_LINE.search(info.get("output") or "")
                    rows.append({"kind": "cmd", "exit": int(m.group(1)) if m else None, "command": target})
                elif name in WRITE_TOOLS:
                    rows.append({"kind": "edit" if name == "edit_file" else "write", "path": _rel(target, rel_to)})
                elif name == "read_file":
                    rows.append({"kind": "read", "path": _rel(target, rel_to)})
                elif name == "search_web":
                    rows.append({"kind": "search", "query": target})
                else:
                    rows.append({"kind": "tool", "tool": name, "summary": _rel(target, rel_to)})
        elif kind == "result":
            r = e.get("result") or {}
            if not soft:
                rows += [{"kind": "denied", "tool": a.get("action"), "target": None} for a in r.get("denied_actions") or [] if isinstance(a, dict)]
            soft = False
            rows.append({"kind": "result", "status": r.get("status"), "turns": r.get("num_turns"), "error": r.get("error")})
            tools = {}
    rows += list(tools.values())
    return rows


def render_rows(rows):
    """The rows as `log` prints them."""
    out = []
    for r in rows:
        k = r["kind"]
        if k == "init":
            out.append(f"init model={r['model']} mode={r['mode']} cwd={r['cwd']}")
        elif k == "msg":
            out.append(f"msg {r['text']}")
        elif k == "cmd":
            out.append(f"cmd exit={'?' if r['exit'] is None else r['exit']} {r['command']}")
        elif k in ("edit", "write", "read"):
            out.append(f"{k} {r['path']}")
        elif k == "search":
            out.append(f"search {r['query']}")
        elif k == "tool":
            out.append(f"tool {r['tool']} {r['summary']}".rstrip())
        elif k == "denied":
            out.append(f"denied {r['tool']}" + (f" {r['target']}" if r.get("target") else ""))
        elif k == "error":
            out.append(f"error {r['tool']} {r['message']}")
        elif k == "result":
            out.append(f"result {r['status']} turns={r['turns']}" + (f" error={str(r['error']).splitlines()[0][:200]}" if r.get("error") else ""))
        elif k == "running":
            out.append(f"running {r['tool']} {r['summary']}".rstrip())
    return out
