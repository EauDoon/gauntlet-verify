# Helper scripts

Optional. The protocol in [SKILL.md](SKILL.md) works without them. They need Python 3.9 or later and no packages. Run them from this directory, and set `WORK` to a private folder outside it for your texts and results. Each prints its options with `--help`, stops with an error and no result on bad input, and never overwrites a file.

| Moment | Script | What it does |
|---|---|---|
| Reference step 4, before a judge reads | [judge_packets.py](judge_packets.py) | Writes the pair in both orders, unlabeled, and keeps the key apart |
| Reference step 4, as replies arrive | [judge_returns.py](judge_returns.py) | Issues reply forms, checks each reply without showing its pick, then maps the picks back to the texts |
| Reference steps 5 and 6, after each round | `judge_returns.py trajectory` | Applies the stall rule and the ceiling, and names the best snapshot |
| Verification step 6, after a correction | [recheck_claims.py](recheck_claims.py) | Lists every claim that rests on a changed one, in checking order |

They do not tag tells, decide Done, or label claims. The seats and the drafting session still do that.

## One judge on two texts

```sh
PAIR=$(python3 judge_packets.py --reference "$WORK/reference.md" --attempt "$WORK/draft.md" --property "Clarity of the first step" --out-parent "$WORK")
RETURNS=$(python3 judge_returns.py start "$PAIR")
python3 judge_returns.py view "$PAIR/reader-1.json" "$RETURNS/reply-1.json"
```

Paste what `view` prints into the brief of a fresh context. Do the same with `reader-2.json` and `reply-2.json` for a second fresh context. A judge is one seat read twice, and neither context may see the other. Give a seat the text, never a path: `$PAIR/operator-key.json` says which text is the attempt, and a seat that can list your folders can open it.

Save each answer's reasoning to a notes file in `$RETURNS`, then record it with the pick, `A`, `B` or `unsure`.

```sh
python3 judge_returns.py respond "$PAIR/reader-1.json" "$RETURNS/reply-1.json" --pick A --notes "$RETURNS/notes-1.md" --out "$RETURNS/answer-1.json"
python3 judge_returns.py respond "$PAIR/reader-2.json" "$RETURNS/reply-2.json" --pick B --notes "$RETURNS/notes-2.md" --out "$RETURNS/answer-2.json"
python3 judge_returns.py collect "$RETURNS" "$RETURNS/answer-1.json" "$RETURNS/answer-2.json"
```

The next round has a new draft, so start again from the first command.

For a panel, add `--judges 2` or `--judges 3` to `judge_packets.py`. Each `readers/judge-N/reader-M` folder it writes is one fresh context, so two judges need four. Collect with `judge_returns.py panel --panel-dir`.

## Stall, ceiling, and best snapshot

Keep one row per round in `rounds.json`. Use `null` for `craft` when no judge ran that round.

```json
[
  {"snapshot": "v1", "critic": 5, "craft": null},
  {"snapshot": "v2", "critic": 2, "craft": null},
  {"snapshot": "v3", "critic": 2, "craft": 3},
  {"snapshot": "v4", "critic": 1, "craft": 1}
]
```

```sh
python3 judge_returns.py trajectory "$WORK/rounds.json" --max-rounds 5
```

`stalledAt` is the round where the loop is finished; only judged rounds count toward it. `judgeDue` appears when the latest round is unjudged and the critic's findings have stopped dropping: seat the judge on that draft and put its craft tells in place of the `null`. `bestSnapshots` is the candidate at a stall or the ceiling. A tell stays open until a later verdict drops it, so an unjudged draft keeps the last verdict's tells. On Done, the judged snapshot is the candidate instead.

## Claims to re-verify after a correction

In `claims.json`, map each claim ID to the IDs it rests on.

```json
{
  "q2-fees": [],
  "q3-fees": [],
  "growth": ["q2-fees", "q3-fees"],
  "headline": ["growth"]
}
```

```sh
python3 recheck_claims.py "$WORK/claims.json" --changed q2-fees --stages
```

Give each stage to fresh verifiers after the one before it is settled. If claims rest on each other in a circle, `--diagnose` in place of `--stages` shows which, and exits 2.

Every option, with worked examples, is in the [repository README](https://github.com/EauDoon/gauntlet-verify#reference-mode).
