"""Messages into a live agy run: each written to stdin runs as the next turn and gets its own result (two_turns.jsonl: a message written mid-turn, answered after it in a second result, `num_turns` 1 → 2), stdin closes once every written message has its result, `--interrupt` is refused because agy has no way to end a turn for a message, a message starting with `/` reaches the model as text (slash commands are off: slash_kill.jsonl shows a `/model` ending the session when they are on), and which messages were answered.
"""

from __future__ import annotations

import json
import time

from support.harness import AGY_FIXTURES, FAST_TIMINGS, Sandbox, engine


class AgySend(Sandbox):
    def meta(self, run_id):
        return json.loads((self.run_dir(run_id) / "meta.json").read_text())

    def live(self, prompt="x [[fake:sleep:6]] [[fake:reply:first]]"):
        out = self.agy("start", prompt)
        self.wait_for(lambda: self.status(out["run_id"])["in_progress"], what="the first turn to run")
        return out

    def test_a_message_mid_turn_is_the_next_turn(self):
        out = self.live()
        sent = self.cli_json("send", out["run_id"], "and then [[fake:reply:second]]")
        self.assertEqual((sent["engine"], sent["priority"], sent["delivered"]), ("agy", "next", True))
        row = self.wait_state(out["run_id"])
        self.assertEqual((row["state"], row["turns"], row["messages"]), ("completed", 2, 2))
        header, body = self.result_view("--run", out["run_id"])
        self.assertEqual(body.decode().strip(), "second", "the last turn's answer")
        self.assertEqual([m["uuid"] for m in header["answered"]], [sent["message_uuid"]])
        self.assertEqual((header["unanswered"], header["last_message_unanswered"]), ([], False))
        call = self.agy_calls()[-1]
        self.assertEqual(len(call["messages"]), 2)
        self.assertEqual(call["messages"][1], "and then [[fake:reply:second]]", "a send goes in as written, with no run context")

    def test_stdin_stays_open_until_every_message_has_its_result(self):
        out = self.live()
        self.cli_json("send", out["run_id"], "b [[fake:sleep:3]] [[fake:reply:b]]")
        self.wait_for(lambda: self.meta(out["run_id"]).get("stdin_closed_at") or self.status(out["run_id"])["turns"] == 2, timeout=30, what="the second result or a close")
        self.assertEqual(self.wait_state(out["run_id"])["turns"], 2, "stdin did not close after the first result")

    def test_a_slash_message_is_text(self):
        out = self.live()
        self.cli_json("send", out["run_id"], "/model")
        self.wait_state(out["run_id"])
        _, body = self.result_view("--run", out["run_id"])
        self.assertEqual(body.decode().strip(), "ok: /model")

    def test_interrupt_is_refused_with_the_way_to_do_it(self):
        out = self.live("x [[fake:sleep:30]]")
        refused = self.cli_json("send", out["run_id"], "stop that", "--interrupt", expect=1)
        self.assertIn("result --run", refused["instead"])
        self.assertIn("resume", refused["or"])
        self.assertEqual(self.meta(out["run_id"])["messages"][1:], [], "nothing was queued")
        self.cli_json("stop", "--run", out["run_id"])

    def test_an_ended_run_points_to_resume_and_a_live_one_to_send(self):
        out = self.live("x [[fake:sleep:30]]")
        self.assertIn(f"send {out['run_id']}", self.cli_json("resume", out["run_id"], "more", expect=1)["instead"])
        self.cli_json("stop", "--run", out["run_id"])
        refused = self.cli_json("send", out["run_id"], "more", expect=1)
        self.assertIn(f"resume {out['run_id']}", refused["instead"])

    def test_limit(self):
        out = self.live("x [[fake:sleep:30]]")
        for i in range(16):
            self.cli_json("send", out["run_id"], f"m{i}")
        refusal = self.cli_json("send", out["run_id"], "one too many", expect=1)
        self.assertIn("16", refusal["error"])
        self.assertNotIn(" send ", refusal["instead"])
        self.cli_json("stop", "--run", out["run_id"])

    def test_a_session_an_error_ends_keeps_the_last_answer_and_names_the_unanswered(self):
        out = self.live()
        sent = self.cli_json("send", out["run_id"], "b [[fake:error]]")
        row = self.wait_state(out["run_id"])
        self.assertEqual((row["state"], row["error"]), ("failed", "boom"))
        header, body = self.result_view("--run", out["run_id"])
        self.assertEqual(body.decode().strip(), "first", "the ERROR result carries the earlier answer, which stays the earlier turn's")
        self.assertEqual([m["uuid"] for m in header["unanswered"]], [sent["message_uuid"]])
        self.assertTrue(header["last_message_unanswered"])


