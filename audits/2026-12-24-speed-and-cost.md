# Speed and cost, 24-12-2026

Repository: EauDoon/gauntlet-verify
Compared: `SKILL.md` at commit 3857c36 (old) and the version this file ships with (new)
Question: can the skill run faster and cheaper with a result at least as good?

## Tasks

| Task | Mode and formation | Input | Built-in test |
|---|---|---|---|
| Fact check | Verification, full | A public thread draft with ten claims from research papers | Five planted errors, and a sheet of the true figures read from the papers |
| Rewrite | Reference, light | The opening of this repository's README, to match the opening of uv's README | None; judges compare the results |

## Method

- Each run was one drafting session that read `SKILL.md` and followed it, plus the critics, judges or verifiers it asked for. All were fresh contexts on Claude Opus 5.6 at medium effort.
- A small script passed briefs and replies between them and stamped the times.
- Tokens are the harness's own count. They include about 73k tokens that every fresh context spends before it does any work.
- Fresh judges on high effort then compared one old and one new result. They saw the task, the inputs and the two results, marked A and B, and nothing that said which skill made which. Every pair was judged twice, with A and B swapped.

## Results

| Task | Skill | Tokens | Tool calls | Seconds | Seats besides the drafting session |
|---|---|---|---|---|---|
| Fact check | Old | 963k | 195 | 354 | 9 |
| Fact check | Old | 929k | Not recorded | Not valid | 9 |
| Fact check | New | 294k | 57 | 172 | 2 |
| Fact check | New | 288k | 54 | 176 | 2 |
| Rewrite | Old | 603k | 39 | 214 | 6 |
| Rewrite | Old | 407k | Not recorded | Not valid | 3 |
| Rewrite | Old | 380k | 27 | 210 | 3 |
| Rewrite | New | 370k | 26 | 200 | 3 |
| Rewrite | New | 370k | 24 | 203 | 3 |

Two old runs have no valid time, because too many agents shared the machine and they waited in a queue.

On averages, the fact check used 69% fewer tokens and half the time. The rewrite used 20% fewer tokens and 5% less time. The rewrite saving is small: the cheapest old run cost only 3% more than a new one.

| Task | Blind verdicts | New, average of 50 | Old, average of 50 |
|---|---|---|---|
| Fact check, 2 pairs | 4 of 4 no real difference | 45.0 | 45.3 |
| Rewrite, 3 pairs | 4 new better, 2 no real difference, 0 old better | 40.3 | 38.5 |

All fact check runs, old and new, corrected all five planted errors.

## What was wasted

1. **One verifier per source.** Eight papers meant seven to nine verifiers for ten claims. Most of the bill was contexts starting up.
2. **Reading every source twice.** The drafting session opened the papers before it seated the verifiers, whose reading is the one that counts.
3. **Sending a brief in two messages.** The open questions went first and the claims after a reply, which doubled the waiting.
4. **Checking finished corrections again.** A second round sent new verifiers to confirm wording that the first verifiers had already written and quoted from the source.
5. **A last verdict with no fix after it.** In one old rewrite, a second judge took two more contexts and nothing in the text changed afterwards. In the other two, the only verdict came last and its findings stayed open.

## What was tried and dropped

- Copy 1 seated the judge in round two and again at the end. One rewrite cost 537k tokens, more than the average old run, so it was not judged.
- Copy 2 seated the judge in round two only. It was cheaper (366k and 379k tokens) and faster (128 and 178 seconds), but all four blind verdicts preferred the old skill, with 41, 41, 40 and 40 points against 37, 37, 34 and 33. The probable reason is that the judge read a draft the critic had not finished with, so large edits came late.
- Copy 3 is the version that ships. The judge waits for the critic again, and one round of fixes follows its verdict.

The verification rules are the same in all three copies, so both new fact check runs count.

## Second check, tested later the same day

The new skill trusts a correction that a verifier worded and quoted from the source, so a fact check can end after one round. A fresh verifier for every changed claim was put back and measured on the same fact check, in two forms.

| Second check | Tokens | Tool calls | Seconds | Claims it reworded |
|---|---|---|---|---|
| Every kill test | 504k | 145 | 401 | 5 |
| Every kill test | 454k | 90 | 338 | 3 |
| No repeat of the contradiction search | 466k | 106 | 338 | 2 |
| No repeat of the contradiction search | 474k | 97 | 370 | 2 |

- **Cost.** On average it used 474k tokens and 362 seconds, against 291k and 174 without it. That is still half the tokens of the old skill, but no faster.
- **What it caught.** Loose or too broad sentences, and no wrong figure. In all four runs a first verifier had worded one correction as 55% "at best" or "at most". That is the best overall accuracy, and one text type reached 57%. The fresh verifier fixed it each time.
- **Blind verdicts.** The two results with every kill test were compared with old results, each pair twice: 1 new better, 2 no real difference, 1 old better, with 41.5 points on average against 42.0. The other form was not judged.

It was left out, because the blind verdicts show no gain for the added cost.

## Limits

- Two tasks, two new runs each, one model family. This shows direction, not a rate.
- The new verification rule trusts a verifier's wording when it comes with a quote and is pasted unchanged. A misquote or a loose sentence in that wording is no longer caught. One of the two new results shipped the loose "55% at best". Where every sentence must be exact, ask for a second round with a fresh verifier.
- Judges inside the rewrite runs recognized uv, so their picks were weak evidence. The skill reads their craft tells, not their picks.
- Medium formation now follows the same five claims rule. It was not run.
- After the last run, the cost column was filled in and two sentences about the light judge were reworded to agree with each other.
