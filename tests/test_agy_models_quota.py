"""What an agy worker can run on and how much is left: `agy models` grouped by model with its efforts, the effort rules a new run is held to, `/usage` groups matched to models by display name, a start refused only when its model's group is used up with a reset to come and no paid credits, and the way over — another engine, or agy's other group.

Expected values come from real captures (agy 1.5.20): tests/support/fixtures/agy/models.txt (`agy models`) and usage.json (`agy -p /usage --output-format json`). Reset times are moved into the future, and a bucket emptied, where a test needs a limit in force; everything else is as captured.
"""

from __future__ import annotations

import json
import time
import unittest
from datetime import datetime, timezone

from support.harness import AGY_FIXTURES, AGY_RUN, Sandbox, engine

agy = engine("delegate.agy_cli")


class ModelList(unittest.TestCase):
    def test_grouped_by_model_with_their_efforts(self):
        models = {m["model"]: m for m in agy.parse_models((AGY_FIXTURES / "models.txt").read_text())}
        self.assertEqual(list(models), ["gemini-4-neon", "gemini-4-carbon", "gemini-4-hydrogen", "gemini-pro-orchestrator-neon", "gemini-pro-orchestrator", "gemini-pro-orchestrator-argon", "claude-opus-5-5", "claude-sonnet-5-5"])
        self.assertEqual(models["gemini-4-hydrogen"], {"model": "gemini-4-hydrogen", "display_name": "Gemini 4 Hydrogen", "efforts": ["low", "medium", "high", "xhigh"], "slugs": ["gemini-4-hydrogen-low", "gemini-4-hydrogen-medium", "gemini-4-hydrogen-high", "gemini-4-hydrogen-xhigh"]})
        self.assertEqual(models["gemini-4-carbon"]["efforts"], ["low", "medium", "high"])
        # "(Neon)" in a label is not an effort: the slug is the model, and it takes none.
        self.assertEqual(models["gemini-pro-orchestrator-neon"], {"model": "gemini-pro-orchestrator-neon", "display_name": "Orchestrator (Neon)", "efforts": [], "slugs": []})
        self.assertEqual(models["claude-opus-5-5"]["display_name"], "Claude Opus 5.5")


class UsageGroups(unittest.TestCase):
    def test_groups_windows_and_names(self):
        groups = agy.parse_usage(json.loads((AGY_FIXTURES / "usage.json").read_text()))
        self.assertEqual([g["name"] for g in groups], ["Gemini Models", "Claude and GPT models"])
        self.assertEqual(groups[1]["models"], ["Claude Opus 5.5", "Claude Sonnet 5.5"])
        self.assertIn("Orchestrator (Neon)", groups[0]["models"])
        self.assertEqual([(w["window"], w["used_percent"]) for w in groups[0]["windows"]], [("weekly", 1.4), ("5h", 3.8)])
        self.assertEqual(groups[0]["windows"][0]["resets_at"], datetime(2026, 12, 8, 1, 46, 22, tzinfo=timezone.utc).timestamp())


