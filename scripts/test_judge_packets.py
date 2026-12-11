"""Exercise the text comparison helper from an installed skill directory."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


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

    def run_helper(self, prop="Clarity of the instruction"):
        return subprocess.run(
            [sys.executable, self.installed / "judge_packets.py", "--reference", self.reference,
             "--attempt", self.attempt, "--property", prop, "--out-parent", self.output],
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

    def test_unusable_inputs_leave_no_packet_set(self):
        for data in (self.reference.read_bytes(), b" ", b"\xff"):
            with self.subTest(data=data):
                self.attempt.write_bytes(data)
                result = self.run_helper()
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertEqual(list(self.output.iterdir()), [])
