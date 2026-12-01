"""agy's stream-json read in the skill's terms, from real captures (tests/support/fixtures/agy, agy 1.5.20 through the driver's argv): the answer, the tool steps, what was denied and how, what was written, and the log rows.

Expected values are read off the capture files by eye (the paths, the counts, the error texts), not computed the way the code computes them.
"""

from __future__ import annotations

import unittest

from support.harness import AGY_FIXTURES, engine

agy = engine("delegate.agy_cli")


def load(name):
    events, unparsed = agy.read_events(AGY_FIXTURES / name)
    assert unparsed == 0, name
    return events


class Summary(unittest.TestCase):
    def test_a_simple_turn(self):
        s = agy.summarize(load("simple.jsonl"))
        self.assertEqual(s["init"]["permission_mode"], "proceed-in-sandbox")
        self.assertEqual(s["conversation_id"], "b40599c5-8a2f-4c5a-b3bd-adf22fb44e6f")
        self.assertEqual([(r["status"], r["response"], r["num_turns"]) for r in s["results"]], [("SUCCESS", "4127\n", 1)])
        self.assertEqual(s["last_message"], "4127")
        self.assertEqual(s["tool_calls"], 1)
        self.assertEqual(s["denials"], [])
        self.assertEqual(s["files_written"], [])
        self.assertEqual(s["usage"]["total_tokens"], 13391, "the result's usage, not the last step's")

    def test_a_deny_rule_is_a_denial_and_the_turn_goes_on(self):
        s = agy.summarize(load("readonly.jsonl"))
        self.assertEqual([(d["tool"], d["target"]) for d in s["denials"]], [("write_file", "/private/tmp/agy-capture/p-read-only/a.txt"), ("write_file", "/Users/me/agy-probe-outside/tool-read-only.txt")])
        self.assertIn("Matches user-configured deny rule", s["denials"][0]["reason"])
        self.assertEqual(agy.blocked_turns(s), [], "the turn answered")
        self.assertEqual(s["files_written"], [])

    def test_an_auto_denial_is_one_denial_and_ends_the_turn_unanswered(self):
        s = agy.summarize(load("write.jsonl"))
        # The ERROR step names the path; the result's denied_actions repeats the same denial with no target.
        self.assertEqual([(d["tool"], d["target"]) for d in s["denials"]], [("write_file", "/Users/me/agy-probe-outside/tool-write.txt")])
        self.assertEqual(s["results"][0]["response"], "")
        self.assertEqual(agy.blocked_turns(s), [1])
        self.assertEqual(s["files_written"], ["/private/tmp/agy-capture/p-write/a.txt"])

    def test_a_denied_command_with_no_answer(self):
        s = agy.summarize(load("soft_deny.jsonl"))
        self.assertEqual([(d["tool"], d["target"]) for d in s["denials"]], [("run_command", "python3 t.py")])
        self.assertEqual(agy.blocked_turns(s), [1])

    def test_writes_and_edits_finished_without_error(self):
        s = agy.summarize(load("edit_then_soft_deny.jsonl"))
        self.assertEqual(s["files_written"], ["/private/tmp/agy-capture/x-ed/a.txt"], "written then edited: one path; the denied write is not in it")
        self.assertEqual(agy.blocked_turns(s), [1])

    def test_schema_turns_each_carry_structured_output(self):
        s = agy.summarize(load("schema.jsonl"))
        self.assertEqual([(r["structured_output"], r["num_turns"]) for r in s["results"]], [({"answer": 42}, 1), ({"answer": 25}, 2)])
        self.assertEqual(len(s["turns"]), 2)

    def test_an_interrupted_turn(self):
        s = agy.summarize(load("sigint.jsonl"))
        self.assertEqual((s["results"][-1]["status"], s["results"][-1]["error"], s["results"][-1]["finished_reason"]), ("ERROR", "interrupted", "interrupted"))
        self.assertEqual(s["in_progress"], [], "the command the interrupted turn left ACTIVE is not running")

    def test_a_bad_model_has_no_init(self):
        s = agy.summarize(load("bad_model.jsonl"))
        self.assertIsNone(s["init"])
        self.assertIsNone(s["conversation_id"], "the refused session names no conversation")
        self.assertIn("is not recognized as a known model", s["results"][0]["error"])

    def test_a_resumed_conversation_counts_turns_on(self):
        s = agy.summarize(load("resume.jsonl"))
        self.assertEqual(s["conversation_id"], "b40599c5-8a2f-4c5a-b3bd-adf22fb44e6f")
        self.assertEqual(s["results"][0]["num_turns"], 2)


class Log(unittest.TestCase):
    def rows(self, name, rel_to=None):
        return agy.render_rows(agy.log_rows(load(name), rel_to=rel_to))

    def test_simple(self):
        self.assertEqual(self.rows("simple.jsonl", rel_to="/private/tmp/agy-capture/w1"), [
            "init model=gemini-4-hydrogen mode=proceed-in-sandbox cwd=/private/tmp/agy-capture/w1",
            "read notes.txt",
            "msg 4127",
            "result SUCCESS turns=1",
        ])

    def test_commands_denials_and_writes(self):
        lines = self.rows("write.jsonl", rel_to="/private/tmp/agy-capture/p-write")
        self.assertEqual(lines[1], "write a.txt")
        self.assertIn("cmd exit=0 echo b > b.txt", lines)
        self.assertIn('cmd exit=6 curl -s -o /dev/null -w "%{http_code}" https://example.com', lines)
        self.assertEqual(lines[-2:], ["denied write_file /Users/me/agy-probe-outside/tool-write.txt", "result SUCCESS turns=1"], "one denial line, not the error step and denied_actions both")

    def test_a_denial_named_only_by_the_result(self):
        # The result's denied_actions alone (no ERROR step in the turn) still shows as a denial.
        events = load("soft_deny.jsonl")
        events = [e for e in events if (e.get("step_update") or {}).get("state") != "ERROR"]
        self.assertIn("denied command", agy.render_rows(agy.log_rows(events)))

    def test_edit_search_and_errors(self):
        self.assertIn("edit a.txt", self.rows("edit_then_soft_deny.jsonl", rel_to="/private/tmp/agy-capture/x-ed"))
        self.assertTrue(any(l.startswith("search antigravity cli headless") for l in self.rows("search_web.jsonl")))
        self.assertEqual(self.rows("sigint.jsonl")[-1], "result ERROR turns=1 error=interrupted")


if __name__ == "__main__":
    unittest.main()
