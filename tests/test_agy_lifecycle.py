"""An agy run's life through the CLI, with the fake agy first on PATH: a detached start that answers once agy's init names the conversation, every way a session ends and what state it records, the answer taken only from a SUCCESS result, a turn auto-denial ended (`possibly_blocked`, in a group wait too), a process that outlives its answer (`finishing`), stop and resume, schema answers, groups of three engines with checkouts of their own, and doctor.

What each ending looks like comes from real captures (tests/support/fixtures/agy): sigint.jsonl, bad_model.jsonl, soft_deny.jsonl, schema.jsonl.
"""

from __future__ import annotations

import json
import os
import time

from support.harness import AGY_FIXTURES, AGY_RUN, CLAUDE_RUN, CODEX_RUN, FAST_TIMINGS, Sandbox, engine


class AgyCase(Sandbox):
    def meta(self, run_id):
        return json.loads((self.run_dir(run_id) / "meta.json").read_text())


class Start(AgyCase):
    def test_a_start_answers_once_init_names_the_conversation(self):
        out = self.agy("start", "hello [[fake:reply:hi there]]", "--profile", "read-only")
        self.assertEqual((out["engine"], out["state"], out["permission_mode"], out["mode_mismatch"]), ("agy", "running", "proceed-in-sandbox", False))
        self.assertTrue(out["native_id"], "agy names the conversation at init")
        self.assertEqual(out["model"], "gemini-4-hydrogen")
        row = self.wait_state(out["run_id"])
        self.assertEqual(row["state"], "completed")
        header, body = self.result_view("--run", out["run_id"])
        self.assertEqual(body.decode().strip(), "hi there")
        self.assertEqual((header["turns"], header["possibly_blocked"], header["permission_denials"]), (1, None, []))
        self.assertIsNone(header.get("quota"), "only a failed run gets the limits diagnosis")
        self.assertFalse(self.meta(out["run_id"])["stdin_open"], "stdin closed once the one message had its result")

    def test_the_status_row_and_log(self):
        out = self.agy("start", "do it [[fake:write:out.txt]] [[fake:reply:done]]")
        self.wait_state(out["run_id"])
        row = self.status(out["run_id"])
        self.assertEqual((row["files_changed"], row["tool_calls"], row["turns"], row["messages"]), (["out.txt"], 1, 1, 1))
        self.assertEqual(row["native_id"], out["native_id"])
        log = self.cli("log", "--run", out["run_id"]).stdout.splitlines()
        self.assertTrue(log[0].startswith("init model=gemini-4-hydrogen mode=proceed-in-sandbox cwd="), log[0])
        self.assertIn("write out.txt", log)
        self.assertIn("msg done", log)
        self.assertEqual(log[-2:], ["result SUCCESS turns=1", f"run={out['run_id']} state=completed"])

    def test_full_reports_its_permission_mode(self):
        out = self.agy("start", "x", "--profile", "full")
        self.assertEqual((out["permission_mode"], out["mode_mismatch"]), ("always-proceed", False))
        self.wait_state(out["run_id"])

    def test_a_refused_model_fails_the_start(self):
        out = self.cli_json("start", "--engine", "agy", "--model", "no-such-model", "x", env={"FAKE_AGY_MODELS": "fail"}, expect=1)
        self.assertIn("is not recognized as a known model", out["error"])
        self.assertNotIn("next", out)

    def test_agy_missing_or_too_old_is_refused_up_front(self):
        out = self.cli_json("start", *AGY_RUN, "x", env={"FAKE_AGY_VERSION": "1.5.3"}, expect=1)
        self.assertIn("older than 1.5.20", out["error"])
        out = self.cli_json("start", *AGY_RUN, "x", env={"PATH": "/usr/bin:/bin"}, expect=1)
        self.assertIn("install the Antigravity CLI", out["error"])


