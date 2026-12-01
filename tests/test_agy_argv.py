"""What an agy worker is started with: the argv each profile gets, re-sent every turn, the user's own deny rules carried into read-only, and what the first message says. The expected settings are the ones measured to hold each profile's boundary (.claude/plans/261201_agy/261201_agy 구현 기록.md, probes ①②⑥).
"""

from __future__ import annotations

import json
import unittest

from support.harness import Sandbox, engine

agy = engine("delegate.agy_cli")


def settings_of(argv):
    return json.loads(argv[argv.index("--settings") + 1])


class Profiles(unittest.TestCase):
    def argv(self, profile, **kw):
        return agy.build_argv({"profile": profile, "model": "m-1", "effort": "low"}, home="/Users/me", **kw)

    def test_every_session_reads_and_writes_stream_json_with_slash_commands_off(self):
        argv = self.argv("write")
        self.assertEqual(argv[:6], ["agy", "--input-format", "stream-json", "--output-format", "stream-json", "--disable-slash-commands"])
        self.assertEqual(argv[argv.index("--model") + 1], "m-1")
        self.assertEqual(argv[argv.index("--effort") + 1], "low")

    def test_read_only(self):
        s = settings_of(self.argv("read-only", user_deny=["command(rm)"]))
        self.assertEqual(s["permissions"]["deny"], ["write_file(*)", "command(rm)"], "the user's deny rules ride along: --settings replaces the deny list")
        self.assertEqual(s["permissions"]["allow"], ["read_file(*)", "write_file(/Users/me/.cache)"])
        self.assertEqual((s["toolPermission"], s["enableTerminalSandbox"], s["agentMode"], s["artifactReviewPolicy"]), ("proceed-in-sandbox", True, "", "always-proceed"))
        self.assertNotIn("--mode", self.argv("read-only"))
        self.assertNotIn("--dangerously-skip-permissions", self.argv("read-only"))

    def test_write(self):
        argv = self.argv("write", user_deny=["command(rm)"])
        self.assertEqual(argv[argv.index("--mode") + 1], "accept-edits")
        s = settings_of(argv)
        self.assertNotIn("deny", s["permissions"], "the user's deny list stays in force when the profile sets none")
        self.assertEqual(s["permissions"]["allow"], ["read_file(*)", "write_file(/Users/me/.cache)"])
        self.assertEqual((s["toolPermission"], s["enableTerminalSandbox"], s["artifactReviewPolicy"]), ("proceed-in-sandbox", True, "always-proceed"))

    def test_full(self):
        argv = self.argv("full")
        self.assertIn("--dangerously-skip-permissions", argv)
        self.assertEqual(settings_of(argv), {"artifactReviewPolicy": "always-proceed"}, "no permissions: the user's allow and deny apply as they are")

    def test_a_resumed_turn_names_its_conversation_and_a_schema_its_file(self):
        argv = self.argv("read-only", conversation="c-1", schema_path="/r/schema.json")
        self.assertEqual(argv[argv.index("--conversation") + 1], "c-1")
        self.assertEqual(argv[argv.index("--json-schema") + 1], "/r/schema.json")


class Started(Sandbox):
    def test_the_user_deny_rules_reach_a_read_only_run(self):
        conf = self.home / ".gemini" / "antigravity-cli"
        conf.mkdir(parents=True)
        (conf / "settings.json").write_text(json.dumps({"permissions": {"deny": ["command(curl)"], "allow": ["command(git)"]}}))
        out = self.agy("start", "look [[fake:reply:seen]]", "--profile", "read-only")
        self.wait_state(out["run_id"])
        argv = self.agy_calls()[-1]["argv"]
        self.assertEqual(settings_of(argv)["permissions"]["deny"], ["write_file(*)", "command(curl)"])

    def test_the_first_message_carries_the_run_context_then_the_prompt(self):
        out = self.agy("start", "count the files")
        self.wait_state(out["run_id"])
        call = self.agy_calls()[-1]
        self.assertEqual(len(call["messages"]), 1)
        message = call["messages"][0]
        self.assertTrue(message.startswith("[Run context: you are a non-interactive worker"), message[:80])
        self.assertTrue(message.endswith("\n\ncount the files"))
        self.assertIn("You cannot start other workers.", message)
        self.assertEqual(call["cwd"], str(self.project))
        self.assertEqual(call["env"].get("DELEGATE_RUN"), out["run_id"], "the marker that keeps a worker from starting workers")

    def test_an_unreadable_settings_file_is_a_profile_exception(self):
        conf = self.home / ".gemini" / "antigravity-cli"
        conf.mkdir(parents=True)
        (conf / "settings.json").write_text("{not json")
        out = self.agy("start", "x", "--profile", "read-only")
        self.assertEqual([e["setting"] for e in out["profile_exceptions"]], ["unreadable settings file"])
        self.assertIn("deny rules are not carried", out["profile_exceptions"][0]["effect"])
        self.wait_state(out["run_id"])


if __name__ == "__main__":
    unittest.main()
