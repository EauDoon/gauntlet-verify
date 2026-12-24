# Changelog

Dates are DD-MM-YYYY. Upstream dates are the upstream author's local time (UTC+10).

## Unreleased, 24-12-2026

Fewer seats for the same result. On a ten-claim fact check the skill now uses 69% fewer tokens and half the time. On a light rewrite it uses 20% fewer tokens. Blind judges found the results at least as good. [Method, numbers and limits](audits/2026-12-24-speed-and-cost.md).

Changed

- Verification seats one verifier per five claims and keeps each source cluster whole. It was one verifier per cluster, so a draft that cited eight papers seated up to nine.
- Self-checks stay on the draft. The drafting session no longer reads every source before the verifiers do.
- Each verifier gets one complete brief, open questions first, and all start at once. The brief used to take two messages.
- A replacement that a verifier worded and quoted from the source counts as verified when it is pasted unchanged. Other wording goes back to the same verifier. With nothing to send back, there is no second round.
- Where a seat can be messaged again, one critic stays for the whole loop and gets only what changed.
- At light, one round of fixes follows the judge's verdict, then the loop stops and says that no judge saw the last fixes. The judge runs again only when the user asks. `judge_returns.py trajectory` shows `judgeDue` only until that first verdict.
- With no isolated verifier, the drafting session now runs the kill tests as well as the self-checks, and still reports that no independent pass ran.
- The cost column holds measured figures. The old light estimate, 100k to 150k tokens, was less than half of what a run used.
- To make room under 20,000 bytes, some background sentences and three Boundaries rows without their own rule are gone.

Added

- Eval cases B27 to B29 and 14 sentence checks for the new rules. B9, B15, B19, B21 and B25 follow the new wording.
- `recheck_claims.py`: `--changed-file` reads a list of corrected IDs, `--scoped-minutes` needs estimates only for the work in the plan, `--target-times` shows when each target can be checked, and `--explain-deadline` says why a plan misses its deadline. The v1.2.0 ZIP does not have these four options.

Fixed

- `evals/runner.mjs` printed nothing and exited 0 when it was started through a symlinked checkout, so no case was checked. It now runs them.

## v1.2.0, 23-12-2026

Third release. It packages everything since v1.1.0: the helper scripts and setup work, and the review pass below. The attached `gauntlet-verify.zip` now holds the whole skill folder: `SKILL.md`, `helpers.md` and the three scripts. The v1.1.0 ZIP held `SKILL.md` alone.

### 23-12-2026, review pass

Fixed

- Stall rule. At light the judge runs only once the critic's findings stop dropping, and the old rule could count those same flat rounds as a stall and end the loop before any verdict, against eval case B19. Now only judged rounds count at light. `judge_returns.py trajectory` follows the same rule and adds `judgeDue` when the latest draft needs a judge.
- Best snapshot. An unjudged draft counted as having no craft tells, so it could outrank a judged draft with fewer critic findings. A tell now counts as open until a later verdict drops it.
- Routing. "Verify the claims in my notes" did not load the skill on either model in the 04-11-2026 test, although the instructions cover it. The description now says so. [Before and after](audits/2026-12-23-trigger-rerun.md).
- `judge_returns.py` printed comparisons and replies in the console's code page. On Windows that stopped on an arrow or saved a reply that `check` then refused. It now prints UTF-8.
- Error messages name the claim map or the text that could not be read.
- A history with token costs can be checked against a round ceiling alone.
- The review atlas sent a failed judgment back to "Set reference". The reference stays fixed, so it now returns to the critic. The explainer page no longer says a parked snapshot ships.

Added

- `helpers.md`, a short guide beside the scripts. `SKILL.md` named only `judge_packets.py`, so an installed copy never mentioned the reply, trajectory or recheck scripts. A test runs its command blocks.
- A warning to paste a judge's text into its brief instead of giving it a path, because a subagent that can list the folder can open the answer key.
- A CI job on Python 3.9, the oldest version the README promises.

Removed

- "If no shipped artifact is named, ask" from the description. Gate 1 already says it.