class Endings(AgyCase):
    def test_an_error_result_fails_the_run_and_its_old_answer_is_not_the_answer(self):
        out = self.agy("start", "x [[fake:error:an earlier answer]]")
        row = self.wait_state(out["run_id"])
        self.assertEqual((row["state"], row["error"], row["exit_code"]), ("failed", "boom", 1))
        header, body = self.result_view("--run", out["run_id"])
        self.assertEqual(body, b"", "an ERROR result's response is not an answer")
        self.wait_for(lambda: self.meta(out["run_id"]).get("quota_after"), what="the limits read after the failure")
        header, _ = self.result_view("--run", out["run_id"])
        self.assertEqual(header["quota"]["scope"], "Gemini Models")
        self.assertEqual(header["quota"]["state"], "ok", "a diagnosis only: the run stays failed")

    def test_the_answer_is_the_last_successful_turn(self):
        """PR① GPT review: a session whose last result is an ERROR keeps the answer of its last SUCCESS turn (from schema.jsonl, with the captured interrupted result after it)."""
        a = engine("delegate.engine").adapter("agy")
        run = self.root / "r"
        run.mkdir()
        lines = (AGY_FIXTURES / "schema.jsonl").read_text().splitlines() + [l for l in (AGY_FIXTURES / "sigint.jsonl").read_text().splitlines() if '"event":"result"' in l]
        (run / "events.jsonl").write_text("\n".join(lines) + "\n")
        meta = {"state": "interrupted", "settings": {"schema_text": "{}", "model": "m"}, "messages": []}
        v = a.view(run, meta)
        self.assertEqual((v["json"], v["text"]), ({"answer": 25}, '{"answer":25}\n'))

    def test_a_turn_that_did_not_succeed_is_never_finishing(self):
        out = self.agy("start", "x [[fake:waiting]] [[fake:linger:4]]")
        self.assertEqual(self.wait_state(out["run_id"], timeout=30)["state"], "failed")
        self.assertNotIn("finishing_since", self.meta(out["run_id"]))

    def test_a_waiting_turn_fails(self):
        row = self.wait_state(self.agy("start", "x [[fake:waiting]]")["run_id"])
        self.assertEqual(row["state"], "failed")
        self.assertIn("WAITING", row["error"])

    def test_an_auto_denied_turn_completes_unanswered_and_needs_attention(self):
        out = self.agy("start", "run it [[fake:soft_deny]]", "--profile", "write")
        row = self.wait_state(out["run_id"])
        self.assertEqual(row["state"], "completed")
        self.assertEqual([(d["tool"], d["target"]) for d in row["permission_denials"]], [("run_command", "python3 t.py")])
        self.assertEqual([a["reason"] for a in row["attention"]], ["possibly_blocked"])
        header, body = self.result_view("--run", out["run_id"])
        self.assertEqual(body, b"")
        self.assertEqual(len(header["possibly_blocked"]), 1)
        self.assertIn("decide by the action denied", header["attention"][0]["note"])

    def test_the_attention_waits_for_the_answer_to_be_decided(self):
        """Real smoke (PR①): agy's result comes a moment before the run ends, and a wait that returned on `possibly_blocked` then printed a header still `running`. The attention counts once the answer is decided — ended or finishing."""
        a = engine("delegate.engine").adapter("agy")
        out = self.agy("start", "run it [[fake:soft_deny]]", "--profile", "write")
        self.wait_state(out["run_id"])
        meta = self.meta(out["run_id"])
        for state, reasons in (("running", []), ("finishing", ["possibly_blocked"]), ("completed", ["possibly_blocked"])):
            m = {**meta, "state": state}
            self.assertEqual([x["reason"] for x in a.attention(m, a.view(self.run_dir(out["run_id"]), m), time.time())], reasons, state)

    def test_an_auto_denied_member_shows_in_its_group(self):
        self.cli_json("batch", "--group", "g", "--engine", "agy", "--model", "gemini-4-hydrogen", "--effort", "low", "--task", "a [[fake:soft_deny]]", "--task", "b")
        proc = self.cli("result", "--group", "g", "--wait", timeout=60)
        header = json.loads(proc.stdout.split("\n", 1)[0])
        self.assertEqual(header["returned_because"], "ended")
        self.assertEqual([a["attention"][0]["reason"] for a in header["attention"]], ["possibly_blocked"])
        self.assertEqual([m["permission_denials"] for m in header["members"]], [1, 0])

    def test_the_moment_agy_takes_to_exit_is_not_finishing(self):
        """Real smoke (PR①): agy exits about a second after its stdin closes; a run marked finishing for that second ended a wait early on every run."""
        out = self.agy("start", "x [[fake:linger:1]] [[fake:reply:in]]")
        self.assertEqual(self.wait_state(out["run_id"])["state"], "completed")
        self.assertNotIn("finishing_since", self.meta(out["run_id"]))

    def test_a_group_wait_wakes_for_an_auto_denied_member_while_others_run(self):
        """PR① GPT review: the attention comes only once the member has ended, and a wait dropped every ended member's attention, so a group kept waiting on its slowest member."""
        self.env["DELEGATE_TEST_TIMINGS"] = json.dumps({**FAST_TIMINGS, "stall": 60})
        self.cli_json("batch", "--group", "w", "--engine", "agy", "--model", "gemini-4-hydrogen", "--effort", "low", "--task", "a [[fake:soft_deny]]", "--task", "b [[fake:sleep:25]]")
        began = time.time()
        proc = self.cli("result", "--group", "w", "--wait", timeout=60)
        header = json.loads(proc.stdout.split("\n", 1)[0])
        self.assertLess(time.time() - began, 15, "it waited for the sleeping member")
        self.assertEqual(header["returned_because"], "attention")
        self.assertEqual([a["attention"][0]["reason"] for a in header["attention"]], ["possibly_blocked"])
        again = json.loads(self.cli("result", "--group", "w", "--wait", "--wait-timeout", "2", timeout=60).stdout.split("\n", 1)[0])
        self.assertEqual(again["returned_because"], "timeout", "the same attention does not wake the next wait")
        self.cli_json("stop", "--group", "w")

    def test_a_process_that_outlives_its_answer_is_finishing(self):
        out = self.agy("start", "x [[fake:linger:8]] [[fake:reply:in]]")
        self.wait_state(out["run_id"], states=("finishing",))
        header, body = self.result_view("--run", out["run_id"])
        self.assertEqual(body.decode().strip(), "in", "the answer is decided once stdin closed")
        self.assertIn("still running something", header["note"])
        time.sleep(FAST_TIMINGS["finishing_attention"] + 0.5)
        self.assertIn("finishing", [a["reason"] for a in self.status(out["run_id"])["attention"]])
        self.assertEqual(self.wait_state(out["run_id"], timeout=30)["state"], "completed")


