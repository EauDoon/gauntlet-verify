"""Exercise the text comparison helper from an installed skill directory."""

import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SKILL = Path(__file__).resolve().parents[1] / ".claude/skills/gauntlet-verify"


class JudgePacketTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.installed = shutil.copytree(SKILL, self.work / "installed")
        self.reference = self.work / "PRIVATE-original.md"
        self.attempt = self.work / "PRIVATE-revision.md"
        self.reference.write_bytes("Éntry\r\nRead the green line.\r\n".encode())
        self.attempt.write_bytes(b"Read the blue line.\n")
        self.output = self.work / "runs"
        self.output.mkdir()

    def run_helper(self, prop="Clarity of the instruction", *extra):
        return subprocess.run(
            [sys.executable, self.installed / "judge_packets.py", "--reference", self.reference,
             "--attempt", self.attempt, "--property", prop, "--out-parent", self.output, *extra],
            capture_output=True, text=True, cwd=self.work,
        )

    def test_two_contexts_receive_the_same_texts_in_opposite_orders(self):
        first = self.run_helper()
        self.assertEqual(first.returncode, 0, first.stderr)
        folder = Path(first.stdout.strip())
        key = json.loads((folder / "operator-key.json").read_text())
        sources = {"reference": self.reference.read_bytes(), "attempt": self.attempt.read_bytes()}
        self.assertEqual(key["sha256"], {role: hashlib.sha256(data).hexdigest() for role, data in sources.items()})
        packets = []
        for filename in ("reader-1.json", "reader-2.json"):
            packet = json.loads((folder / filename).read_text())
            self.assertEqual(set(packet), {"property", "instructions", "A", "B"})
            self.assertEqual(packet["property"], "Clarity of the instruction")
            self.assertNotIn("PRIVATE-", json.dumps(packet))
            attempt = key["attemptPosition"][filename]
            self.assertEqual(packet[attempt].encode(), sources["attempt"])
            self.assertEqual(packet["B" if attempt == "A" else "A"].encode(), sources["reference"])
            packets.append(packet)
        self.assertEqual(packets[0]["A"], packets[1]["B"])
        self.assertEqual(packets[0]["B"], packets[1]["A"])
        second = self.run_helper()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertNotEqual(first.stdout, second.stdout)
        self.assertEqual(json.loads((folder / "operator-key.json").read_text()), key)

    def test_panel_setup_keeps_reader_folders_separate_and_works_after_a_move(self):
        old_ids = set()
        originals = {self.reference.read_bytes(), self.attempt.read_bytes()}
        for count in (2, 3):
            result = self.run_helper("Clarity", "--judges", str(count))
            self.assertEqual(result.returncode, 0, result.stderr)
            panel = Path(result.stdout.strip()).rename(self.work / f"saved panel {count}")
            operator = panel / "operator"
            readers = panel / "readers"
            ids = json.loads((operator / "sessions.json").read_bytes())
            names = [f"judge-{n}" for n in range(1, count + 1)]
            self.assertEqual(list(ids), names)
            self.assertEqual(len(set(ids.values())), count)
            self.assertTrue(old_ids.isdisjoint(ids.values()))
            old_ids.update(ids.values())
            self.assertEqual(sorted(p.name for p in readers.iterdir()), names)
            sessions, replies, expected = [], [], []
            for name in names:
                folder = operator / name / "returns"
                sessions.extend(["--judge", folder, "--expect-session", ids[name]])
                self.assertEqual(sorted(p.name for p in (readers / name).iterdir()), ["reader-1", "reader-2"])
                orders = []
                for i in (1, 2):
                    reader = readers / name / f"reader-{i}"
                    packet = reader / f"reader-{i}.json"
                    form = reader / f"reply-{i}.json"
                    self.assertEqual(set(reader.iterdir()), {packet, form})
                    data = json.loads(packet.read_bytes())
                    self.assertEqual(set(data), {"A", "B", "property", "instructions"})
                    self.assertEqual(data["property"], "Clarity")
                    orders.append((data["A"].encode(), data["B"].encode()))
                    self.assertEqual(set(orders[-1]), originals)
                    reply = json.loads(form.read_bytes())
                    self.assertEqual(reply, {"session": ids[name], "pick": None, "observations": "",
                        "packetSha256": hashlib.sha256(packet.read_bytes()).hexdigest()})
                    # Identify the blue text from the blind packet alone.
                    pick = "A" if "blue" in data["A"] else "B"
                    note = f"{name}, reading {i} mentions blue."
                    path = panel / f"{name}-{i}.json"
                    path.write_text(json.dumps(dict(reply, pick=pick, observations=note)), encoding="utf-8")
                    replies[:0] = ["--reply", path]
                    expected.append(("attempt", note))
                self.assertEqual(orders[0], orders[1][::-1])
            check = json.loads(self.returns("panel-check", *sessions, *replies, "--pin-inbox"))
            self.assertTrue(check["complete"])
            args = [*sessions, *replies, "--compact", "--expect-inbox", check["inboxId"]]
            report = json.loads(self.returns("panel", *args))
            self.assertEqual([(r["source"], r["observations"]) for j in report["judges"] for r in j["reads"]],
                             expected)
            self.returns("panel", *args[:3], ids["judge-2"], *args[4:], code=1)

            retained = self.work / "saved roster.json"
            retained.write_text(json.dumps(dict(reversed(list(ids.items())))))
            prepared = ["--panel-dir", panel, "--expect-roster", retained]
            self.assertEqual(json.loads(self.returns("panel", *prepared, *replies, "--compact",
                                                      "--expect-inbox", check["inboxId"])), report)
            partial = replies[4:]
            status = json.loads(self.returns("panel-check", *prepared, *partial))
            self.assertFalse(status["complete"])
            self.assertEqual(status["judges"][-1]["missing"], ["reader-1.json", "reader-2.json"])
            self.returns("panel", *prepared, *partial, code=1)
            resend = Path(self.returns("panel-handoff", *prepared, *partial, "--out-parent", self.work).strip())
            self.assertEqual(list(resend.iterdir()), [resend / names[-1]])

    def test_panel_recovery_checks_every_judge_before_restoring_original_bytes(self):
        self.attempt.write_bytes(b"\xef\xbb\xbfFollow the blue line.\r\n")
        originals = {"reference.txt": self.reference.read_bytes(), "attempt.txt": self.attempt.read_bytes()}
        panel = Path(self.run_helper("Clarity", "--judges", "3").stdout.strip()).rename(self.work / "moved")
        self.reference.unlink()
        self.attempt.unlink()
        roster = self.work / "saved.json"
        args = ["panel-recover", "--panel-dir", panel, "--expect-roster", roster, "--out-parent", self.output]
        roster.write_text("{}")
        self.assertIn("retained roster", self.returns(*args, code=1))
        shutil.copy(panel / "operator/sessions.json", roster)
        self.returns(*args, "--property", "Tone", code=1)
        self.returns(*args, "--expect-roster", roster, code=1)
        self.assertEqual(list(self.output.iterdir()), [])
        out = Path(self.returns(*args, "--property", "Clarity").strip())
        self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, originals)
        (panel / "operator/judge-3/reader-2.json").write_text("{}")
        self.assertIn("--judge 3", self.returns(*args, code=1))
        self.assertEqual(list(self.output.iterdir()), [out])

    def test_panel_revision_keeps_the_bar_and_size_with_fresh_readings(self):
        reference = self.reference.read_bytes()
        panels = [Path(self.run_helper("Clarity", "--judges", str(n)).stdout.strip()) for n in (2, 3)]
        self.reference.unlink()
        self.attempt.write_bytes(b"Follow the orange arrow.\r\n")
        for panel in panels:
            roster = self.work / "saved.json"
            shutil.copy(panel / "operator/sessions.json", roster)
            original = json.loads(roster.read_bytes())
            new = Path(self.returns("panel-revise", "--panel-dir", panel, "--expect-roster", roster,
                                    "--attempt", self.attempt, "--out-parent", self.output).strip())
            ids = json.loads((new / "operator/sessions.json").read_bytes())
            self.assertEqual(ids.keys(), original.keys())
            self.assertTrue(set(ids.values()).isdisjoint(original.values()))
            self.returns("panel-check", "--panel-dir", new, "--expect-roster", roster, code=1)
            self.returns("panel-check", "--panel-dir", panel, "--expect-roster", roster)
            for name, session in ids.items():
                for i in (1, 2):
                    folder = new / "readers" / name / f"reader-{i}"
                    packet = json.loads((folder / f"reader-{i}.json").read_bytes())
                    self.assertEqual(packet["property"], "Clarity")
                    self.assertEqual({packet["A"].encode(), packet["B"].encode()},
                                     {reference, self.attempt.read_bytes()})
                    reply = json.loads((folder / f"reply-{i}.json").read_bytes())
                    self.assertEqual((reply["session"], reply["pick"], reply["observations"]), (session, None, ""))

    def test_panel_revision_checks_every_judge_before_creating_new_folders(self):
        panel = Path(self.run_helper("Clarity", "--judges", "2").stdout.strip())
        roster = self.work / "saved.json"
        shutil.copy(panel / "operator/sessions.json", roster)
        args = ["panel-revise", "--panel-dir", panel, "--expect-roster", roster,
                "--out-parent", self.output, "--attempt", self.attempt]
        self.attempt.write_bytes(b"\xef\xbb\xbfRead the blue line.\r\n")
        self.returns(*args, code=1)
        self.attempt.write_bytes(self.reference.read_bytes())
        self.returns(*args, code=1)
        self.attempt.write_bytes(b"Follow the orange arrow.")
        self.returns(*args, "--property", "Tone", code=1)
        self.returns(*args, "--attempt", self.attempt, code=1)
        self.returns(*args, "--expect-roster", roster, code=1)
        roster.write_text("{}")
        self.assertIn("retained roster", self.returns(*args, code=1))
        shutil.copy(panel / "operator/sessions.json", roster)
        (panel / "operator/judge-2/reader-2.json").write_text("{}")
        self.assertIn("--judge 2", self.returns(*args, code=1))
        self.assertEqual(list(self.output.iterdir()), [panel])

    def test_prepared_panel_refuses_stale_or_incomplete_rosters_before_resend(self):
        panel = Path(self.run_helper("Clarity", "--judges", "3").stdout.strip())
        roster = panel / "operator/sessions.json"
        ids = json.loads(roster.read_bytes())
        retained = self.work / "other.json"
        retained.write_text(json.dumps(dict(ids, **{"judge-2": "earlier"})))
        args = ["panel-handoff", "--out-parent", self.output, "--panel-dir", panel]
        for extra in (["--expect-roster", retained], ["--expect-session", ids["judge-1"]],
                      ["--judge", panel], ["--panel-dir", panel], ["--expect-roster", roster] * 2):
            self.returns(*args, *extra, code=1)
        roster.write_text(retained.read_text())
        self.assertIn("expected session", self.returns(*args, code=1))
        del ids["judge-3"]
        roster.write_text(json.dumps(ids))
        self.assertIn("folders", self.returns(*args, code=1))
        self.assertEqual(list(self.output.iterdir()), [panel])

    def test_panel_setup_discards_partial_work_when_the_draft_changes(self):
        # Simulate an edit after the first session, before the other judges are ready.
        with patch.object(sys, "path", [str(self.installed), *sys.path]), patch.dict(sys.modules):
            import judge_returns
            prepare = runpy.run_path(str(self.installed / "judge_packets.py"))["prepare_panel"]
            start = judge_returns.start

            def edit_after_start(pair, **checks):
                folder = start(pair, **checks)
                self.attempt.write_bytes(b"Revised instruction.")
                return folder

            with patch.object(judge_returns, "start", edit_after_start), self.assertRaisesRegex(ValueError, "attempt"):
                prepare(self.reference, self.attempt, "Clarity", self.output, 3)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_invalid_panel_setup_preserves_prior_runs_and_single_pair_stays_standalone(self):
        saved = Path(self.run_helper("Clarity", "--judges", "2").stdout.strip())
        original = (saved / "operator/sessions.json").read_bytes()
        for args in (("--judges", "2", "--judges=3"), ("--judges", "1"), ("--judges", "4")):
            result = self.run_helper("Clarity", *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
        (self.installed / "judge_returns.py").rename(self.work / "away.py")
        result = self.run_helper("Clarity", "--judges", "2")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(list(self.output.iterdir()), [saved])
        self.assertEqual((saved / "operator/sessions.json").read_bytes(), original)
        self.assertEqual(self.run_helper().returncode, 0)

    def test_repeated_packet_options_leave_both_destinations_empty(self):
        other = self.work / "other.md"
        other.write_text("A third draft.", encoding="utf-8")
        alternate = self.work / "alternate"
        alternate.mkdir()
        for option, value in (("reference", other), ("attempt", other), ("property", "Tone"),
                              ("property", "Clarity"), ("out-parent", alternate)):
            for args in ((f"--{option}", value), (f"--{option}={value}",)):
                with self.subTest(args=args):
                    result = self.run_helper("Clarity", *args)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, "")
                    self.assertIn(f"--{option} only once", result.stderr)
                    self.assertEqual(list(self.output.iterdir()), [])
                    self.assertEqual(list(alternate.iterdir()), [])
        self.assertEqual(self.run_helper("Clarity").returncode, 0)

    def test_editor_format_alone_does_not_create_a_blind_pair(self):
        original = self.reference.read_bytes()
        lf = original.replace(b"\r\n", b"\n")
        bom = b"\xef\xbb\xbf"
        for data in (lf, bom + original, bom + lf, lf.replace(b"\n", b"\r")):
            with self.subTest(data=data):
                self.attempt.write_bytes(data)
                result = self.run_helper()
                self.assertEqual(result.returncode, 1)
                self.assertIn("identical", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(list(self.output.iterdir()), [])

        self.reference.write_bytes(bom + lf)
        self.attempt.write_bytes(original)
        self.assertEqual(self.run_helper().returncode, 1)
        for changed in (lf.replace(b"Read", b"  Read"), lf.replace(b"Read", b"\nRead"), lf + b"\n"):
            with self.subTest(changed=changed):
                self.attempt.write_bytes(changed)
                result = self.run_helper()
                self.assertEqual(result.returncode, 0, result.stderr)
                pair = Path(result.stdout.strip())
                key = json.loads((pair / "operator-key.json").read_bytes())
                self.assertEqual(key["sha256"]["reference"], hashlib.sha256(bom + lf).hexdigest())
                self.assertEqual(key["sha256"]["attempt"], hashlib.sha256(changed).hexdigest())

    def test_unusable_inputs_leave_no_packet_set(self):
        for data in (self.reference.read_bytes(), b" ", b"\xff"):
            with self.subTest(data=data):
                self.attempt.write_bytes(data)
                result = self.run_helper()
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertEqual(list(self.output.iterdir()), [])
        self.assertIn("the attempt is not UTF-8 text", result.stderr)

    def returns(self, *args, code=0):
        result = subprocess.run([sys.executable, self.installed / "judge_returns.py", *args],
                                capture_output=True, text=True, cwd=self.work)
        self.assertEqual(result.returncode, code, result.stderr)
        if code:
            self.assertEqual(result.stdout, "")
            return result.stderr
        return result.stdout

    def test_repeated_json_fields_are_not_silently_overwritten(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        reply = session / "reply-1.json"
        answer = dict(json.loads(reply.read_bytes()), pick="A", observations="Read one")
        args = ["check", session, reply, "--pin-inbox"]
        for extra in ('"pick":"B"', '"observations":"Different"', '"p\\u0069ck":"A"'):
            with self.subTest(extra=extra):
                raw = "{" + extra + "," + json.dumps(answer)[1:]
                reply.write_text(raw, encoding="utf-8")
                message = self.returns(*args, code=1)
                self.assertIn("reply 1: repeated JSON field", message)
                self.assertNotIn("Different", message)
                self.assertEqual(reply.read_text(encoding="utf-8"), raw)
        reply.write_text(json.dumps(answer), encoding="utf-8-sig")
        self.assertEqual(json.loads(self.returns(*args))["received"], ["reader-1.json"])

    def test_repeated_round_fields_cannot_change_the_budget_or_best_snapshot(self):
        history = self.work / "rounds.json"
        args = ["trajectory", history, "--max-tokens", "10", "--first-cost", "4"]
        row = '{"snapshot":"one","critic":3,"craft":0,"tokens":9}'
        for extra in ('"tokens":1', '"critic":0'):
            history.write_text("[" + row[:-1] + "," + extra + "}]", encoding="utf-8")
            self.assertIn("repeated JSON field", self.returns(*args, code=1))
        history.write_text("[" + row + "]", encoding="utf-8")
        self.assertEqual(json.loads(self.returns(*args))["ceiling"]["spent"], 9)

    def test_retained_roster_with_two_entries_for_one_judge_stops_recovery(self):
        panel = Path(self.run_helper("Clarity", "--judges", "2").stdout.strip())
        roster = panel / "operator" / "sessions.json"
        saved = self.work / "retained.json"
        saved.write_text('{"judge-1":"prior",' + roster.read_text(encoding="utf-8")[1:], encoding="utf-8")
        args = ["panel-recover", "--panel-dir", panel, "--expect-roster", saved, "--out-parent", self.output]
        self.assertIn("repeated JSON field", self.returns(*args, code=1))
        self.assertEqual(list(self.output.iterdir()), [panel])

    def test_unblind_two_returned_picks_using_their_original_order(self):
        pair = Path(self.run_helper().stdout.strip())
        key = json.loads((pair / "operator-key.json").read_text())
        session = Path(self.returns("start", pair).strip())
        replies = [session / f"reply-{i}.json" for i in (1, 2)]
        self.returns("collect", session, *replies, code=1)
        for i, file in enumerate(replies, 1):
            form = json.loads(file.read_text())
            self.assertEqual(set(form), {"session", "packetSha256", "pick", "observations"})
            self.assertEqual(form["packetSha256"], hashlib.sha256((pair / f"reader-{i}.json").read_bytes()).hexdigest())
            form.update(pick="A", observations=f"Read {i} noted the first line.")
            file.write_text(json.dumps(form))
        result = json.loads(self.returns("collect", session, *reversed(replies)))
        rows = result["reads"]
        self.assertEqual([r["source"] for r in rows], [
            "attempt" if key["attemptPosition"][f"reader-{i}.json"] == "A" else "reference" for i in (1, 2)])
        self.assertEqual([r["observations"] for r in rows], [f"Read {i} noted the first line." for i in (1, 2)])
        self.assertNotIn("verdict", result)
        self.returns("collect", session, replies[0], replies[0], code=1)
        next_session = Path(self.returns("start", pair).strip())
        self.returns("collect", next_session, *replies, code=1)
        second = json.loads(replies[1].read_text())
        second["pick"] = "unsure"
        replies[1].write_text(json.dumps(second))
        self.assertEqual(json.loads(self.returns("collect", session, *replies))["reads"][1]["source"], "undetermined")
        (pair / "reader-1.json").write_text((pair / "reader-2.json").read_text())
        self.returns("collect", session, *replies, code=1)

    def test_order_check_compares_texts_without_issuing_a_verdict(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        replies = [session / f"reply-{i}.json" for i in (1, 2)]
        packets = [json.loads((pair / f"reader-{i}.json").read_bytes()) for i in (1, 2)]
        for first in ("A", "B", "unsure"):
            for second in ("A", "B", "unsure"):
                with self.subTest(first=first, second=second):
                    for i, (path, pick) in enumerate(zip(replies, (first, second)), 1):
                        reply = dict(json.loads(path.read_bytes()), pick=pick, observations=f"Read {i}")
                        path.write_text(json.dumps(reply), encoding="utf-8")
                    report = json.loads(self.returns("collect", session, *reversed(replies)))
                    self.assertNotIn("verdict", report)
                    self.assertEqual([r["observations"] for r in report["reads"]], ["Read 1", "Read 2"])
                    texts = [packets[0].get(first), packets[1].get(second)]
                    if None in texts:
                        expected = {"pattern": "inconclusive"}
                    elif texts[0] == texts[1]:
                        source = "attempt" if texts[0].encode() == self.attempt.read_bytes() else "reference"
                        expected = {"pattern": "same-source", "source": source}
                    else:
                        expected = {"pattern": "same-position", "position": first}
                    self.assertEqual(report["orderCheck"], expected)

    def test_panel_collects_only_distinct_judges_reading_the_same_pair_and_brief(self):
        def judge(name, prop="Clarity", pair=None):
            if not pair:
                pair = Path(self.run_helper(prop).stdout.strip())
            session = Path(self.returns("start", pair).strip())
            replies = []
            for i in (1, 2):
                form = session / f"reply-{i}.json"
                reply = dict(json.loads(form.read_bytes()), pick="unsure" if i == 2 else "B", observations=name)
                form.write_text(json.dumps(reply), encoding="utf-8")
                replies.append(form)
            return [session, *reversed(replies)]

        def panel(*groups, code=0, checks=()):
            args = [arg for group in groups for arg in ("--judge", *group)]
            return self.returns("panel", *args, *checks, code=code)

        a, b, c = [judge(name) for name in ("first", "second", "third")]
        checks = ("--reference", self.reference, "--attempt", self.attempt, "--property", "Clarity")
        for groups in ((b, a), (a, b, c)):
            individual = [json.loads(self.returns("collect", *group)) for group in groups]
            self.assertEqual(json.loads(panel(*groups, checks=checks)), {"judges": individual})
        panel(a, code=1)
        panel(a, b, c, a, code=1)
        panel(a, a, code=1)
        panel(a, judge("repeat", pair=a[0].parent), code=1)
        panel(a, [b[0], b[1], c[2]], code=1)
        panel(a, judge("other", "Tone"), code=1)
        alternate = Path(self.run_helper("Clarity").stdout.strip())
        for path in alternate.glob("reader-*.json"):
            packet = json.loads(path.read_bytes())
            packet["instructions"] = "Compare the first sentence only."
            path.write_text(json.dumps(packet), encoding="utf-8")
        panel(a, judge("different instructions", pair=alternate), code=1)
        panel(a, b, checks=("--property", "Tone"), code=1)
        copy = shutil.copytree(b[0].parent, self.work / "restored")
        panel(b, [copy / path.relative_to(b[0].parent) for path in b], code=1)
        self.attempt.write_text("Updated revision.", encoding="utf-8")
        panel(a, b, checks=checks, code=1)
        panel(a, judge("later"), code=1)

    def test_panel_session_errors_identify_judges_in_command_order(self):
        def session(prop):
            pair = Path(self.run_helper(prop).stdout.strip())
            return Path(self.returns("start", pair).strip())

        a, b, earlier = session("Clarity"), session("Clarity"), session("Tone")
        for flags in (["--attempt", self.attempt], ["--property", " "],
                      ["--reference", self.work / "missing", "--attempt", self.attempt]):
            message = self.returns("panel-check", "--judge", a, "--judge", b, *flags, code=1)
            self.assertNotIn("--judge", message)

        for command in ("panel-check", "panel"):
            def error(*folders, pinned=False):
                args = [v for folder in folders for v in ("--judge", folder)]
                if command == "panel":
                    args.extend(["--reply", a / "reply-1.json"])
                if pinned:
                    args.extend(["--property", "Clarity"])
                return self.returns(command, *args, code=1)

            for number, group in enumerate(((earlier, a, b), (b, earlier, a), (a, b, earlier)), 1):
                message = error(*group, pinned=True)
                self.assertIn(f"--judge {number}: ", message)
                self.assertIn("property", message)
                self.assertNotIn(str(earlier), message)
            for other in (a, earlier):
                message = error(a, b, other)
                self.assertIn("--judge 1", message)
                self.assertIn("--judge 3", message)

    def test_panel_check_routes_partial_returns_without_showing_picks(self):
        def prepare(prop="Clarity"):
            pair = Path(self.run_helper(prop).stdout.strip())
            session = Path(self.returns("start", pair).strip())
            for i in (1, 2):
                form = session / f"reply-{i}.json"
                reply = dict(json.loads(form.read_bytes()), pick="A", observations="Private observation")
                form.write_text(json.dumps(reply), encoding="utf-8")
            return session

        def check(judges, replies=(), *extra, code=0):
            args = [arg for folder in judges for arg in ("--judge", folder)]
            args.extend(arg for path in replies for arg in ("--reply", path))
            result = self.returns("panel-check", *args, *extra, code=code)
            return json.loads(result) if not code else None

        a, b, c = prepare(), prepare(), prepare()
        names = ["reader-1.json", "reader-2.json"]
        empty = {"received": [], "missing": names, "replyNumbers": []}
        self.assertEqual(check([a, b]), {"complete": False, "judges": [empty, empty]})
        mixed = [b / "reply-2.json", a / "reply-1.json", b / "reply-1.json"]
        self.assertEqual(check([a, b, c], mixed), {"complete": False, "judges": [
            {"received": names[:1], "missing": names[1:], "replyNumbers": [2]},
            {"received": names, "missing": [], "replyNumbers": [1, 3]}, empty]})
        complete = mixed + [a / "reply-2.json"]
        result = check([a, b], complete)
        self.assertEqual(result, {"complete": True, "judges": [
            {"received": names, "missing": [], "replyNumbers": [2, 4]},
            {"received": names, "missing": [], "replyNumbers": [1, 3]}]})
        check([a, b], complete + [mixed[0]], code=1)
        check([a, b], mixed + [mixed[0]], code=1)
        check([a, b], [c / "reply-1.json"], code=1)
        check([a, a], code=1)
        check([a, prepare("Tone")], code=1)
        check([a, b], mixed, "--property", "Tone", code=1)
        self.attempt.write_text("Changed draft.", encoding="utf-8")
        check([a, b], mixed, "--attempt", self.attempt, "--reference", self.reference, code=1)
        check([a, prepare()], code=1)

    def test_collects_the_blind_inbox_after_renaming_and_reordering_replies(self):
        groups = []
        reports = []
        for index in range(3):
            pair = Path(self.run_helper("Clarity").stdout.strip())
            session = Path(self.returns("start", pair).strip())
            paths = []
            for i in (1, 2):
                path = session / f"reply-{i}.json"
                answer = dict(json.loads(path.read_bytes()), pick="A" if i == 1 else "unsure",
                              observations=f"Read {i} for judge {index}")
                path.write_text(json.dumps(answer), encoding="utf-8")
                paths.append(path)
            groups.append([session, *paths])
            reports.append(json.loads(self.returns("collect", *groups[-1])))

        def inbox(groups, replies):
            return [arg for row in groups for arg in ("--judge", row[0])] + [
                arg for path in replies for arg in ("--reply", path)]

        paths = [row[i] for i in (1, 2) for row in groups]
        self.assertTrue(json.loads(self.returns("panel-check", *inbox(groups, paths)))["complete"])
        moved = [path.rename(self.work / f"return {i}.json") for i, path in enumerate(reversed(paths))]
        checks = ["--reference", self.reference, "--attempt", self.attempt, "--property", "Clarity"]
        result = json.loads(self.returns("panel", *inbox(groups, moved), *checks))
        self.assertEqual(result, {"judges": reports})
        two = inbox(groups[1:][::-1], [moved[i] for i in (1, 4, 3, 0)])
        self.assertEqual(json.loads(self.returns("panel", *two)), {"judges": reports[1:][::-1]})
        for invalid in (moved[:-1], moved[:-1] + moved[:1], moved + moved[:1]):
            self.returns("panel", *inbox(groups, invalid), code=1)
        self.returns("panel", *two, "--reply", moved[2], code=1)
        self.returns("panel", *two[:-1], moved[2], code=1)
        self.returns("panel", "--judge", groups[0][0], moved[2], moved[5], *two, code=1)
        self.attempt.write_text("Changed revision.", encoding="utf-8")
        self.returns("panel", *inbox(groups, moved), *checks, code=1)

    def test_panel_errors_use_inbox_positions_without_opening_the_replies(self):
        judges = []
        replies = []
        for _ in range(2):
            pair = Path(self.run_helper().stdout.strip())
            session = Path(self.returns("start", pair).strip())
            judges.extend(["--judge", session])
            path = session / "reply-1.json"
            path.write_text(json.dumps(dict(json.loads(path.read_bytes()), pick="B", observations="Private notes")),
                            encoding="utf-8")
            replies.append(path)

        bad = self.work / "private.json"
        other = session / "reply-2.json"
        for command in ("panel-check", "panel"):
            args = [command, *judges, "--reply", replies[1], "--reply", replies[0], "--reply"]
            bad.write_text(json.dumps(dict(json.loads(other.read_bytes()), pick="B")), encoding="utf-8")
            self.assertEqual(self.returns(*args, bad, code=1).strip(),
                             "judge returns: --reply 3: include the reader's observations")
            error = self.returns(*args, replies[1], code=1)
            self.assertIn("--reply 3", error)
            self.assertIn("--reply 1", error)
            self.assertNotIn("Private notes", error)
            bad.write_text("Private unfinished response", encoding="utf-8")
            self.assertEqual(self.returns(*args, bad, code=1).strip(), "judge returns: --reply 3: invalid JSON")

    def test_late_correction_identifies_both_replies_before_unblinding(self):
        judges = []
        paths = []
        for _ in range(2):
            session = Path(self.returns("start", Path(self.run_helper().stdout.strip())).strip())
            judges.extend(["--judge", session])
            for i in (1, 2):
                path = session / f"reply-{i}.json"
                reply = dict(json.loads(path.read_bytes()), pick="A", observations="First read")
                path.write_text(json.dumps(reply), encoding="utf-8")
                paths.append(path)

        revised = self.work / "updated.json"
        reply = dict(json.loads(paths[1].read_bytes()), pick="B", observations="Corrected read")
        revised.write_text(json.dumps(reply), encoding="utf-8")

        def inbox(files):
            return judges + [arg for path in files for arg in ("--reply", path)]

        for command in ("panel-check", "panel"):
            for files, first, second in ((paths + [revised], 2, 5), ([revised] + paths, 1, 3),
                                         (paths + [revised, self.work / "unneeded.json"], 2, 5)):
                message = self.returns(command, *inbox(files), code=1)
                self.assertEqual(message.strip(), f"judge returns: --reply {second}: same packet as --reply {first}")
        chosen = inbox([paths[0], *paths[2:], revised])
        self.assertTrue(json.loads(self.returns("panel-check", *chosen))["complete"])
        report = json.loads(self.returns("panel", *chosen))
        self.assertEqual(report["judges"][0]["reads"][1]["observations"], "Corrected read")

    def test_find_conflicts_and_unfinished_files_in_one_blind_inbox_check(self):
        panel = Path(self.run_helper("Clarity", "--judges", "3").stdout.strip())
        files = []
        for form in sorted((panel / "readers").glob("*/*/reply-*.json")):
            reply = dict(json.loads(form.read_bytes()), pick="B", observations="Private observation")
            path = self.work / f"private-{len(files)}.json"
            path.write_text(json.dumps(reply))
            files.append(path)

        def flags(paths):
            return [arg for path in paths for arg in ("--reply", path)]

        args = ["panel-check", "--panel-dir", panel, "--pin-inbox", "--show-routing"]
        self.assertEqual(self.returns(*args, "--all-errors", *flags(files)), self.returns(*args, *flags(files)))
        unfinished = self.work / "unfinished.json"
        unfinished.write_text(json.dumps(dict(reply, observations="")))
        invalid = self.work / "invalid.json"
        invalid.write_text("Private unfinished answer")
        mixed = flags([*files, files[2], files[0], unfinished, invalid])
        message = self.returns(*args, "--all-errors", *mixed, code=1)
        self.assertEqual(message.splitlines(), [
            "judge returns: --reply 7: same packet as --reply 3",
            "--reply 8: same packet as --reply 1",
            "--reply 9: same packet as --reply 6",
            "--reply 9: include the reader's observations",
            "--reply 10: invalid JSON",
        ])
        self.returns(*args, "--all-errors", "--all-errors", code=1)
        self.returns("panel", "--panel-dir", panel, *mixed, code=1)

    def test_check_reports_only_received_and_missing_packets(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        other = Path(self.returns("start", pair).strip())
        notes = self.work / "notes.txt"
        notes.write_text("The first line explains the next step.", encoding="utf-8")
        replies = []
        for i, pick in ((2, "unsure"), (1, "A")):
            reply = self.work / f"return-{i}.json"
            reply.write_text(self.returns("respond", pair / f"reader-{i}.json", session / f"reply-{i}.json",
                                          "--pick", pick, "--notes", notes), encoding="utf-8")
            replies.append(reply)
        checks = ("--reference", self.reference, "--attempt", self.attempt, "--property", "Clarity of the instruction")
        first = replies[0]
        self.assertEqual(json.loads(self.returns("check", session, first, *checks)),
                         {"received": ["reader-2.json"], "missing": ["reader-1.json"]})
        self.returns("check", other, first, code=1)
        self.returns("check", session, session / "reply-1.json", code=1)
        self.returns("check", session, first, first, code=1)
        self.returns("check", session, *replies, first, code=1)
        self.returns("check", session, first, "--property", "Tone", code=1)
        self.returns("collect", session, first, code=2)
        self.assertEqual(json.loads(self.returns("check", session, *replies, *checks)),
                         {"received": ["reader-1.json", "reader-2.json"], "missing": []})
        result = json.loads(self.returns("collect", session, *replies, *checks))
        self.assertEqual([row["pick"] for row in result["reads"]], ["A", "unsure"])
        self.attempt.write_text("Updated draft.", encoding="utf-8")
        self.returns("check", session, first, *checks, code=1)

    def test_handoff_recovers_a_blank_without_invalidating_the_first_reply(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        checks = ["--reference", self.reference, "--attempt", self.attempt, "--property", "Clarity of the instruction"]
        pin = ["--expect-session", self.returns("session-id", session).strip()]
        first, missing = session / "reply-1.json", session / "reply-2.json"
        expected = [first.read_bytes(), missing.read_bytes()]
        completed = dict(json.loads(expected[0]), pick="A", observations="Already reviewed.")
        first.write_text(json.dumps(completed), encoding="utf-8")
        missing.rename(self.work / "misplaced.json")

        out = Path(self.returns("handoff", session, *checks).strip())
        self.assertEqual({p.name for p in out.iterdir()}, {"reader-1", "reader-2"})
        for i in (1, 2):
            folder = out / f"reader-{i}"
            packet, form = folder / f"reader-{i}.json", folder / f"reply-{i}.json"
            self.assertEqual(set(folder.iterdir()), {packet, form})
            self.assertEqual(packet.read_bytes(), (pair / packet.name).read_bytes())
            self.assertEqual(form.read_bytes(), expected[i - 1])
            self.returns("view", packet, form, *pin)
        self.assertEqual(json.loads(first.read_bytes()), completed)
        self.assertFalse(missing.exists())
        notes = self.work / "notes.md"
        notes.write_text("Clearer.", encoding="utf-8")
        second = self.work / "second.json"
        self.returns("respond", packet, form, *pin, "--pick", "B", "--notes", notes, "--out", second)
        report = json.loads(self.returns("collect", session, second, first, *checks))
        self.assertEqual([r["pick"] for r in report["reads"]], ["A", "B"])
        self.assertNotEqual(Path(self.returns("handoff", session).strip()), out)

        before = set(session.iterdir())
        self.returns("handoff", session, "--property", "Tone", code=1)
        self.attempt.write_text("A later revision.", encoding="utf-8")
        self.returns("handoff", session, *checks, code=1)
        self.assertEqual(set(session.iterdir()), before)

    def test_handoff_replaces_only_the_missing_readers_form(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        other = Path(self.returns("start", pair).strip())
        pin = ["--expect-session", self.returns("session-id", session).strip()]
        notes = self.work / "notes"
        notes.write_text("Already reviewed.", encoding="utf-8")

        def answer(folder, i, filename):
            path = self.work / filename
            self.returns("respond", pair / f"reader-{i}.json", folder / f"reply-{i}.json",
                         "--pick", "A", "--notes", notes, "--out", path)
            return path

        replies = [answer(session, i, f"renamed-{3 - i}.json") for i in (1, 2)]
        for missing, received in enumerate(reversed(replies), 1):
            out = Path(self.returns("handoff", session, "--received", received, *pin).strip())
            folder = out / f"reader-{missing}"
            self.assertEqual(set(out.iterdir()), {folder})
            packet = folder / f"reader-{missing}.json"
            form = folder / f"reply-{missing}.json"
            self.assertEqual(set(folder.iterdir()), {packet, form})
            self.assertEqual(packet.read_bytes(), (pair / packet.name).read_bytes())
            self.assertEqual(form.read_bytes(), (session / form.name).read_bytes())
            replacement = self.work / f"replacement-{missing}"
            self.returns("respond", packet, form, *pin, "--pick", "B", "--notes", notes, "--out", replacement)
            report = json.loads(self.returns("collect", session, replacement, received, *pin))
            self.assertEqual(report["reads"][missing - 1]["pick"], "B")

        before = set(session.iterdir())
        stale = answer(other, 1, "earlier.json")
        for invalid in ([stale], [session / "reply-1.json"], [replies[0]] * 2, replies):
            flags = [arg for path in invalid for arg in ("--received", path)]
            error = self.returns("handoff", session, *flags, *pin, code=1)
            self.assertNotIn("Already reviewed", error)
        self.assertEqual(set(session.iterdir()), before)

    def test_save_reply_preserves_previous_work_on_retry(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        token = self.returns("session-id", session).strip()
        packet, form = pair / "reader-1.json", session / "reply-1.json"
        notes = self.work / "notes.md"
        notes.write_text("The café sign helps.\n", encoding="utf-8")
        args = ["respond", packet, form, "--pick", "A", "--notes", notes]
        saved = self.work / "first return.json"
        first = self.returns(*args).encode()
        self.assertEqual(self.returns(*args, "--expect-session", token, "--out", saved), "")
        self.assertEqual(saved.read_bytes(), first)
        self.returns("check", session, saved)

        notes.write_text("Changed observations.", encoding="utf-8")
        snapshot = {p: p.read_bytes() for p in self.work.rglob("*") if p.is_file()}
        fresh = self.work / "new.json"
        for dest in (saved, packet, form, notes):
            self.returns(*args, "--out", dest, code=1)
        self.returns(*args, "--expect-session", "old", "--out", saved, code=1)
        self.returns(*args, "--expect-session", "old", "--out", fresh, code=1)
        self.returns(*args, "--out", fresh, "--out", saved, code=1)
        self.assertEqual({p: p.read_bytes() for p in self.work.rglob("*") if p.is_file()}, snapshot)
        self.returns("check", session, saved)

    def test_coordinator_can_pin_a_reissued_session_before_handoff_or_collection(self):
        def completed(pair):
            session = Path(self.returns("start", pair).strip())
            paths = [session / f"reply-{i}.json" for i in (1, 2)]
            for path in paths:
                reply = dict(json.loads(path.read_bytes()), pick="A", observations="Private notes")
                path.write_text(json.dumps(reply), encoding="utf-8")
            return [session, *paths]

        pair = Path(self.run_helper().stdout.strip())
        old, current = completed(pair), completed(pair)
        other = completed(Path(self.run_helper().stdout.strip()))
        pin = ["--expect-session", self.returns("session-id", current[0]).strip()]
        second = ["--expect-session", self.returns("session-id", other[0]).strip()]
        for command in ("check", "collect"):
            self.assertEqual(self.returns(command, *current, *pin), self.returns(command, *current))
            self.returns(command, *old, *pin, code=1)
            self.returns(command, *current, *pin, *pin, code=1)
        before = set(old[0].iterdir())
        self.returns("handoff", old[0], *pin, code=1)
        self.assertEqual(set(old[0].iterdir()), before)
        handoff = Path(self.returns("handoff", current[0], *pin).strip())
        self.assertEqual(json.loads((handoff / "reader-1/reply-1.json").read_bytes())["session"], pin[1])

        for command in ("panel-check", "panel"):
            def inbox(group):
                return [command, "--judge", other[0], "--judge", group[0]] + [
                    arg for path in [*group[1:], *other[1:]] for arg in ("--reply", path)]
            self.assertEqual(self.returns(*inbox(current), *second, *pin), self.returns(*inbox(current)))
            self.returns(*inbox(current), *second, code=1)
            message = self.returns(*inbox(old), *second, *pin, code=1)
            self.assertIn("--judge 2", message)
            self.assertNotIn(pin[1], message)
            self.assertNotIn("Private notes", message)

    def test_reader_can_pin_the_reissued_session_for_the_same_packet(self):
        pair = Path(self.run_helper().stdout.strip())
        old = Path(self.returns("start", pair).strip())
        current = Path(self.returns("start", pair).strip())
        checks = ["--reference", self.reference, "--attempt", self.attempt, "--property", "Clarity of the instruction"]
        token = json.loads((current / "session.json").read_bytes())["session"]
        self.assertEqual(self.returns("session-id", current, *checks), token + "\n")
        self.returns("session-id", current, "--property", "Tone", code=1)
        packet = pair / "reader-2.json"
        earlier = old / "reply-2.json"
        form = current / "reply-2.json"
        notes = self.work / "notes.md"
        notes.write_text("The first line is clearer.", encoding="utf-8")
        pin = ["--expect-session", token]
        options = ["--pick", "B", "--notes", notes]
        for command, args in (("view", []), ("respond", options)):
            self.returns(command, packet, earlier, *args, *pin, code=1)
            self.returns(command, packet, form, *args, *pin, *pin, code=1)
            self.returns(command, packet, form, *args, "--expect-session", "", code=1)
            self.assertEqual(self.returns(command, packet, form, *args, *pin),
                             self.returns(command, packet, form, *args))
        reply = self.work / "completed.json"
        reply.write_text(self.returns("respond", packet, form, *options, *pin), encoding="utf-8")
        self.returns("check", current, reply, *checks)
        self.returns("check", old, reply, code=1)
        self.attempt.write_text("Different revision.", encoding="utf-8")
        self.returns("session-id", current, *checks, code=1)

    def test_view_checks_a_reader_handoff_before_any_pick_or_notes(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        packet = self.work / "comparison.json"
        form = self.work / "blank.json"
        shutil.copyfile(pair / "reader-2.json", packet)
        shutil.copyfile(session / "reply-1.json", form)
        self.returns("view", packet, form, code=1)
        shutil.copyfile(session / "reply-2.json", form)
        original = packet.read_bytes(), form.read_bytes()
        data = json.loads(original[0])
        # Only the two delivered files are available to the reader.
        shutil.rmtree(pair)
        output = self.returns("view", packet, form)
        expected = "\n\n".join([data["property"], data["instructions"], "A", data["A"], "B", data["B"]])
        self.assertEqual(output, expected.replace("\r\n", "\n") + "\n")
        self.assertEqual((packet.read_bytes(), form.read_bytes()), original)
        packet.write_bytes(b"\xef\xbb\xbf" + original[0])
        self.returns("view", packet, form, code=1)
        packet.write_bytes(original[0])
        answer = dict(json.loads(original[1]), pick="A", observations="Already reviewed.")
        form.write_text(json.dumps(answer), encoding="utf-8")
        self.returns("view", packet, form, code=1)

    def test_reader_can_answer_from_a_handoff_without_the_operator_files(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        handoff = self.work / "reader"
        handoff.mkdir()
        packet = handoff / "text comparison.json"
        form = handoff / "return form.json"
        notes = handoff / "notes.md"
        notes.write_bytes("The opening says “Read”.\r\n".encode())
        shutil.copyfile(pair / "reader-2.json", packet)
        shutil.copyfile(session / "reply-1.json", form)
        args = ("respond", packet, form, "--pick", "B", "--notes", notes)
        self.returns(*args, code=1)
        shutil.copyfile(session / "reply-2.json", form)
        result = json.loads(self.returns(*args))
        blank = json.loads(form.read_text())
        self.assertEqual(result, {**blank, "pick": "B", "observations": notes.read_bytes().decode()})
        self.assertIsNone(blank["pick"])
        self.assertNotIn("PRIVATE-", json.dumps(result))
        for invalid in (b" \n", b"\xff"):
            notes.write_bytes(invalid)
            self.returns(*args, code=1)

    def test_each_reply_needs_one_pick_and_one_nonblank_observation(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        notes = self.work / "notes.md"
        notes.write_bytes("\ufeff“Read” is direct.\r\n".encode())
        other = self.work / "alternative.md"
        other.write_text("A different reason.", encoding="utf-8")
        form = session / "reply-1.json"
        original = form.read_bytes()
        args = ("respond", pair / "reader-1.json", form, "--pick", "A", "--notes", notes)
        for extra in (("--pick=B",), ("--pick", "A"), ("--notes", other), (f"--notes={notes}",)):
            with self.subTest(extra=extra):
                self.returns(*args, *extra, code=1)
        first = self.work / "first.json"
        first.write_text(self.returns(*args), encoding="utf-8")
        second = self.work / "second.json"
        reply = json.loads((session / "reply-2.json").read_bytes())
        reply.update(pick="unsure", observations="\ufeff \r\n")
        second.write_text(json.dumps(reply), encoding="utf-8")
        self.returns("collect", session, second, first, code=1)
        reply["observations"] = "Both are direct."
        second.write_text(json.dumps(reply), encoding="utf-8")
        reads = json.loads(self.returns("collect", session, second, first))["reads"]
        self.assertEqual([r["pick"] for r in reads], ["A", "unsure"])
        self.assertEqual(reads[0]["observations"], notes.read_bytes().decode())
        self.assertEqual(form.read_bytes(), original)

    def test_check_property_when_the_same_texts_are_judged_twice(self):
        prop = "Clarity of the résumé"
        pair = Path(self.run_helper(prop).stdout.strip())
        other = Path(self.run_helper("Tone of the opening").stdout.strip())
        paths = ("--reference", self.reference, "--attempt", self.attempt)
        expected = ("--property", prop)
        original = {p.name: p.read_bytes() for p in other.iterdir()}
        self.returns("start", other, *paths, *expected, code=1)
        self.assertEqual({p.name: p.read_bytes() for p in other.iterdir()}, original)
        self.returns("start", pair, *expected, *expected, code=1)
        self.returns("start", pair, "--property", " ", code=1)
        session = Path(self.returns("start", pair, *paths, *expected).strip())
        replies = [session / f"reply-{i}.json" for i in (1, 2)]
        for reply in replies:
            form = json.loads(reply.read_bytes())
            form.update(pick="unsure", observations="Both openings give the same direction.")
            reply.write_bytes(json.dumps(form).encode("utf-8-sig"))
        args = ("collect", session, *reversed(replies))
        baseline = self.returns(*args)
        self.assertEqual(json.loads(baseline)["property"], prop)
        self.returns(*args, *paths, "--property", "Tone of the opening", code=1)
        self.returns(*args, "--property", prop.lower(), code=1)
        self.returns(*args, *expected, *expected, code=1)
        self.assertEqual(self.returns(*args, *paths, *expected), baseline)
        self.assertEqual(self.returns(*args, *expected), baseline)

    def test_start_checks_current_sources_before_creating_any_return_forms(self):
        pair = Path(self.run_helper().stdout.strip())
        original = {path.name: path.read_bytes() for path in pair.iterdir()}
        args = ("start", pair, "--attempt", self.attempt, "--reference", self.reference)
        for partial in (args[:4], args[:2] + args[4:], args + args[2:4], args + args[4:]):
            self.returns(*partial, code=1)
        self.returns("start", pair, "--reference", self.attempt, "--attempt", self.reference, code=1)
        for path, revised in ((self.attempt, b"An updated opening.\n"),
                              (self.reference, self.reference.read_bytes().replace(b"\r\n", b"\n"))):
            previous = path.read_bytes()
            path.write_bytes(revised)
            self.returns(*args, code=1)
            self.assertEqual(path.read_bytes(), revised)
            path.write_bytes(previous)
        self.assertEqual({path.name: path.read_bytes() for path in pair.iterdir()}, original)

        session = Path(self.returns(*args).strip())
        for i in (1, 2):
            form = json.loads((session / f"reply-{i}.json").read_bytes())
            self.assertEqual(form["packetSha256"], hashlib.sha256(original[f"reader-{i}.json"]).hexdigest())
            self.assertIsNone(form["pick"])
            self.assertNotIn("PRIVATE-", json.dumps(form))
        self.assertNotEqual(Path(self.returns("start", pair).strip()), session)

    def test_collect_against_the_current_sources_only_when_both_match(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        replies = [session / f"reply-{i}.json" for i in (1, 2)]
        for path in replies:
            form = json.loads(path.read_bytes())
            form.update(pick="A", observations="First instruction stands out.")
            path.write_bytes(json.dumps(form).encode("utf-8-sig"))
        args = ("collect", session, *reversed(replies))
        original = self.returns(*args)
        reference = self.work / "copy of reference.md"
        shutil.copyfile(self.reference, reference)
        checked = (*args, "--reference", reference, "--attempt", self.attempt)
        self.assertEqual(self.returns(*checked), original)
        self.returns(*args, "--attempt", self.attempt, code=1)
        self.returns(*args, "--reference", reference, code=1)
        self.returns(*args, "--reference", self.attempt, "--attempt", reference, code=1)
        self.returns(*checked, "--attempt", self.attempt, code=1)
        self.returns(*checked, "--reference", self.reference, code=1)
        for path, replacement in ((reference, reference.read_bytes().replace(b"\r\n", b"\n")),
                                  (self.attempt, b"Read the red line.\n"),
                                  (self.attempt, b"\xef\xbb\xbf" + self.attempt.read_bytes())):
            with self.subTest(replacement=replacement):
                saved = path.read_bytes()
                path.write_bytes(replacement)
                self.returns(*checked, code=1)
                self.assertEqual(path.read_bytes(), replacement)
                path.write_bytes(saved)
        self.assertEqual(self.returns(*checked), original)
        reference.unlink()
        self.returns(*checked, code=1)
        self.assertEqual(self.returns(*args), original)

    def test_operator_recovers_exact_sources_after_the_working_files_change(self):
        self.reference.write_bytes(b"\xef\xbb\xbf" + self.reference.read_bytes())
        self.attempt.write_bytes("A later café".encode())
        originals = {"reference.txt": self.reference.read_bytes(), "attempt.txt": self.attempt.read_bytes()}
        pair = Path(self.run_helper("Order").stdout.strip())
        session = Path(self.returns("start", pair).strip())
        issued = self.returns("session-id", session).strip()
        self.reference.write_bytes(b"Updated reference")
        self.attempt.write_bytes(b"Updated draft")
        args = ["recover-sources", session, "--expect-session", issued, "--out-parent", self.output]
        self.returns(*args, "--property", "Tone", code=1)
        self.returns(*args[:3], "another", *args[4:], code=1)
        self.returns(*args, "--expect-session", issued, code=1)
        self.returns(*args, "--out-parent", self.output, code=1)
        self.returns(*args[:2], *args[4:], code=2)
        self.assertEqual(list(self.output.iterdir()), [pair])
        restored = Path(self.returns(*args, "--property", "Order").strip())
        self.assertNotEqual(restored, Path(self.returns(*args).strip()))
        self.assertEqual({p.name: p.read_bytes() for p in restored.iterdir()}, originals)
        self.assertEqual(self.reference.read_bytes(), b"Updated reference")
        self.assertEqual(self.attempt.read_bytes(), b"Updated draft")
        self.assertEqual(self.returns("session-id", session, "--reference", restored / "reference.txt",
                                      "--attempt", restored / "attempt.txt").strip(), issued)
        before = set(self.output.iterdir())
        (pair / "reader-2.json").write_bytes(b"{}")
        self.returns(*args, code=1)
        self.assertEqual(set(self.output.iterdir()), before)

    def test_revision_uses_the_original_bar_and_a_fresh_session(self):
        reference = self.reference.read_bytes()
        original = self.attempt.read_bytes()
        pair = Path(self.run_helper("First step").stdout.strip())
        session = Path(self.returns("start", pair).strip())
        issued = self.returns("session-id", session).strip()
        self.reference.write_bytes(b"Changed working copy")
        args = ["revise", session, "--expect-session", issued, "--out-parent", self.output,
                "--attempt", self.attempt]
        for rejected in (reference, original, original.replace(b"\n", b"\r\n"), b" "):
            self.attempt.write_bytes(rejected)
            self.returns(*args, code=1)
        self.attempt.write_bytes(b"Start here.")
        self.returns(*args, "--property", "Tone", code=1)
        self.returns(*args[:3], "old", *args[4:], code=1)
        self.assertEqual(list(self.output.iterdir()), [pair])
        fresh = Path(self.returns(*args).strip())
        self.assertNotEqual(self.returns("session-id", fresh).strip(), issued)
        self.assertEqual(self.returns("session-id", session).strip(), issued)
        packets = [json.loads((fresh.parent / f"reader-{i}.json").read_bytes()) for i in (1, 2)]
        self.assertEqual(packets[0]["A"], packets[1]["B"])
        for packet in packets:
            self.assertEqual(packet["property"], "First step")
            self.assertEqual({packet["A"].encode(), packet["B"].encode()}, {reference, b"Start here."})

    def test_collect_editor_marked_returns_without_changing_packet_identity(self):
        pair = Path(self.run_helper().stdout.strip())
        session = Path(self.returns("start", pair).strip())
        replies = [session / f"reply-{i}.json" for i in (1, 2)]
        observations = "The opening says “Read”.\r\n"
        for path in replies:
            form = json.loads(path.read_bytes())
            form.update(pick="unsure", observations=observations)
            path.write_bytes(json.dumps(form, ensure_ascii=False).encode("utf-8-sig"))
        report = json.loads(self.returns("collect", session, *reversed(replies)))
        self.assertEqual([row["observations"] for row in report["reads"]], [observations, observations])
        packet = pair / "reader-1.json"
        packet.write_bytes(b"\xef\xbb\xbf" + packet.read_bytes())
        self.returns("collect", session, *replies, code=1)

    def test_single_and_grouped_errors_locate_the_file_without_reading_the_picks(self):
        def judge():
            session = Path(self.returns("start", Path(self.run_helper().stdout.strip())).strip())
            paths = [session / f"reply-{i}.json" for i in (2, 1)]
            for path in paths:
                reply = dict(json.loads(path.read_bytes()), pick="A", observations="Private note")
                path.write_text(json.dumps(reply), encoding="utf-8")
            return session, *paths

        a = judge()
        b, first, second = judge()
        invalid = self.work / "unfinished.json"
        invalid.write_text("Private note", encoding="utf-8")
        for command, args, flag, label in (
            ("check", [b], [], "reply"),
            ("collect", [b], [], "reply"),
            ("handoff", [b, "--received"], ["--received"], "--received"),
            ("panel", ["--judge", *a, "--judge", b], [], "--judge 2 reply"),
        ):
            def error(path):
                return self.returns(command, *args, first, *flag, path, code=1).strip()

            self.assertEqual(error(invalid), f"judge returns: {label} 2: invalid JSON")
            self.assertEqual(error(first), f"judge returns: {label} 2: same packet as {label} 1")
            self.assertIn(f"{label} 2: reply belongs to another return session", error(a[1]))
        self.assertFalse(list(b.glob("handoff-*")))
        self.assertEqual(len(json.loads(self.returns("collect", b, first, second))["reads"]), 2)

    def test_panel_handoff_routes_only_missing_readers_in_a_shuffled_inbox(self):
        sessions = [Path(self.returns("start", Path(self.run_helper().stdout.strip())).strip()) for _ in range(3)]
        judges = [arg for s in sessions for arg in ("--judge", s)]
        ids = [arg for s in sessions for arg in ("--expect-session", self.returns("session-id", s).strip())]
        notes = self.work / "notes"
        notes.write_text("Private observations", encoding="utf-8")
        replies = []

        def answer(folder, i, source):
            path = self.work / f"received-{len(replies)}"
            self.returns("respond", source / f"reader-{i}.json", folder / f"reply-{i}.json",
                         "--pick", "A", "--notes", notes, "--out", path)
            replies.extend(["--reply", path])

        for j, i in ((2, 2), (1, 2), (1, 1)):
            answer(sessions[j - 1], i, sessions[j - 1].parent)
        dest = self.work / "handoffs"
        dest.mkdir()
        args = ["panel-handoff", *judges, "--out-parent", dest]
        for invalid in (ids[:-2] + ids[:2], ids + replies[:2], ids + ["--out-parent", dest]):
            self.returns(*args, *invalid, *replies, code=1)
            self.assertEqual(list(dest.iterdir()), [])
        out = Path(self.returns(*args, *ids, *replies).strip())
        self.assertEqual(out.parent, dest)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["judge-2", "judge-3"])
        self.assertEqual(sorted(str(p.relative_to(out)) for p in out.glob("*/*")),
                         ["judge-2/reader-1", "judge-3/reader-1", "judge-3/reader-2"])
        for j, i in ((3, 2), (2, 1), (3, 1)):
            folder = out / f"judge-{j}" / f"reader-{i}"
            packet, form = f"reader-{i}.json", f"reply-{i}.json"
            self.assertEqual(set(folder.iterdir()), {folder / packet, folder / form})
            self.assertEqual((folder / packet).read_bytes(), (sessions[j - 1].parent / packet).read_bytes())
            self.assertEqual((folder / form).read_bytes(), (sessions[j - 1] / form).read_bytes())
            answer(folder, i, folder)
        self.returns(*args, *ids, *replies, code=1)
        self.assertEqual(list(dest.iterdir()), [out])
        self.assertTrue(json.loads(self.returns("panel-check", *judges, *ids, *replies))["complete"])
        self.assertEqual(len(json.loads(self.returns("panel", *judges, *ids, *replies))["judges"]), 3)

    def test_panel_packet_routing_matches_renamed_replies_in_both_orders(self):
        a, b = [Path(self.returns("start", self.run_helper().stdout.strip()).strip()) for _ in range(2)]
        files = []
        for s, i in ((b, 2), (a, 1), (b, 1)):
            path = self.work / f"incoming-{len(files)}"
            form = json.loads((s / f"reply-{i}.json").read_bytes())
            path.write_text(json.dumps(dict(form, pick="A", observations="Private note")), encoding="utf-8")
            files.append(path)
        args = ["panel-check", "--judge", a, "--judge", b]
        for order, first, second in ((files, 3, 1), (files[::-1], 1, 3)):
            inbox = [arg for path in order for arg in ("--reply", path)]
            plain = json.loads(self.returns(*args, *inbox))
            routed = json.loads(self.returns(*args, *inbox, "--show-routing"))
            self.assertEqual(routed["judges"][0].pop("replyByPacket"), {"reader-1.json": 2})
            self.assertEqual(routed["judges"][1].pop("replyByPacket"),
                             {"reader-1.json": first, "reader-2.json": second})
            self.assertEqual(routed, plain)
            self.assertNotIn("Private note", str(routed))
        empty = json.loads(self.returns(*args, "--show-routing"))
        self.assertEqual([j["replyByPacket"] for j in empty["judges"]], [{}, {}])
        self.returns(*args, "--show-routing", "--show-routing", code=1)
        self.returns(*args, "--show-routing", "--reply", files[0], "--reply", files[0], code=1)

    def test_panel_inbox_pin_catches_late_corrections_before_resend_or_collection(self):
        folders = [Path(self.returns("start", self.run_helper().stdout.strip()).strip()) for _ in range(2)]
        judges = [arg for s in folders for arg in ("--judge", s)]
        files = []
        for s in folders:
            for i in (1, 2):
                path = s / f"reply-{i}.json"
                reply = dict(json.loads(path.read_bytes()), pick="A", observations="Original note")
                path.write_text(json.dumps(reply), encoding="utf-8")
                files.append(path)

        def inbox(paths):
            return [arg for p in paths for arg in ("--reply", p)]

        def pin(paths):
            raw = self.returns("panel-check", *judges, *inbox(paths), "--pin-inbox", "--show-routing")
            self.assertNotIn("Original note", raw)
            result = json.loads(raw)
            value = result.pop("inboxId")
            self.assertRegex(value, "^[0-9a-f]{64}$")
            self.assertEqual(result, json.loads(self.returns("panel-check", *judges, *inbox(paths), "--show-routing")))
            return ["--expect-inbox", value]

        partial = pin(files[:-1])
        full = pin(files)
        self.assertNotEqual(partial, full)
        dest = self.work / "destination"
        dest.mkdir()
        resend = ["panel-handoff", *judges, "--out-parent", dest, *inbox(files[:-1])]
        self.returns(*resend, *full, code=1)
        saved = json.loads(files[0].read_bytes())
        files[0].write_text(json.dumps(dict(saved, observations="Corrected note")), encoding="utf-8")
        self.returns(*resend, *partial, code=1)
        self.assertEqual(list(dest.iterdir()), [])
        for cmd in ("panel-check", "panel"):
            self.returns(cmd, *judges, *inbox(files), *full, code=1)
        files[0].write_text(json.dumps(saved, indent=4, sort_keys=True), encoding="utf-8")
        self.returns(*resend, *partial)
        files[0] = files[0].rename(self.work / "renamed.json")
        self.assertEqual(pin(files[::-1]), full)
        self.returns("panel", *judges, *inbox(files), *full, *full, code=1)
        self.returns("panel", *judges, *inbox(files), "--expect-inbox", "", code=1)
        self.assertEqual(self.returns("panel", *judges, *inbox(files[::-1]), *full),
                         self.returns("panel", *judges, *inbox(files)))

    def test_extend_a_checked_panel_with_new_readings_without_unblinding(self):
        panel = Path(self.run_helper("Clarity", "--judges", "2").stdout.strip())
        args = ["panel-check", "--panel-dir", panel]
        files = sorted((panel / "readers").glob("*/*/reply-*.json"))
        for path in files:
            form = json.loads(path.read_bytes())
            path.write_text(json.dumps(dict(form, pick="A", observations="Private note")))
        earlier = ["--reply", files[2], "--reply", files[0]]
        additions = ["--add-reply", files[1], "--add-reply", files[3]]
        pin = json.loads(self.returns(*args, *earlier, "--pin-inbox"))["inboxId"]
        extend = [*args, *earlier, "--expect-inbox", pin]
        raw = self.returns(*extend, *additions)
        self.assertNotIn("Private note", raw)
        result = json.loads(raw)
        self.assertTrue(result["complete"])
        self.assertEqual([j["replyNumbers"] for j in result["judges"]], [[2, 3], [1, 4]])
        all_files = [arg for path in files for arg in ("--reply", path)]
        self.returns("panel", *args[1:], *all_files, "--expect-inbox", result["inboxId"])
        self.returns(*args, *earlier, *additions, code=1)
        self.returns(*extend, "--add-reply", files[0], code=1)
        files[0].write_text(json.dumps(dict(json.loads(files[0].read_bytes()), pick="B")))
        self.returns(*extend, *additions, code=1)

    def test_extend_the_pinned_first_reading_when_the_other_reader_responds(self):
        session = Path(self.returns("start", self.run_helper().stdout.strip()).strip())
        earlier, later = [session / f"reply-{i}.json" for i in (2, 1)]
        for path in (earlier, later):
            path.write_text(json.dumps(dict(json.loads(path.read_bytes()), pick="B", observations="My note")))
        args = ["check", session, earlier]
        pin = json.loads(self.returns(*args, "--pin-inbox"))["inboxId"]
        retained = ["--expect-inbox", pin]
        add = ["--add-reply", later]
        result = json.loads(self.returns(*args, *retained, *add))
        self.assertEqual(result, json.loads(self.returns("check", session, later, earlier, "--pin-inbox")))
        self.assertEqual(set(result), {"inboxId", "received", "missing"})
        self.assertEqual(result["missing"], [])
        self.returns("collect", session, later, earlier, "--expect-inbox", result["inboxId"])
        for extra in (add, [*retained, *add, *add], [*retained, "--add-reply", earlier],
                      [later, *retained, *add], ["--expect-inbox", result["inboxId"], *add]):
            self.returns(*args, *extra, code=1)
        earlier.write_text(json.dumps(dict(json.loads(earlier.read_bytes()), observations="Changed note")))
        self.returns(*args, *retained, *add, code=1)

    def test_single_inbox_pin_prevents_a_changed_pick_between_check_and_collection(self):
        session = Path(self.returns("start", self.run_helper().stdout.strip()).strip())
        first, second = [session / f"reply-{i}.json" for i in (1, 2)]
        for path in (first, second):
            reply = dict(json.loads(path.read_bytes()), pick="A", observations="Private note")
            path.write_text(json.dumps(reply), encoding="utf-8")
        expected = ["--expect-session", self.returns("session-id", session).strip()]

        def pin(*paths):
            plain = json.loads(self.returns("check", session, *paths))
            result = json.loads(self.returns("check", session, *paths, *expected, "--pin-inbox"))
            value = result.pop("inboxId")
            self.assertRegex(value, "^[0-9a-f]{64}$")
            self.assertEqual(result, plain)
            return ["--expect-inbox", value]

        partial, full = pin(first), pin(first, second)
        original = first.read_bytes()
        first.write_text(json.dumps(dict(json.loads(original), pick="B")), encoding="utf-8")
        self.returns("check", session, first, *partial, code=1)
        self.returns("handoff", session, "--received", first, *partial, *expected, code=1)
        self.assertFalse(list(session.glob("handoff-*")))
        self.returns("collect", session, second, first, *full, code=1)
        first.write_bytes(original)
        self.assertEqual(pin(second, first), full)
        out = Path(self.returns("handoff", session, "--received", first, *partial, *expected).strip())
        self.assertEqual(list(out.iterdir()), [out / "reader-2"])
        self.returns("check", session, first, "--pin-inbox", "--pin-inbox", code=1)
        self.returns("collect", session, first, second, *full, *full, code=1)
        self.assertEqual(self.returns("collect", session, second, first, *full, *expected),
                         self.returns("collect", session, first, second))

    def test_compact_panel_report_round_trips_every_read_and_keeps_inbox_checks(self):
        groups = []
        for index in range(3):
            session = Path(self.returns("start", self.run_helper().stdout.strip()).strip())
            paths = []
            for i in (1, 2):
                path = session / f"reply-{i}.json"
                form = json.loads(path.read_bytes())
                pick = [("A", "B"), ("A", "A"), ("unsure", "B")][index][i - 1]
                form.update(pick=pick, observations="Same note\r\nÉvidence" if i == 1 else f"Reading {index}")
                path.write_text(json.dumps(form), encoding="utf-8")
                paths.append(path)
            groups.append([session, *paths])

        for chosen in (groups[:2], groups[::-1]):
            grouped = [arg for group in chosen for arg in ("--judge", *group)]
            inbox = [arg for session, *_ in chosen for arg in ("--judge", session)]
            inbox += [arg for _, *files in reversed(chosen) for path in files[::-1] for arg in ("--reply", path)]
            pin = json.loads(self.returns("panel-check", *inbox, "--pin-inbox"))["inboxId"]
            original = self.returns("panel", *grouped)
            for args in (grouped, [*inbox, "--expect-inbox", pin]):
                encoded = self.returns("panel", *args, "--compact")
                self.assertLess(len(encoded.encode()), len(original.encode()))
                compact = json.loads(encoded)
                self.assertEqual(set(compact), {"property", "sha256", "judges"})
                for judge in compact["judges"]:
                    self.assertEqual(set(judge), {"session", "reads", "orderCheck"})
                    judge.update(property=compact["property"], sha256=compact["sha256"])
                self.assertEqual({"judges": compact["judges"]}, json.loads(original))
            self.returns("panel", *inbox, "--compact", "--expect-inbox", "outdated", code=1)
            self.returns("panel", *inbox[:-2], "--compact", code=1)
            self.returns("panel", *inbox, "--compact", "--compact", code=1)

    def test_trajectory_limits_both_eligible_rounds_and_token_spend(self):
        path = self.work / "history.json"
        history = [dict(snapshot=str(i), critic=3 - i, craft=0, tokens=20) for i in range(3)]
        path.write_text(json.dumps(history))
        args = ["trajectory", path, "--max-rounds", "2", "--max-tokens", "50", "--first-cost", "20"]
        for rounds, cap, count, binding in [
            (2, 50, 2, ["rounds", "tokens"]), (1, 100, 1, ["rounds"]),
            (3, 19, 0, ["tokens"]), (3, 40, 2, ["tokens"]), (4, 80, 3, []),
        ]:
            args[3], args[5] = str(rounds), str(cap)
            result = json.loads(self.returns(*args))
            self.assertEqual(len(result["rounds"]), 3)
            self.assertEqual(result["bestSnapshots"], [str(count - 1)] if count else [])
            self.assertEqual(result["ceiling"], {
                "unit": "tokens", "limit": cap, "spent": count * 20,
                "nextCost": 20, "eligibleRounds": count, "roundLimit": rounds,
                "binding": binding, "stopReason": "ceiling" if binding else None})
        self.returns(*args[:-2], code=1)
        self.returns(*args, "--max-rounds", "5", code=1)
        path.write_text(json.dumps([dict(row, critic=3) for row in history]))
        result = json.loads(self.returns(*args))
        self.assertEqual(result["ceiling"]["stopReason"], "stall")
        self.assertEqual(result["ceiling"]["binding"], [])

    def test_trajectory_accounts_for_the_written_budget_before_starting_another_round(self):
        path = self.work / "history.json"
        rows = [{"snapshot": name, "critic": count, "craft": None}
                for name, count in [("a", 5), ("b", 3), ("c", 1)]]
        path.write_text(json.dumps(rows))
        limited = json.loads(self.returns("trajectory", path, "--max-rounds", "2"))
        self.assertEqual(limited["bestSnapshots"], ["b"])
        self.assertEqual(len(limited["rounds"]), 3)
        self.assertEqual(limited["ceiling"]["stopReason"], "ceiling")
        self.assertEqual(limited["ceiling"]["eligibleRounds"], 2)
        args = ["trajectory", path, "--max-tokens", "10", "--first-cost", "3"]
        self.returns(*args, code=1)
        costs = [dict(row, tokens=cost) for row, cost in zip(rows, (3, 4, 1))]
        path.write_text(json.dumps(costs))
        result = json.loads(self.returns(*args))
        self.assertEqual(result["bestSnapshots"], ["b"])
        self.assertEqual(result["ceiling"], {"unit": "tokens", "limit": 10, "spent": 7,
                         "nextCost": 4, "eligibleRounds": 2, "stopReason": "ceiling"})
        args[3] = "11"
        self.assertEqual(json.loads(self.returns(*args))["bestSnapshots"], ["c"])
        for invalid in (0, -1, True, 1.5):
            path.write_text(json.dumps([dict(costs[0], tokens=invalid)]))
            self.returns(*args, code=1)

    def test_trajectory_checks_initial_cost_and_preserves_an_earlier_stall(self):
        path = self.work / "history.json"
        path.write_text("[]")
        args = ["trajectory", path, "--max-tokens", "10", "--first-cost", "11"]
        result = json.loads(self.returns(*args))
        self.assertEqual(result["bestSnapshots"], [])
        self.assertEqual(result["ceiling"]["stopReason"], "ceiling")
        args[-1] = "10"
        self.assertIsNone(json.loads(self.returns(*args))["ceiling"]["stopReason"])
        for opts in (args[:-2], [*args[:2], *args[-2:]], [*args, "--max-tokens", "50"],
                     [*args[:2], "--max-rounds", "0"]):
            self.returns(*opts, code=1)
        rows = [{"snapshot": str(n), "critic": count, "craft": 0, "tokens": 2}
                for n, count in enumerate([3, 3, 4, 0])]
        path.write_text(json.dumps(rows))
        result = json.loads(self.returns(*args))
        self.assertEqual(result["ceiling"]["stopReason"], "stall")
        self.assertEqual(result["ceiling"]["spent"], 6)
        self.assertEqual(result["bestSnapshots"], ["0", "1"])

    def test_a_tell_stays_open_until_a_verdict_drops_it(self):
        path = self.work / "history.json"

        def evaluate(*counts, cap=None):
            rows = [{"snapshot": f"v{n}", "critic": critic, "craft": craft}
                    for n, (critic, craft) in enumerate(counts, 1)]
            path.write_text(json.dumps(rows))
            args = ("--max-rounds", str(cap)) if cap else ()
            return json.loads(self.returns("trajectory", path, *args))

        # The judge has not run in these. A flat critic calls for one. It is not a stall.
        waiting = evaluate((4, None), (4, None), (5, None))
        self.assertIsNone(waiting["stalledAt"])
        self.assertTrue(waiting["judgeDue"])
        self.assertTrue(evaluate((4, None), (0, None))["judgeDue"])
        for counts in ([(4, None)], [(0, None)], [(4, None), (3, None)], [(4, None), (4, None), (2, None)]):
            self.assertNotIn("judgeDue", evaluate(*counts))
        # A verdict finishes the last allowed round. It does not start another one.
        self.assertTrue(evaluate((4, None), (4, None), cap=2)["judgeDue"])
        self.assertNotIn("judgeDue", evaluate((4, None), (4, None), (4, None), cap=2))
        # It does cost tokens.
        rows = [{"snapshot": name, "critic": 4, "craft": None, "tokens": 100} for name in "ab"]
        path.write_text(json.dumps(rows))
        for cap, rounds, due in ((200, 9, False), (300, 9, True), (300, 2, True), (200, 2, False)):
            limits = ("--max-tokens", str(cap), "--first-cost", "100")
            for extra in ((), ("--max-rounds", str(rounds))):
                result = json.loads(self.returns("trajectory", path, *limits, *extra))
                self.assertEqual("judgeDue" in result, due, (cap, extra))
        self.assertEqual(evaluate((5, None), (3, None))["bestSnapshots"], ["v2"])

        # The first verdict names tells that were there all along.
        first = evaluate((4, None), (2, None), (2, None), (1, 3))
        self.assertIsNone(first["stalledAt"])
        self.assertEqual([row["delta"] for row in first["rounds"]], [None, -2, 0, -1])
        self.assertEqual(first["bestSnapshots"], ["v4"])
        self.assertEqual(evaluate((4, None), (2, None), (2, 3), (2, 3), (3, 2))["stalledAt"], 5)

        # Between verdicts the critic can be flat while the judge's tells close.
        for closing in ([(0, 3), (0, None), (0, 0)], [(1, 5), (1, None), (1, 3), (1, None), (1, 1)]):
            result = evaluate(*closing)
            self.assertIsNone(result["stalledAt"])
            self.assertEqual(result["bestSnapshots"], [f"v{len(closing)}"])
        # Skipping the judge neither closes its tells nor stalls the loop.
        skipped = evaluate((5, None), (2, 3), (2, None), (2, None))
        self.assertIsNone(skipped["stalledAt"])
        # Light owes one verdict. After it comes one more round, then the loop stops.
        self.assertNotIn("judgeDue", skipped)
        self.assertNotIn("judgeDue", evaluate((4, None), (0, None), (0, 6), (0, None)))
        self.assertEqual(skipped["rounds"][-1]["total"], 5)
        # Two verdicts in a row without a drop stall it, with or without a round between them.
        self.assertEqual(evaluate((2, 3), (1, None), (2, 3), (1, None), (2, 4))["stalledAt"], 5)

        # A parked loop offers neither a draft nobody judged on a false zero,
        # nor the draft the judge rejected once later work closed critic findings.
        for counts, best in [([(5, None), (3, None), (3, 4), (1, 3)], "v4"),
                             ([(5, None), (3, None), (3, 4), (2, None), (1, None)], "v5"),
                             ([(8, 5), (6, None), (4, None), (2, None), (1, None)], "v5")]:
            parked = evaluate(*counts, cap=len(counts))
            self.assertEqual(parked["ceiling"]["stopReason"], "ceiling")
            self.assertEqual(parked["bestSnapshots"], [best])

    def test_measured_costs_can_stay_when_only_rounds_are_capped(self):
        path = self.work / "history.json"
        row = {"snapshot": "a", "critic": 1, "craft": 0, "tokens": 90}
        path.write_text(json.dumps([row]))
        result = json.loads(self.returns("trajectory", path, "--max-rounds", "2"))
        self.assertEqual(result["rounds"][0]["tokens"], 90)
        for bad in (dict(row, tokens=0), dict(row, cost=5)):
            path.write_text(json.dumps([bad]))
            self.returns("trajectory", path, "--max-rounds", "2", code=1)

    def test_comparison_output_is_utf8_on_a_windows_code_page(self):
        self.reference.write_text("Step 5 \u2192 6, \u201cquoted\u201d, caf\u00e9", encoding="utf-8")
        pair = Path(self.run_helper().stdout.strip())
        folder = Path(self.returns("start", pair).strip())
        notes = self.work / "notes.md"
        notes.write_text("The \u2192 in caf\u00e9", encoding="utf-8")
        env = {**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}

        def run(*args):
            result = subprocess.run([sys.executable, self.installed / "judge_returns.py", *args],
                                    capture_output=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

        replies = []
        for i in (1, 2):
            files = (pair / f"reader-{i}.json", folder / f"reply-{i}.json")
            self.assertIn("\u2192 6, \u201cquoted\u201d", run("view", *files).decode("utf-8"))
            replies.append(self.work / f"answer-{i}.json")
            replies[-1].write_bytes(run("respond", *files, "--pick", "A", "--notes", notes))
        report = json.loads(run("collect", folder, *replies).decode("utf-8"))
        self.assertEqual(report["reads"][0]["observations"], "The \u2192 in caf\u00e9")

    def test_round_trajectory_keeps_ties_and_stops_after_two_non_improvements(self):
        path = self.work / "history.json"
        rows = [{"snapshot": name, "critic": critic, "craft": craft}
                for name, critic, craft in [("a", 5, None), ("b", 1, 1), ("c", 2, 0),
                                            ("d", 3, 1), ("e", 0, 0)]]

        def evaluate(data):
            path.write_text(json.dumps(data))
            return json.loads(self.returns("trajectory", path))

        result = evaluate(rows)
        self.assertEqual([row["delta"] for row in result["rounds"]], [None, -4, 0, 2, -4])
        self.assertEqual(result["bestSnapshots"], ["b", "c"])
        self.assertEqual(result["stalledAt"], 4)
        self.assertIsNone(evaluate(rows[:3])["stalledAt"])
        reset = evaluate([rows[1], rows[2], rows[4], rows[3]])
        self.assertIsNone(reset["stalledAt"])
        self.assertEqual(reset["bestSnapshots"], ["e"])
        for invalid in ([], [rows[0], rows[0]], [dict(rows[0], critic=True)],
                        [dict(rows[0], craft=-1)], [{"snapshot": "a", "critic": 0}]):
            path.write_text(json.dumps(invalid))
            self.returns("trajectory", path, code=1)