### 07-12-2026 to 23-12-2026, helper scripts and setup

- `judge_packets.py` and `judge_returns.py`: blind text pairs, two or three judge panels, reply checks that hide the picks, pinned sessions and inboxes, revision rounds, source recovery, and the round trajectory with its ceilings.
- `recheck_claims.py`: every claim that rests on a corrected one, in checking order, with cycles, targets, verifier limits, and time estimates.
- A setup prompt in the README Quick start.

## v1.1.0, 26-11-2026

Second release. It packages everything since v1.0.0: the run log for both modes, the 03-11-2026 judge, loop, and verifier rules, the medium formation (04-11-2026 entry below), and this launch pass. The skill is attached as `gauntlet-verify.zip` for the Claude apps.

Added

- A 3D explainer page in `docs/` and an SVG banner.

Changed

- The Boundaries table names [cold-read](https://github.com/EauDoon/cold-read) as an example of the rubric review at ship, and the README gains a companion skill line. Instructions went from 19,874 to 19,933 bytes.
- The 04-11-2026 live eval record, the run log line for that day's verification smoke test, and the README rows that cite it now describe the test subject and the neighbor skills by role. No result, count, or finding changed. The log line was reworded in place: a privacy edit, and the one exception to the append-only rule.
- The pull request template lists the checks this repository runs.
- The README, the banner, the explainer page and its share image call this an LLM skill, not a Claude skill, and the Quick start names Claude Code and the Claude apps as one runtime among several, with a line for any other agent.

Removed

- Four 23-09-2026 baseline audit notes that recorded no finding.

## 04-11-2026, medium formation

Added

- A medium formation between light and full. Reference mode: the drafting session, one isolated critic, and one judge every round, calibrated before round one. Verification mode: one isolated verifier per claim cluster, at most three, merging the smallest clusters. It is unmeasured, so its ceiling is written in rounds until three runs are logged.
- Eval cases B25, B26, and T20, each pinned by mutations.

Changed

- The stakes test still decides between light and the rest. Who the result reaches decides between medium and full: medium when only the user acts on it, full when it is published or sent to another party. Private decisions that passed the stakes test, which ran full before, now run medium unless the user says full.
- A verification request with no formation named still runs light; the user can now name medium as well as full.
- To keep the instructions under 20,000 bytes, the rubric rationale is shorter (the README keeps the full version), the `ultracode` note moved to the README Quick start, and the verification protocol points to the Formations table instead of restating it. No rule was removed. Instructions went from 19,900 to 19,874 bytes.

## v1.0.0, 18-09-2026

First release. It packages every 18-09-2026 change below, with the skill attached as `gauntlet-verify.zip` for the Claude apps.

### Divergence from upstream

This fork rebuilds [robonuggets/gauntlet-loop](https://github.com/robonuggets/gauntlet-loop) (commit `9b1975a`) for day-to-day use. The full Added, Changed, Removed, and Kept list is in the 18-09-2026 "fork rewrite" entry below; the short version:

Added

- Verification mode for high-stakes research; isolated verifiers run kill tests on every load-bearing claim.
- Formations (light by default, full on stakes) with a ceiling written before any seat runs.
- Gates that keep reference mode from running without a named reference, a bar that cannot be written as criteria, an unfinished build, and the intent to keep pressing.
- An unattended brake: the ceiling parks the loop and ships nothing on its own.
- An assembler rule: assembly is mechanical; anything it would patch goes back to the owning builder.
- A run log, one line per run, so estimates become measurements.
- Evals, a structural check script with CI, a new banner, and this changelog.

Changed

- Judge question from "which is better" to "which is the attempt, and what gave it away", with every tell tagged craft or identity.
- Always write a ceiling in rounds or tokens before any agent runs.
- Decomposition is explicit: one builder per area that fails independently, against a slot contract.
- Critic returns ranked findings, each mapped to one area and one edit; separate blind judges run the comparison (2 to 3 at full formation, across model families where possible).
- Stop when only identity tells remain, the stalled delta holds, the user calls it, or the ceiling parks the loop.

Removed

- The paste-ready prompt template and the 120 to 180 word length rule.
- The 2 or 3 candidate bars flow and the bars-by-goal-type table.
- The two filled examples.
- The measurable-half rule and the live progress page line.
- Upstream's trigger phrases and any-goal scope; the description now triggers on a missed named bar or on high-stakes research.

Kept

- The named and fetchable bar, the harsh isolated critic, the blind comparison, no fixed round count, the Matt Shumer credit, and CC BY 4.0.

## 18-09-2026, banner redesigned

- New banner in a cyan, translucent glass style: frosted glass panels with rim light over glowing cyan shapes. It ships as `assets/banner.jpg` (159 KB) in place of `banner.png`, and its source stays in `assets/src/banner.html`.

## 18-09-2026, skill renamed

- The skill is now `gauntlet-verify`, matching the repo: the folder is `.claude/skills/gauntlet-verify` and the command is `/gauntlet-verify`. It installs beside upstream's `gauntlet-loop` instead of replacing it. Anyone who installed this fork as `gauntlet-loop` should delete that folder and copy the new one.

## 18-09-2026, fork rewrite

The skill now runs the loop in session, instead of writing a paste-ready prompt and offering to run it. These changes were developed and first measured in a private copy from 08-08-2026 and are published here for the first time. Compared with [robonuggets/gauntlet-loop](https://github.com/robonuggets/gauntlet-loop) at `9b1975a`:

Added

- Verification mode. Isolated verifiers run kill tests on load-bearing claims: search for the contradiction, trace to primary, recompute, re-fetch live figures, check dates, then label verified, reported, or unverified. It fires unprompted when being wrong costs money or reputation, or the result feeds a public statement or a decision someone will act on. Kills and survivals are asymmetric: one sourced kill stands, and survival needs every test run.
- Formations. Light by default, full on the stakes test, escalation always announced. Cost anchors: light estimated at 100k to 150k tokens; full measured once in reference mode at about 325k subagent tokens per round.
- Gates. Reference mode needs a named reference the build does not match today, a bar that cannot be written as criteria, an unfinished build, and the intent to keep pressing.
- An unattended brake. Unattended loops park at the ceiling and ship nothing on their own.
- An assembler rule. Assembly is mechanical; anything the assembler would patch goes back to the owning builder.
- A run log. One line per run, so estimates become measurements.
- Evals, a structural check script with CI, a new banner, and this changelog.

Changed

- Judge question. "Which one is better" became "which one is the attempt, and what gave it away", with every tell tagged craft or identity. The first invites diplomacy, and against a famous reference a bare pick measures recognition, not quality.
- Ceiling. Upstream added a budget line only when the user named one. Now a ceiling in rounds or tokens is always written before any agent runs, and reaching it parks the loop.
- Decomposition. Upstream left decomposition to the agent. Now the build splits by areas that fail independently, against a slot contract.
- Critic and judges. Upstream's single critic ran the blind comparison and named the single biggest gap. Now the critic returns ranked findings, each mapped to one area and one edit, and separate blind judges run the comparison (2 to 3 at full formation, across model families where possible).
- Stop conditions. Upstream stopped when ours won the blind comparison or the user stopped; the stalled delta and the ceiling are added.

Removed

- The paste-ready prompt template and the 120 to 180 word length rule.
- The 2 or 3 candidate bars flow and the bars-by-goal-type table.
- The two filled examples.
- The measurable-half rule (name a number beside the reference).
- The live progress page line.
- Upstream's trigger phrases ("gauntlet loop", "gauntlet this", "make a gauntlet prompt", "loop until it beats X") and its any-goal scope. The description now triggers on a missed named bar or on high-stakes research.

Kept

- The named and fetchable bar, the harsh isolated critic, the blind comparison, no fixed round count, the Matt Shumer credit, and CC BY 4.0.

## 06-08-2026, upstream

Credit Matt Shumer for the gauntlet loop technique.

## 05-08-2026, upstream

Gauntlet Loop skill: turns any goal into a bar-driven builder and critic loop prompt.
