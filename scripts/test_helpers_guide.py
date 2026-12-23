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
SHIM = 'set -euo pipefail\npython3() { "$PYTHON" "$@"; }\n'


class HelpersGuideTest(unittest.TestCase):
    def test_the_skill_links_the_guide_and_the_guide_links_every_helper(self):
        self.assertIn("(helpers.md)", (SKILL / "SKILL.md").read_text(encoding="utf-8"))
        for path in SKILL.glob("*.py"):
            self.assertIn(f"({path.name})", GUIDE)

    @unittest.skipUnless(shutil.which("bash"), "the guide uses shell variables")
    def test_every_command_block_runs_in_its_own_shell(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        skill = shutil.copytree(SKILL, Path(temp.name) / "installed")
        shipped = sorted(p.name for p in skill.iterdir())
        work = Path(temp.name) / "work"
        work.mkdir()
        (work / "reference.md").write_text("Open the box first.\n", encoding="utf-8")
        (work / "draft.md").write_text("The box may be opened.\n", encoding="utf-8")
        rounds, claims = re.findall(r"^```json\n(.*?)^```", GUIDE, re.M | re.S)
        (work / "rounds.json").write_text(rounds, encoding="utf-8")
        (work / "claims.json").write_text(claims, encoding="utf-8")
        blocks = re.findall(r"^```sh\n(.*?)^```", GUIDE, re.M | re.S)
        self.assertEqual(len(blocks), 9)
        (start, view, collect, start_panel, view_seat, record_seat, collect_panel,
         trajectory, recheck) = blocks

        def run(script, **variables):
            env = {"PYTHON": sys.executable, "PATH": "/usr/bin:/bin", "WORK": str(work),
                   "PYTHONDONTWRITEBYTECODE": "1", **variables}
            result = subprocess.run(["bash", "-c", SHIM + script], cwd=skill, env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

        def check_brief(brief):
            # A seat's brief must hold both texts and no path.
            self.assertIn("Open the box first.", brief)
            self.assertIn("The box may be opened.", brief)
            self.assertNotIn(str(work), brief)

        # Twice, because the loop judges more than one round.
        for _ in range(2):
            pair, returns = run(start).splitlines()
            paths = {"PAIR": pair, "RETURNS": returns}
            check_brief(run(view, **paths))
            for number in (1, 2):
                Path(returns, f"notes-{number}.md").write_text("a tell", encoding="utf-8")
            report = json.loads(run(collect, **paths))
            self.assertEqual(report["orderCheck"]["pattern"], "same-source")

        panel = run(start_panel).strip()
        for judge in "12":
            for reader in "12":
                seat = {"PANEL": panel, "N": judge, "M": reader}
                check_brief(run(view_seat, **seat))
                Path(panel, "operator", f"notes-{judge}-{reader}.md").write_text("a tell", encoding="utf-8")
                run(record_seat, **seat)
        self.assertEqual(len(json.loads(run(collect_panel, PANEL=panel))["judges"]), 2)

        history = json.loads(run(trajectory))
        self.assertIsNone(history["stalledAt"])
        self.assertEqual(history["bestSnapshots"], ["v4"])
        self.assertEqual(json.loads(run(recheck))["stages"], [["q2-fees"], ["growth"], ["headline"]])
        # The answer key must not land beside the skill a judge may load.
        self.assertEqual(sorted(p.name for p in skill.iterdir()), shipped)


if __name__ == "__main__":
    unittest.main()