def usage_file(path, *, empty=(), resets_in=3600, never=()):
    """The captured /usage with the named (group, window) buckets used up, resetting `resets_in` from now, or (in `never`) reset to the epoch a bucket never used reports."""
    answer = json.loads((AGY_FIXTURES / "usage.json").read_text())
    for g in answer["command"]["data"]["groups"]:
        for b in g["buckets"]:
            if (g["name"], b["window"]) in empty:
                b["remaining_fraction"] = 0
                b["reset_time"] = datetime.fromtimestamp(time.time() + resets_in, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if (g["name"], b["window"]) in never:
                b["reset_time"] = "1970-01-01T00:00:00Z"
    path.write_text(json.dumps(answer))
    return str(path)


class Efforts(Sandbox):
    def start_with(self, *args, expect):
        return self.cli_json("start", "--engine", "agy", *args, "x", expect=expect)

    def test_a_model_that_takes_efforts_needs_one(self):
        out = self.start_with("--model", "gemini-4-hydrogen", expect=2)
        self.assertEqual(out["valid_efforts"], ["low", "medium", "high", "xhigh"])
        out = self.start_with("--model", "gemini-4-carbon", "--effort", "xhigh", expect=2)
        self.assertIn("does not take effort 'xhigh'", out["error"])

    def test_a_slug_that_carries_an_effort(self):
        out = self.start_with("--model", "gemini-4-neon-high", "--effort", "low", expect=2)
        self.assertIn("conflicts", out["error"])
        self.wait_state(self.start_with("--model", "gemini-4-neon-high", expect=0)["run_id"])
        self.wait_state(self.start_with("--model", "gemini-4-neon-high", "--effort", "high", expect=0)["run_id"])

    def test_a_model_that_takes_no_effort(self):
        out = self.start_with("--model", "gemini-pro-orchestrator", "--effort", "high", expect=2)
        self.assertIn("takes no effort", out["error"])
        run = self.start_with("--model", "gemini-pro-orchestrator", expect=0)
        self.wait_state(run["run_id"])
        self.assertNotIn("--effort", self.agy_calls()[-1]["argv"])

    def test_an_unknown_model(self):
        out = self.start_with("--model", "gemini-9", "--effort", "low", expect=2)
        self.assertIn("gemini-4-neon", out["known_models"])

    def test_without_the_list_nothing_is_checked(self):
        out = self.cli_json("start", "--engine", "agy", "--model", "gemini-9", "--effort", "low", "x", env={"FAKE_AGY_MODELS": "fail"})
        self.wait_state(out["run_id"], env={"FAKE_AGY_MODELS": "fail"})

    def test_a_new_model_on_resume_does_not_inherit_the_effort(self):
        first = self.agy("start", "x")
        self.wait_state(first["run_id"])
        again = self.cli_json("resume", first["run_id"], "y", "--model", "gemini-pro-orchestrator")
        self.wait_state(again["run_id"])
        argv = self.agy_calls()[-1]["argv"]
        self.assertNotIn("--effort", argv)
        self.assertEqual(argv[argv.index("--conversation") + 1], first["native_id"] or self.status(first["run_id"])["native_id"])


class Limits(Sandbox):
    def test_models_lists_each_model_with_its_group(self):
        out = self.cli_json("models", "--engine", "agy")["engines"]["agy"]
        groups = {m["model"]: m["group"] for m in out["models"]}
        self.assertEqual((groups["gemini-4-hydrogen"], groups["gemini-pro-orchestrator"], groups["claude-opus-5-5"]), ("Gemini Models", "Gemini Models", "Claude and GPT models"))
        q = out["quota"]
        self.assertEqual((q["state"], q["source"], q["credits"]), ("unknown", "agy -p /usage", "off"), "no model named: no single group; no settings file: no credits")
        self.assertEqual([g["name"] for g in q["groups"]], ["Gemini Models", "Claude and GPT models"])

    def test_a_used_up_group_refuses_its_models_and_offers_the_other_group(self):
        env = {"FAKE_AGY_USAGE_FILE": usage_file(self.root / "u.json", empty={("Gemini Models", "5h")})}
        out = self.cli_json("start", *AGY_RUN, "--profile", "read-only", "x", env=env, expect=1)
        self.assertEqual((out["error"], out["engine"], out["source"]), ("quota_exhausted", "agy", "agy -p /usage"))
        self.assertTrue(out["resets_at"])
        self.assertEqual(out["engines"], ["claude", "codex"])
        same = out["same_engine"]
        self.assertEqual((same["group"], same["models"]), ("Claude and GPT models", ["claude-opus-5-5", "claude-sonnet-5-5"]))
        self.assertIn("start --engine agy", same["instead"])
        self.assertIn("--profile read-only", same["instead"])
        self.assertEqual(self.agy_calls(), [], "nothing started")
        ok = self.cli_json("start", "--engine", "agy", "--model", "claude-sonnet-5-5", "--effort", "low", "x", env=env)
        self.wait_state(ok["run_id"], env=env)

    def test_both_windows_used_up_resets_at_the_later(self):
        env = {"FAKE_AGY_USAGE_FILE": usage_file(self.root / "u.json", empty={("Gemini Models", "5h"), ("Gemini Models", "weekly")}, resets_in=7200)}
        out = self.cli_json("start", *AGY_RUN, "x", env=env, expect=1)
        resets = datetime.fromisoformat(out["resets_at"]).timestamp()
        self.assertGreater(resets, time.time() + 7000)

    def test_a_reset_that_passed_or_never_came_refuses_nothing(self):
        env = {"FAKE_AGY_USAGE_FILE": usage_file(self.root / "u.json", empty={("Gemini Models", "5h")}, resets_in=-60)}
        self.wait_state(self.cli_json("start", *AGY_RUN, "x", env=env)["run_id"], env=env)
        env = {"FAKE_AGY_USAGE_FILE": usage_file(self.root / "v.json", empty={("Gemini Models", "5h")}, never={("Gemini Models", "5h")})}
        self.wait_state(self.cli_json("start", *AGY_RUN, "x", env=env)["run_id"], env=env)

    def test_paid_credits_or_unread_settings_refuse_nothing(self):
        env = {"FAKE_AGY_USAGE_FILE": usage_file(self.root / "u.json", empty={("Gemini Models", "5h")})}
        conf = self.home / ".gemini" / "antigravity-cli"
        conf.mkdir(parents=True)
        (conf / "settings.json").write_text(json.dumps({"useG1Credits": True}))
        self.wait_state(self.cli_json("start", *AGY_RUN, "x", env=env)["run_id"], env=env)
        (conf / "settings.json").write_text("{broken")
        self.wait_state(self.cli_json("start", *AGY_RUN, "--profile", "write", "x", env=env)["run_id"], env=env)

    def test_a_sliver_left_is_not_used_up(self):
        """PR① GPT review: 0.04% left rounds to 100.0% used, which must not refuse."""
        path = self.root / "u.json"
        usage_file(path, empty={("Gemini Models", "5h")})
        answer = json.loads(path.read_text())
        answer["command"]["data"]["groups"][0]["buckets"][1]["remaining_fraction"] = 0.0004
        path.write_text(json.dumps(answer))
        env = {"FAKE_AGY_USAGE_FILE": str(path)}
        self.wait_state(self.cli_json("start", *AGY_RUN, "x", env=env)["run_id"], env=env)

    def test_a_reading_from_a_failed_usage_call_refuses_nothing(self):
        env = {"FAKE_AGY_USAGE_FILE": usage_file(self.root / "u.json", empty={("Gemini Models", "5h")}), "FAKE_AGY_USAGE_EXIT": "1"}
        self.wait_state(self.cli_json("start", *AGY_RUN, "x", env=env)["run_id"], env=env)

    def test_a_malformed_reading_is_unknown_not_a_crash(self):
        path = self.root / "bad.json"
        good = json.loads((AGY_FIXTURES / "usage.json").read_text())
        error_envelope = {**json.loads(usage_file(self.root / "e.json", empty={("Gemini Models", "5h")}) and (self.root / "e.json").read_text()), "status": "ERROR"}
        odd_window = json.loads(usage_file(self.root / "w.json", empty={("Gemini Models", "5h")}) and (self.root / "w.json").read_text())
        odd_window["command"]["data"]["groups"][0]["buckets"][1]["window"] = "daily"
        nan_room = json.loads(json.dumps(good).replace('"remaining_fraction":0.9929615259170532', '"remaining_fraction":NaN'))
        for bad in (error_envelope, odd_window, nan_room, {"command": {"data": {"groups": [None]}}}, {"command": {"data": {"groups": [{"name": "G", "description": 5, "buckets": [None, {"remaining_fraction": "x", "reset_time": 7}]}]}}}):
            path.write_text(json.dumps(bad))
            env = {"FAKE_AGY_USAGE_FILE": str(path)}
            self.wait_state(self.cli_json("start", *AGY_RUN, "x", env=env)["run_id"], env=env)
            q = self.cli_json("models", "--engine", "agy", env=env)["engines"]["agy"]["quota"]
            self.assertEqual(q["state"], "unknown")
            self.cli_json("doctor", "--engine", "agy", env=env)

    def test_the_other_group_is_offered_only_on_a_reading_of_both_its_windows(self):
        path = self.root / "u.json"
        usage_file(path, empty={("Gemini Models", "5h")})
        answer = json.loads(path.read_text())
        answer["command"]["data"]["groups"][1]["buckets"] = []
        path.write_text(json.dumps(answer))
        out = self.cli_json("start", *AGY_RUN, "x", env={"FAKE_AGY_USAGE_FILE": str(path)}, expect=1)
        self.assertNotIn("same_engine", out)

    def test_the_same_engine_way_over_leaves_the_effort_to_the_model(self):
        env = {"FAKE_AGY_USAGE_FILE": usage_file(self.root / "u.json", empty={("Claude and GPT models", "5h")})}
        out = self.cli_json("start", "--engine", "agy", "--model", "claude-sonnet-5-5", "--effort", "low", "x", env=env, expect=1)
        same = out["same_engine"]
        self.assertIn("gemini-pro-orchestrator", same["models"], "a model of the group that takes no effort")
        self.assertNotIn("--effort", same["instead"])
        self.assertIn("--effort", same["why"])

    def test_an_unreadable_usage_refuses_nothing(self):
        self.wait_state(self.cli_json("start", *AGY_RUN, "x", env={"FAKE_AGY_USAGE": "fail"})["run_id"], env={"FAKE_AGY_USAGE": "fail"})

    def test_a_batch_reads_the_limits_once(self):
        out = self.cli_json("batch", "--group", "two", "--engine", "agy", "--model", "gemini-4-hydrogen", "--effort", "low", "--task", "a", "--task", "b")
        self.assertEqual(out["spawned"], 2)
        self.assertEqual(self.agy_queries("usage"), 1)
        self.assertEqual(self.agy_queries("models"), 1)

    def test_a_batch_member_refused_keeps_the_same_engine_way_over(self):
        env = {"FAKE_AGY_USAGE_FILE": usage_file(self.root / "u.json", empty={("Gemini Models", "5h")})}
        out = self.cli_json("batch", "--group", "lim", "--engine", "agy", "--model", "gemini-4-hydrogen", "--effort", "low", "--task", "a", env=env)
        row = out["runs"][0]
        self.assertEqual(row["error"], "quota_exhausted")
        self.assertEqual(row["same_engine"]["group"], "Claude and GPT models")


if __name__ == "__main__":
    unittest.main()
