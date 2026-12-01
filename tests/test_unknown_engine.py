"""A registry can hold a run of an engine this version of the skill does not drive — one a newer version recorded, as v0.1.1 met agy runs once v0.2.0 ran in the same project. Reading the registry must not fail on it: the listing shows the others and names it, and a command about that run says to update the skill."""

from __future__ import annotations

import json

from support.harness import Sandbox


class UnknownEngine(Sandbox):
    def make(self):
        first = self.codex("start", "x")
        self.wait_state(first["run_id"])
        other = self.codex("start", "y")
        self.wait_state(other["run_id"])
        meta_path = self.run_dir(other["run_id"]) / "meta.json"
        meta = json.loads(meta_path.read_text())
        meta["engine"] = "zzz"
        meta_path.write_text(json.dumps(meta))
        return first["run_id"], other["run_id"]

    def test_the_listing_shows_the_others_and_names_it(self):
        known, unknown = self.make()
        out = self.cli_json("status")
        self.assertEqual([r["run_id"] for r in out["runs"]], [known])
        self.assertEqual(out["other_engine_runs"], [{"run_id": unknown, "engine": "zzz"}])

    def test_a_command_about_it_says_to_update_the_skill(self):
        _, unknown = self.make()
        for args in (("status", "--run", unknown), ("result", "--run", unknown), ("log", "--run", unknown)):
            proc = self.cli(*args)
            self.assertEqual(proc.returncode, 1, (args, proc.stdout))
            self.assertIn("update the skill", json.loads(proc.stdout)["error"])

    def test_a_group_shows_the_member_as_unreadable(self):
        out = self.cli_json("batch", "--group", "g", "--engine", "codex", "--model", "fake-big", "--effort", "high", "--task", "a", "--task", "b")
        for r in out["runs"]:
            self.wait_state(r["run_id"])
        meta_path = self.run_dir(out["runs"][1]["run_id"]) / "meta.json"
        meta = json.loads(meta_path.read_text())
        meta["engine"] = "zzz"
        meta_path.write_text(json.dumps(meta))
        st = self.cli_json("status", "--group", "g")
        self.assertIn("update the skill", st["members"][1]["error"])
        self.assertEqual((st["group_state"], st["running"]), ("completed", []), "its recorded state still counts")
        proc = self.cli("result", "--group", "g")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        header = json.loads(proc.stdout.split("\n", 1)[0])
        self.assertIn("update the skill", header["members"][1]["error"])