class StopAndResume(AgyCase):
    def test_stop_interrupts_and_the_conversation_resumes(self):
        out = self.agy("start", "x [[fake:sleep:30]]")
        self.wait_for(lambda: self.status(out["run_id"])["in_progress"], what="the command to run")
        self.assertEqual(self.status(out["run_id"])["in_progress"][0]["tool"], "run_command")
        stopped = self.cli_json("stop", "--run", out["run_id"])["stopped"][0]
        self.assertEqual((stopped["state"], stopped["signals_sent"][0]), ("interrupted", "SIGINT"))
        self.assertEqual(self.status(out["run_id"])["in_progress"], [])
        again = self.cli_json("resume", out["run_id"], "go on [[fake:reply:resumed]]")
        self.assertEqual(again["native_id"], out["native_id"])
        self.wait_state(again["run_id"])
        argv = self.agy_calls()[-1]["argv"]
        self.assertEqual(argv[argv.index("--conversation") + 1], out["native_id"])
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-4-hydrogen", "every recorded setting is sent again")
        _, body = self.result_view("--run", again["run_id"])
        self.assertEqual(body.decode().strip(), "resumed")
        self.assertEqual(self.status(again["run_id"])["turns"], 2)

    def test_one_live_run_per_conversation(self):
        out = self.agy("start", "x [[fake:sleep:30]]")
        refused = self.cli_json("resume", out["run_id"], "y", expect=1)
        self.assertIn("result --run", refused["instead"])
        self.cli_json("stop", "--run", out["run_id"])

    def test_a_conversation_the_registry_never_saw(self):
        cid = "0f1e2d3c-4b5a-4968-8778-695a4b3c2d1e"
        out = self.cli_json("resume", cid, "y", "--engine", "agy", "--profile", "read-only", "--cwd", str(self.project), "--model", "gemini-4-hydrogen", "--effort", "low")
        self.assertIn("not in the registry", out["note"])
        self.wait_state(out["run_id"])
        refused = self.cli_json("resume", "not-a-uuid", "y", "--engine", "agy", "--profile", "write", "--cwd", str(self.project), "--model", "gemini-4-hydrogen", "--effort", "low", expect=2)
        self.assertIn("conversation id", refused["error"])
        refused = self.cli_json("resume", cid.replace("0f", "1f"), "y", "--engine", "agy", "--profile", "write", "--cwd", str(self.project), expect=2)
        self.assertIn("--model is required", refused["error"])

    def test_send_is_refused_with_the_way_to_do_it(self):
        out = self.agy("start", "x [[fake:sleep:30]]")
        refused = self.cli_json("send", out["run_id"], "more", expect=1)
        self.assertIn("result --run", refused["instead"])
        self.assertIn("resume", refused["or"])
        self.cli_json("stop", "--run", out["run_id"])


