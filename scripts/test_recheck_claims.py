"""Exercise the standalone recheck list from an installed copy."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class RecheckTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        skill = Path(__file__).resolve().parents[1] / ".claude/skills/gauntlet-verify"
        self.script = shutil.copy(skill / "recheck_claims.py", self.root)

    def run_plan(self, data, *changes, code=0, stages=False):
        path = self.root / "claims.json"
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        args = [arg for name in changes for arg in ("--changed", name)]
        if stages:
            args.append("--stages")
        result = subprocess.run([sys.executable, self.script, path, *args], cwd=self.root,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        if code:
            self.assertEqual(result.stdout, "")
            return result.stderr
        return json.loads(result.stdout)["stages" if stages else "recheck"]

    def test_deadline_compares_staffing_and_leaves_selected_timeline_intact(self):
        claims, minutes = self.root / "claims.json", self.root / "minutes.json"
        claims.write_text(json.dumps({"a": [], "b": [], "c": ["a", "b"]}))
        minutes.write_text(json.dumps({"a": 5, "b": 3, "c": 2}))
        args = [sys.executable, self.script, claims, "--changed", "a", "--changed", "b",
                "--stages", "--minutes", minutes, "--duration-first", "--workers", "3"]
        ordinary = json.loads(subprocess.check_output(args))
        for deadline, first in [(10, 1), (7, 2), (6, None)]:
            report = json.loads(subprocess.check_output([*args, "--deadline", str(deadline)]))
            self.assertEqual(report.pop("staffing"), {"deadlineMinutes": deadline,
                "finishMinutesByWorkerCount": [10, 7, 7], "firstCountMeetingDeadline": first})
            self.assertEqual(report, ordinary)
        for extra in [["0"], ["5", "--deadline", "10"]]:
            self.assertNotEqual(subprocess.run([*args, "--deadline", *extra], capture_output=True).returncode, 0)
        self.assertNotEqual(subprocess.run([*args[:-1], "33", "--deadline", "8"], capture_output=True).returncode, 0)

    def test_scoped_estimates_change_import_and_deadline_explanations(self):
        graph, times, changes = [self.root / f"{key}.json" for key in ("claims", "times", "changes")]
        graph.write_text(json.dumps({"A": [], "B": ["A"], "C": []}))
        times.write_text(json.dumps({"A": 6, "B": 4}))
        changes.write_text(json.dumps(["A", "A"]))
        args = [sys.executable, self.script, graph, "--changed-file", changes,
                "--workers", "2", "--minutes", times, "--scoped-minutes"]

        def run(*extra, code=0):
            result = subprocess.run([*args, *extra], text=True, capture_output=True)
            self.assertEqual(result.returncode, code, result.stderr)
            return json.loads(result.stdout) if result.stdout else result.stderr

        report = run("--stages", "--deadline", "9", "--explain-deadline",
                     "--target", "B", "--target", "C", "--target-times")
        self.assertEqual(report["deadlineEvidence"], {"criticalPath": ["A", "B"], "criticalMinutes": 10,
                         "unavoidableDelayMinutes": 1, "workMinutes": 10, "minimumWorkersByVolume": 2,
                         "capacityShortfallMinutes": 0})
        self.assertEqual(report["targetTimes"], [{"target": "B", "finish": 10, "status": "scheduled"},
                                                 {"target": "C", "finish": None, "status": "unaffected"}])
        self.assertIn("C", run("--stages", "--changed", "C", code=1))
        graph.write_text(json.dumps({"A": ["A"], "B": ["A"], "C": []}))
        times.write_text("{}")
        blocked = run("--diagnose", "--target", "B", "--target-times", code=2)
        self.assertEqual(blocked["targetTimes"], [{"target": "B", "finish": None, "status": "blocked"}])
        graph.write_text(json.dumps(dict.fromkeys("ABC", [])))
        times.write_text(json.dumps(dict.fromkeys("ABC", 5)))
        changes.write_text(json.dumps(["A", "B"]))
        independent = run("--stages", "--changed", "C", "--deadline", "9", "--explain-deadline")
        self.assertIsNone(independent["staffing"]["firstCountMeetingDeadline"])
        self.assertEqual(independent["deadlineEvidence"]["unavoidableDelayMinutes"], 0)
        self.assertEqual(independent["deadlineEvidence"]["workMinutes"], 15)
        changes.write_text('["A", 42]')
        self.assertIn("array", run("--stages", code=2))

    def test_duration_first_keeps_only_a_faster_timeline(self):
        claims = self.root / "claims.json"
        times = self.root / "durations.json"
        def compare(durations, dependencies=None):
            graph = dict.fromkeys(durations, [])
            graph.update(dependencies or {})
            claims.write_text(json.dumps(graph))
            times.write_text(json.dumps(durations))
            args = [sys.executable, self.script, claims, "--workers", "2", "--minutes", times, "--stages"]
            for key in durations:
                args.extend(["--changed", key])
            before = json.loads(subprocess.check_output(args))
            after = json.loads(subprocess.check_output([*args, "--duration-first"]))
            self.assertEqual(after["stages"], before["stages"])
            if not after["durationComparison"]["savedMinutes"]:
                self.assertEqual(after["timeline"], before["timeline"])
            return after

        faster = compare({"a": 1, "b": 1, "c": 10})
        self.assertEqual(faster["durationComparison"], {"originalMinutes": 11, "trialMinutes": 10,
                                                        "savedMinutes": 1})
        self.assertEqual([(c["claim"], c["start"], c["finish"]) for c in faster["timeline"]],
                         [("c", 0, 10), ("a", 0, 1), ("b", 1, 2)])
        serial = compare({"a": 1, "b": 1, "c": 10}, {"c": ["b"], "b": ["a"]})
        self.assertEqual(serial["durationComparison"]["trialMinutes"], 12)
        # Picking long checks first can make a balanced partition worse.
        slower = compare({"a": 3, "b": 2, "c": 2, "d": 3, "e": 2})
        self.assertEqual(slower["durationComparison"], {"originalMinutes": 6, "trialMinutes": 7,
                                                        "savedMinutes": 0})

    def test_duration_priority_counts_successors_and_skips_blocked_work(self):
        claims, times = self.root / "claims.json", self.root / "times.json"
        claims.write_text(json.dumps({"a": [], "b": [], "c": [], "end": ["c"], "loop": ["loop", "a"]}))
        times.write_text(json.dumps(dict(a=3, b=3, c=1, end=8, loop=100)))
        args = [sys.executable, self.script, claims, "--workers", "2", "--diagnose", "--duration-first",
                "--changed", "a", "--changed", "b", "--changed", "c"]
        self.assertEqual(subprocess.run(args, capture_output=True).returncode, 1)
        args += ["--minutes", times]
        result = subprocess.run(args, capture_output=True)
        self.assertEqual(result.returncode, 2)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["cycles"], [["loop"]])
        self.assertEqual(plan["durationComparison"]["savedMinutes"], 3)
        self.assertEqual([(x["claim"], x["start"]) for x in plan["timeline"]],
                         [("c", 0), ("a", 0), ("end", 1), ("b", 3)])
        focused = json.loads(subprocess.check_output([*args, "--target", "end"]))
        self.assertEqual([x["claim"] for x in focused["timeline"]], ["c", "end"])

    def test_timed_plan_releases_checks_without_waiting_for_unrelated_work(self):
        path = self.root / "map.json"
        path.write_text(json.dumps({"long": [], "short": [], "next": ["short"],
                                    "end": ["long", "next"], "loop": ["loop"]}))
        times = self.root / "times.json"
        durations = {"long": 10, "short": 1, "next": 4, "end": 2, "loop": 1}
        times.write_text(json.dumps(durations))
        args = [sys.executable, self.script, path, "--changed", "long", "--changed", "short",
                "--changed", "loop", "--diagnose", "--workers", "2", "--minutes", times]
        result = subprocess.run(args, capture_output=True)
        self.assertEqual(result.returncode, 2)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["cycles"], [["loop"]])
        self.assertEqual([(c["claim"], c["start"], c["finish"]) for c in plan["timeline"]],
                         [("long", 0, 10), ("short", 0, 1), ("next", 1, 5), ("end", 10, 12)])
        limited = json.loads(subprocess.check_output([*args, "--target", "next"]))
        self.assertEqual([c["claim"] for c in limited["timeline"]], ["short", "next"])
        for invalid in [{}, dict(durations, next=False), dict(durations, end=0)]:
            times.write_text(json.dumps(invalid))
            failed = subprocess.run(args, capture_output=True)
            self.assertEqual((failed.returncode, failed.stdout), (1, b""))

    def test_stages_wait_for_every_affected_input_even_for_another_changed_claim(self):
        claims = {"units": [], "price": [], "headline": ["units", "margin"],
                  "sales": ["units", "price"], "counts": ["units"], "margin": ["sales"],
                  "other": ["other"]}
        expected = [["units"], ["sales", "counts"], ["margin"], ["headline"]]
        self.assertEqual(self.run_plan(claims, "units", stages=True), expected)
        self.assertEqual(self.run_plan(claims, "headline", "units", stages=True), expected)
        claims["sales"].append("margin")
        error = self.run_plan(claims, "units", stages=True, code=1)
        self.assertIn("circular", error)
        self.assertIn("headline", error)
        self.assertNotIn("counts", error)

    def test_shared_conclusions_have_one_reason_and_unaffected_inputs_stay_out(self):
        claims = {"units": [], "price": [], "cost": [], "region": [], "revenue": ["units", "price"],
                  "margin": ["revenue", "cost"], "headline": ["margin", "revenue"],
                  "summary": ["headline"], "regionalNote": ["region"]}
        self.assertEqual(self.run_plan(claims, "units"), [
            {"claim": "units", "via": None}, {"claim": "revenue", "via": "units"},
            {"claim": "margin", "via": "revenue"}, {"claim": "headline", "via": "revenue"},
            {"claim": "summary", "via": "headline"}])
        rows = self.run_plan(claims, "cost", "units", "cost")
        self.assertEqual([r["claim"] for r in rows], ["cost", "units", "margin", "revenue", "headline", "summary"])
        self.assertEqual(rows[2]["via"], "cost")

    def test_limit_parallel_work_without_losing_ready_claims_or_unlocking_too_early(self):
        path = self.root / "claims.json"
        claims = {"a": [], "b": [], "c": [], "sum": ["a", "b"], "total": ["sum", "c"],
                  "loop": ["a", "loop"], "wait": ["loop"]}
        path.write_text(json.dumps(claims))
        args = [sys.executable, self.script, path, "--changed", "a", "--changed", "b", "--changed", "c"]
        focus = [*args, "--target", "total", "--stages"]
        two = [["a", "b"], ["c", "sum"], ["total"]]
        report = json.loads(subprocess.check_output([*focus, "--workers", "2"]))
        self.assertEqual(report["stages"], two)
        self.assertEqual(report["deferred"], ["loop", "wait"])
        one = json.loads(subprocess.check_output([*focus, "--workers", "1"]))
        self.assertEqual(one["stages"], [[key] for key in ("a", "b", "c", "sum", "total")])
        self.assertEqual(subprocess.check_output([*focus, "--workers", "10"]), subprocess.check_output(focus))
        blocked = subprocess.run([*args, "--diagnose", "--workers", "2"], capture_output=True)
        self.assertEqual(blocked.returncode, 2)
        self.assertEqual(json.loads(blocked.stdout), {"runnableStages": two, "cycles": [["loop"]], "waiting": ["wait"]})
        for invalid in ([], ["--stages", "--workers", "1"], ["--stages", "--workers", "0"]):
            result = subprocess.run([*args, "--workers", "2", *invalid], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")
        for limit in ("-1", "0"):
            result = subprocess.run([*focus, "--workers", limit], capture_output=True)
            self.assertEqual((result.returncode, result.stdout), (1, b""))

    def test_critical_first_saves_a_stage_only_when_the_long_chain_can_start_sooner(self):
        path = self.root / "claims.json"
        claims = {"caption": [], "date": [], "credit": [], "input": [], "summary": ["input"],
                  "headline": ["summary"], "loop": ["input", "loop"], "waiting": ["loop"]}
        path.write_text(json.dumps(claims))
        args = [sys.executable, self.script, path, "--changed", "caption", "--changed", "date",
                "--changed", "credit", "--changed", "input"]
        targets = [arg for key in ("caption", "date", "credit", "headline") for arg in ("--target", key)]
        focus = [*args, *targets, "--stages"]
        two = [*focus, "--workers", "2"]
        self.assertEqual(len(json.loads(subprocess.check_output(two))["stages"]), 4)
        report = json.loads(subprocess.check_output([*two, "--critical-first"]))
        self.assertEqual(report["stages"], [["input", "caption"], ["summary", "date"], ["credit", "headline"]])
        self.assertEqual(report["deferred"], ["loop", "waiting"])
        blocked = subprocess.run([*args, "--diagnose", "--workers", "2", "--critical-first"], capture_output=True)
        self.assertEqual(blocked.returncode, 2)
        self.assertEqual(json.loads(blocked.stdout), {"runnableStages": report["stages"],
                                                     "cycles": [["loop"]], "waiting": ["waiting"]})
        for size in ("1", "4"):
            baseline = [*focus, "--workers", size]
            self.assertEqual(subprocess.check_output([*baseline, "--critical-first"]), subprocess.check_output(baseline))
        for invalid in (focus, [*args, "--stages", "--workers", "2"]):
            refused = subprocess.run([*invalid, "--critical-first"], capture_output=True)
            self.assertEqual((refused.returncode, refused.stdout), (1, b""))

    def test_cycles_and_long_chains_do_not_repeat_or_drop_claims(self):
        chain = {str(n): [str(n - 1)] for n in range(1, 1501)}
        chain["0"] = ["1500"]
        rows = self.run_plan(chain, "0")
        self.assertEqual([r["claim"] for r in rows], [str(n) for n in range(1501)])

    def test_diagnose_separates_circular_groups_from_their_dependents(self):
        path = self.root / "map.json"
        old = self.root / "old.json"
        old.write_text('{"retired": [], "unused": ["unused"]}')
        claims = {"input": [], "independent": ["input"], "unused": ["unused"],
                  "a": ["input", "b"], "b": ["a"], "c": ["c", "a"],
                  "tail": ["b", "independent"], "end": ["tail", "c"]}
        path.write_text(json.dumps(claims))
        args = [sys.executable, self.script, path, "--previous", old, "--diagnose"]
        result = subprocess.run(args, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout), {
            "removed": ["retired"], "runnableStages": [["input"], ["independent"]],
            "cycles": [["a", "b"], ["c"]], "waiting": ["end", "tail"]})
        claims["a"] = ["input"]
        claims["c"] = ["a"]
        path.write_text(json.dumps(claims))
        report = json.loads(subprocess.check_output(args))
        self.assertEqual(report["cycles"], [])
        self.assertEqual(report["waiting"], [])
        self.assertEqual(report["runnableStages"], self.run_plan(claims, "input", stages=True))

    def test_targets_keep_all_affected_inputs_and_expose_deferred_work(self):
        path = self.root / "claims.json"
        old = self.root / "old.json"
        claims = {"units": [], "cost": [], "price": [], "sales": ["units", "price"],
                  "margin": ["sales", "cost"], "headline": ["sales", "margin"],
                  "note": ["units", "tail"], "tail": ["note"]}
        path.write_text(json.dumps(claims))
        old.write_text(json.dumps({**claims, "retired": [], "margin": ["sales"]}))
        args = [sys.executable, self.script, path, "--previous", old, "--changed", "units"]
        focus = [*args, "--target", "headline", "--target", "headline"]
        result = json.loads(subprocess.check_output([*focus, "--stages"]))
        self.assertEqual(result, {"targets": ["headline"], "removed": ["retired"],
                                  "stages": [["units"], ["sales"], ["margin"], ["headline"]],
                                  "deferred": ["note", "tail"]})
        rows = json.loads(subprocess.check_output(focus))["recheck"]
        self.assertEqual({row["claim"] for row in rows}, {"units", "sales", "margin", "headline"})
        extra = [*focus, "--target", "note"]
        run = subprocess.run([*extra, "--diagnose"], capture_output=True)
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout)["cycles"], [["note", "tail"]])
        self.assertEqual(json.loads(run.stdout)["deferred"], [])
        for invalid in ([*extra, "--stages"], [*args, "--target", "retired"]):
            run = subprocess.run(invalid, capture_output=True)
            self.assertEqual(run.returncode, 1)
            self.assertEqual(run.stdout, b"")
        result = json.loads(subprocess.check_output([*args, "--target", "price"]))
        self.assertEqual(result["recheck"], [])
        self.assertEqual(len(result["deferred"]), 6)

    def test_explain_keeps_parallel_changes_and_stops_at_the_shortest_path_per_input(self):
        path = self.root / "claims.json"
        old = self.root / "old.json"
        claims = {"units": [], "cost": [], "price": [], "region": [], "sales": ["units", "price"],
                  "margin": ["sales", "cost"], "headline": ["sales", "margin"], "appendix": ["region"]}
        path.write_text(json.dumps(claims))
        old.write_text(json.dumps({**claims, "margin": ["sales"]}))
        args = [sys.executable, self.script, path, "--changed", "units", "--changed", "cost",
                "--changed", "region", "--explain"]
        missing = subprocess.run(args, capture_output=True)
        self.assertEqual((missing.returncode, missing.stdout), (1, b""))
        focus = [*args, "--target", "headline", "--target", "price", "--target", "sales"]
        report = json.loads(subprocess.check_output([*focus, "--stages", "--workers", "2"]))
        self.assertEqual(report["paths"], {"headline": [["units", "sales", "headline"],
                                                        ["cost", "margin", "headline"]],
                                           "sales": [["units", "sales"]], "price": []})
        self.assertEqual(report["deferred"], ["region", "appendix"])
        claims["margin"].append("headline")
        path.write_text(json.dumps(claims))
        run = subprocess.run([*focus, "--previous", old, "--diagnose", "--changed", "headline"],
                             capture_output=True)
        self.assertEqual(run.returncode, 2)
        diagnostic = json.loads(run.stdout)
        self.assertEqual(diagnostic["cycles"], [["headline", "margin"]])
        self.assertEqual(diagnostic["paths"]["headline"],
                         [["headline"], ["margin", "headline"], *report["paths"]["headline"]])

    def test_trace_each_blocking_cycle_even_when_a_shorter_change_path_bypasses_it(self):
        path = self.root / "claims.json"
        claims = {"raw": [], "a": ["raw", "b"], "b": ["a"], "x": ["raw", "x"],
                  "left": ["raw", "b"], "right": ["raw", "x"], "both": ["left", "right"],
                  "free": ["raw"], "idle": []}
        path.write_text(json.dumps(claims))
        targets = ["left", "right", "both", "x", "free", "idle"]
        args = [sys.executable, self.script, path, "--changed", "raw", "--explain",
                *[arg for key in targets for arg in ("--target", key)]]
        baseline = json.loads(subprocess.check_output(args))
        self.assertNotIn("blockedBy", baseline)
        result = subprocess.run([*args, "--diagnose"], capture_output=True)
        self.assertEqual(result.returncode, 2)
        report = json.loads(result.stdout)
        self.assertEqual(report["paths"], baseline["paths"])
        self.assertEqual(report["blockedBy"], {
            "left": [["b", "left"]], "right": [["x", "right"]],
            "both": [["b", "left", "both"], ["x", "right", "both"]],
            "x": [["x"]], "free": [], "idle": []})
        claims["a"] = ["raw"]
        claims["x"] = ["raw"]
        path.write_text(json.dumps(claims))
        repaired = json.loads(subprocess.check_output([*args, "--diagnose"]))
        self.assertEqual(repaired["blockedBy"], {name: [] for name in targets})

    def test_diagnose_handles_a_deep_cycle(self):
        path = self.root / "loop.json"
        claims = {str(n): [str((n + 1) % 1500)] for n in range(1500)}
        path.write_text(json.dumps(claims))
        result = subprocess.run([sys.executable, self.script, path, "--changed", "0", "--diagnose"],
                                capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout), {
            "runnableStages": [], "cycles": [sorted(claims)], "waiting": []})

    def test_incomplete_maps_do_not_print_partial_results(self):
        for data in ({"a": [], "other": ["gone"]}, {"a": "other"}, {"a": [None]},
                     '{"a": [], "a": ["b"]}', {"": [], "a": []}, []):
            self.run_plan(data, "a", code=1)
        self.assertIn("unknown changed claim", self.run_plan({"a": []}, "a", "missing", code=1))
        self.assertIn("claims.json: Expecting", self.run_plan("{", "a", code=1))

    def test_compare_dependencies_without_counting_reordering_as_an_edit(self):
        old = self.root / "old.json"
        new = self.root / "new.json"
        args = [sys.executable, self.script, new, "--previous", old]
        prior = {"a": [], "b": [], "total": ["a"], "chart": ["total"], "note": ["b", "a"], "retired": []}
        revised = {**prior, "total": ["a", "b"], "note": ["a", "b"], "extra": []}
        del revised["retired"]
        old.write_text(json.dumps(prior))
        new.write_text(json.dumps(revised))
        self.assertEqual(json.loads(subprocess.check_output(args)), {
            "removed": ["retired"], "recheck": [{"claim": "total", "via": None},
            {"claim": "extra", "via": None}, {"claim": "chart", "via": "total"}]})
        staged = json.loads(subprocess.check_output([*args, "--changed", "a", "--stages"]))
        self.assertEqual(staged["stages"], [["a", "extra"], ["total", "note"], ["chart"]])
        old.write_bytes(new.read_bytes())
        self.assertEqual(json.loads(subprocess.check_output(args)), {"removed": [], "recheck": []})
        old.write_text('{"total":["missing"]}')
        failed = subprocess.run(args, capture_output=True)
        self.assertEqual((failed.returncode, failed.stdout), (1, b""))

class SnapshotTextTest(unittest.TestCase):
    def test_same_ids_updated_fact_and_stale_snapshot(self):
        script = Path(__file__).resolve().parents[1] / ".claude/skills/gauntlet-verify/recheck_claims.py"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copy(script, root)
            dependencies = {"revenue":["units"], "headline":["revenue"], "units":[], "other":[]}
            facts = {"units":"12 units", "revenue":"Sales", "headline":"Total", "other":"No change"}
            for path, obj in {"graph":dependencies,"old":facts,"new":{**facts, "units":"13 units"},
                              "bad":{"units":"12 units"}}.items():
                (root/path).write_text(json.dumps(obj), encoding="utf-8")
            def run(*args):
                return subprocess.run([sys.executable,script.name,"graph","--previous","graph",
                                       "--target","headline","--explain",*args], cwd=root, capture_output=True,text=True)
            self.assertEqual(json.loads(run().stdout)["recheck"], [])
            changed = run("--compare-text","old","new")
            self.assertEqual(changed.returncode,0,changed.stderr)
            result = json.loads(changed.stdout)
            self.assertEqual(result["textChanged"],["units"])
            self.assertEqual(result["paths"]["headline"],[["units","revenue","headline"]])
            self.assertEqual(set(entry["claim"] for entry in result["recheck"]),{"units","revenue","headline"})
            bad = run("--compare-text","bad","new")
            self.assertEqual((bad.returncode,bad.stdout),(1,""))
            self.assertIn("exactly",bad.stderr)
