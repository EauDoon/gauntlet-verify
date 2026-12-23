"""The guide that ships beside the helpers must name them all and run as written."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / ".claude/skills/gauntlet-verify"
GUIDE = (SKILL / "helpers.md").read_text(encoding="utf-8")


class HelpersGuideTest(unittest.TestCase):
    def test_the_skill_links_the_guide_and_the_guide_links_every_helper(self):
        self.assertIn("(helpers.md)", (SKILL / "SKILL.md").read_text(encoding="utf-8"))
        for path in SKILL.glob("*.py"):
            self.assertIn(f"({path.name})", GUIDE)

    @unittest.skipUnless(shutil.which("bash"), "the guide uses shell variables")
    def test_every_command_runs_in_order(self):
        with tempfile.TemporaryDirectory() as temp:
            skill = shutil.copytree(SKILL, Path(temp) / "installed")
            shipped = sorted(p.name for p in skill.iterdir())
            work = Path(temp) / "work"
            work.mkdir()
            (work / "reference.md").write_text("Open the box first.\n", encoding="utf-8")
            (work / "draft.md").write_text("The box may be opened.\n", encoding="utf-8")
            rounds, claims = re.findall(r"^```json\n(.*?)^```", GUIDE, re.M | re.S)
            (work / "rounds.json").write_text(rounds, encoding="utf-8")
            (work / "claims.json").write_text(claims, encoding="utf-8")
            prepare, collect, trajectory, recheck = re.findall(r"^```sh\n(.*?)^```", GUIDE, re.M | re.S)
            notes = 'for i in 1 2; do echo "a tell" > "$RETURNS/notes-$i.md"; done\n'
            shim = 'set -euo pipefail\npython3() { "$PYTHON" "$@"; }\n'

            def run(script):
                result = subprocess.run(["bash", "-c", shim + script], cwd=skill, capture_output=True, text=True,
                                        env={"PYTHON": sys.executable, "PATH": "/usr/bin:/bin", "WORK": str(work),
                                             "PYTHONDONTWRITEBYTECODE": "1"})
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout

            # Twice, because the loop judges more than one round.
            for _ in range(2):
                brief, report = run(prepare + notes + "echo ==\n" + collect).split("==\n")
                # The brief a seat receives must hold both texts and no path.
                self.assertIn("Open the box first.", brief)
                self.assertIn("The box may be opened.", brief)
                self.assertNotIn("judge-pair-", brief)
                self.assertEqual(json.loads(report)["orderCheck"]["pattern"], "same-source")
            # The answer key must not land beside the skill a judge may load.
            self.assertEqual(sorted(p.name for p in skill.iterdir()), shipped)
            history = json.loads(run(trajectory))
            self.assertIsNone(history["stalledAt"])
            self.assertEqual(history["bestSnapshots"], ["v4"])
            self.assertEqual(json.loads(run(recheck))["stages"], [["q2-fees"], ["growth"], ["headline"]])


if __name__ == "__main__":
    unittest.main()