class GroupWaitPerMessage(Sandbox):
    def test_a_blocked_turn_shows_while_a_later_turn_runs(self):
        """PR② review: a turn an auto-denial ended is settled once another message follows it, so the group wait returns for it before the run's last turn ends."""
        self.env["DELEGATE_TEST_TIMINGS"] = json.dumps({**FAST_TIMINGS, "stall": 60})
        out = self.cli_json("batch", "--group", "one", "--engine", "agy", "--model", "gemini-4-hydrogen", "--effort", "low", "--task", "a [[fake:sleep:3]] [[fake:soft_deny]]", "--task", "b [[fake:sleep:60]]")
        a = out["runs"][0]["run_id"]
        self.cli_json("send", a, "then [[fake:sleep:25]] [[fake:reply:done]]")
        began = time.time()
        first = json.loads(self.cli("result", "--group", "one", "--wait", "--wait-timeout", "40", timeout=60).stdout.split("\n", 1)[0])
        self.assertEqual(first["returned_because"], "attention")
        self.assertLess(time.time() - began, 15, "it waited for the second turn")
        self.assertEqual(self.status(a)["state"], "running")
        self.cli_json("stop", "--group", "one")

    def test_a_second_blocked_turn_wakes_the_next_group_wait(self):
        """PR① third review (b): what was reported is the message, not the reason — a second turn an auto-denial ended is new."""
        self.env["DELEGATE_TEST_TIMINGS"] = json.dumps({**FAST_TIMINGS, "stall": 60})
        out = self.cli_json("batch", "--group", "two", "--engine", "agy", "--model", "gemini-4-hydrogen", "--effort", "low", "--task", "a [[fake:sleep:3]] [[fake:soft_deny]]", "--task", "b [[fake:sleep:60]]")
        a = out["runs"][0]["run_id"]
        sent = self.cli_json("send", a, "again [[fake:sleep:10]] [[fake:soft_deny]]")

        def blocked(h):
            return [u for m in h["attention"] or [] for x in m["attention"] if x["reason"] == "possibly_blocked" for u in x["uuids"]]

        first = json.loads(self.cli("result", "--group", "two", "--wait", "--wait-timeout", "30", timeout=60).stdout.split("\n", 1)[0])
        self.assertEqual((first["returned_because"], sent["message_uuid"] in blocked(first)), ("attention", False), "the first turn's, before the second ends")
        second = json.loads(self.cli("result", "--group", "two", "--wait", "--wait-timeout", "30", timeout=60).stdout.split("\n", 1)[0])
        self.assertEqual(second["returned_because"], "attention", second)
        self.assertEqual(blocked(second), [sent["message_uuid"]], "only the message no wait reported")
        third = json.loads(self.cli("result", "--group", "two", "--wait", "--wait-timeout", "3", timeout=60).stdout.split("\n", 1)[0])
        self.assertEqual(third["returned_because"], "timeout")
        self.cli_json("stop", "--group", "two")

class SingleRunWaitPerMessage(Sandbox):
    def test_a_second_blocked_turn_wakes_a_second_wait_on_the_run(self):
        """PR② re-review: a single-run wait compares the messages attention names with those named when it began, not the reason alone."""
        self.env["DELEGATE_TEST_TIMINGS"] = json.dumps({**FAST_TIMINGS, "stall": 60})
        out = self.agy("start", "a [[fake:sleep:2]] [[fake:soft_deny]]")
        self.cli_json("send", out["run_id"], "b [[fake:sleep:6]] [[fake:soft_deny]]")
        third = self.cli_json("send", out["run_id"], "c [[fake:sleep:40]]")
        first = json.loads(self.cli("result", "--run", out["run_id"], "--wait", "--wait-timeout", "20", timeout=60).stdout.split("\n", 1)[0])
        self.assertEqual(first["returned_because"], "attention")
        second = json.loads(self.cli("result", "--run", out["run_id"], "--wait", "--wait-timeout", "20", timeout=60).stdout.split("\n", 1)[0])
        self.assertEqual(second["returned_because"], "attention", "the second blocked turn is new")
        self.cli_json("stop", "--run", out["run_id"])


class SlashCommandsOff(Sandbox):
    def test_every_session_turns_them_off(self):
        argv = engine("delegate.agy_cli").build_argv({"profile": "write", "model": "m", "effort": None}, home="/h")
        self.assertIn("--disable-slash-commands", argv)

    def test_with_them_on_a_slash_message_ends_the_session(self):
        # Why the flag is there: the captured `/model` mid-session ends it with exit 2 and an ERROR result carrying the previous answer (slash_kill.jsonl), which the fake reproduces.
        results = [json.loads(l)["result"] for l in (AGY_FIXTURES / "slash_kill.jsonl").read_text().splitlines() if '"event":"result"' in l]
        self.assertEqual([(r["status"], r["response"]) for r in results], [("SUCCESS", "before\n"), ("ERROR", "before\n")])