class Schema(AgyCase):
    def test_the_answer_is_the_structured_output(self):
        schema = self.root / "s.json"
        schema.write_text(json.dumps({"type": "object", "properties": {"answer": {"type": "integer"}}}))
        out = self.agy("start", "x [[fake:schema:{\"answer\": 7}]]", "--schema", str(schema))
        self.wait_state(out["run_id"])
        doc = json.loads(self.cli("result", "--run", out["run_id"]).stdout)
        self.assertEqual(doc["json"], {"answer": 7})
        argv = self.agy_calls()[-1]["argv"]
        self.assertEqual(json.loads(open(argv[argv.index("--json-schema") + 1]).read()), {"type": "object", "properties": {"answer": {"type": "integer"}}})


class Groups(AgyCase):
    def test_three_engines_in_one_group_with_checkouts_of_their_own(self):
        tasks = self.root / "t.jsonl"
        lines = [
            {"prompt": "a [[fake:write:a.txt]]", "engine": "agy", "model": "gemini-4-hydrogen", "effort": "low"},
            {"prompt": "c", "engine": "claude", "model": "claude-test-model", "effort": "high"},
            {"prompt": "x", "engine": "codex", "model": "fake-big", "effort": "high"},
        ]
        tasks.write_text("".join(json.dumps(l) + "\n" for l in lines))
        out = self.cli_json("batch", "--group", "tri", "--worktree", "--tasks-file", str(tasks), timeout=120)
        self.assertEqual([r["engine"] for r in out["runs"]], ["agy", "claude", "codex"])
        agy_row = out["runs"][0]
        self.assertTrue(agy_row["worktree"].endswith(f"{agy_row['run_id']}/wt"), agy_row["worktree"])
        proc = self.cli("result", "--group", "tri", "--wait", timeout=120)
        header = json.loads(proc.stdout.split("\n", 1)[0])
        self.assertEqual(header["group_state"], "completed")
        self.assertTrue(os.path.exists(os.path.join(agy_row["worktree"], "a.txt")))
        self.assertIn(f"engine=agy run={agy_row['run_id']}", proc.stdout)
        cleaned = self.cli_json("clean", "--group", "tri", "--force")
        self.assertIn(agy_row["worktree"], [r["path"] for r in cleaned["removed"]])
        self.assertTrue(cleaned["name_released"])

    def test_a_member_is_told_its_group_and_checkout(self):
        self.cli_json("batch", "--group", "pair", "--worktree", "--engine", "agy", "--model", "gemini-4-hydrogen", "--effort", "low", "--task", "a", "--task", "b")
        self.cli("result", "--group", "pair", "--wait", timeout=60)
        message = self.agy_calls()[0]["messages"][0]
        self.assertIn("in group pair", message)
        self.assertIn("You are working in a git worktree at", message)


class Doctor(AgyCase):
    def test_a_ready_agy(self):
        d = self.cli_json("doctor", "--engine", "agy")
        a = d["engines"]["agy"]
        self.assertEqual((a["ok"], a["version"], a["floor"], a["auth"]["ok"]), (True, "1.5.20", "1.5.20", True))
        self.assertEqual(a["settings"]["exists"], False)
        self.assertEqual([g["name"] for g in a["quota"]["groups"]], ["Gemini Models", "Claude and GPT models"])

    def test_not_logged_in_is_a_blocker(self):
        proc = self.cli("doctor", "--engine", "agy", env={"FAKE_AGY_USAGE": "auth"}, timeout=90)
        self.assertEqual(proc.returncode, 3, proc.stdout)
        d = json.loads(proc.stdout)
        self.assertIn("agy: agy is not logged in; run `agy` once in a terminal and sign in", d["blockers"])

    def test_without_agy_the_others_still_pass(self):
        bare = self.root / "bin"
        bare.mkdir()
        for name in ("claude", "codex", "gh", "launchctl"):
            src = {"claude": "fake_claude", "codex": "fake_codex", "gh": "fake_gh", "launchctl": "fake_launchctl"}[name]
            os.symlink(os.path.join(os.path.dirname(__file__), "support", src, name), bare / name)
        proc = self.cli("doctor", env={"PATH": f"{bare}:/usr/bin:/bin"})
        d = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0, d["blockers"])
        self.assertFalse(d["engines"]["agy"]["installed"])
        self.assertIn("agy: agy is not on PATH; install the Antigravity CLI", d["warnings"])
        proc = self.cli("doctor", "--engine", "agy", env={"PATH": f"{bare}:/usr/bin:/bin"})
        self.assertEqual(proc.returncode, 3)
