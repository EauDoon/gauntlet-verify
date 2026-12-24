<div align="center">

<img src="assets/banner.svg" alt="gauntlet-verify, an LLM skill: build to a shipped bar, and verify claims with agents that never saw your reasoning. One beam runs a gauntlet of rings into a glass prism and splits into verified, reported and unverified rays." width="100%">

<h1>gauntlet-verify</h1>

<p><b>An LLM skill for work that cannot afford to be mediocre or wrong.</b></p>

<p>
<a href="https://github.com/EauDoon/gauntlet-verify/actions"><img src="https://img.shields.io/github/actions/workflow/status/EauDoon/gauntlet-verify/check.yml?branch=main" alt="build"></a>
<a href="https://github.com/EauDoon/gauntlet-verify/blob/main/LICENSE"><img src="https://img.shields.io/github/license/EauDoon/gauntlet-verify" alt="license"></a>
<a href="https://github.com/EauDoon/gauntlet-verify"><img src="https://img.shields.io/github/last-commit/EauDoon/gauntlet-verify" alt="last commit"></a>
</p>

<p>
<a href="https://eaudoon.github.io/gauntlet-verify/">3D&nbsp;explainer</a> ·
<a href="#quick-start">Quick&nbsp;start</a> ·
<a href="#offline-review-atlas">Review&nbsp;atlas</a> ·
<a href="#how-it-decides">How&nbsp;it&nbsp;decides</a> ·
<a href="#three-formations">Formations</a> ·
<a href="#reference-mode">Reference&nbsp;mode</a> ·
<a href="#verification-mode">Verification&nbsp;mode</a> ·
<a href="#tested-on-04-11-2026">Test&nbsp;results</a> ·
<a href="#evidence-behind-the-rules">Evidence</a>
</p>

</div>

## Quick start

Paste this prompt into the AI assistant where you want to use the skill.

```text
Set up Gauntlet Verify from https://github.com/EauDoon/gauntlet-verify.
Read .claude/skills/gauntlet-verify/SKILL.md as source material. If you
can't read it, ask me for the file. Skip repo commands and examples
during setup.

Inspect your workspace for supported skill formats and save locations,
fresh reviewer sessions, source access, and a lasting place for the log.
Adapt the skill instructions to the capabilities of your LLM host.

Save these rules in the skill. Put a short version in the description or
trigger field your workspace uses to select skills for incoming requests.
If automatic selection is unavailable, tell me I must invoke the skill
by name and show me how.

- For "run a gauntlet", choose the mode that fits the work. Use reference
  mode when an unfinished draft needs repeated comparison with a published
  example. Identify the draft, the example it falls short of, and the one
  quality to match. Ask for any missing piece. Use a checklist if it
  already captures what good looks like.
- Use verification mode when several factual or technical claims need
  outside evidence and an error could affect money, reputation, a public
  statement or a decision. Check them after research and before use. If
  I ask to verify several such claims, check them even at lower stakes.
  Use light review for that request unless I choose another level.
- Skip routine copy edits, quick lookups and one-off drafts. For final
  sign-off on a finished deliverable, use Cold Read. If both apply, verify
  claims first. Reuse source links in the final review. Keep its readers
  blind to earlier findings and let them complete their own checks.

Apply these rules only when handling a request. Keep existing approvals for
external actions and do not schedule background runs.

Keep both modes, blind judging in both orders, the six claim checks,
evidence labels, and the run log. Keep the spending limit and stop rules.
Only I can authorize a higher limit. Park unattended work for my decision.
Without isolated reviewers, offer a self-check and say independent review
did not run. Identify any other checks your tools cannot complete.

Ask only for missing decisions, such as where to save it if the location
is unclear. Save the adapted skill and check that you can read it back.
Report the exact location and any limits. If you cannot save it, return
the adapted instructions labeled as an unsaved draft.
```

Once it is ready, bring it one of these jobs.

| When you have… | Try asking… |
|---|---|
| An unfinished pricing page and a published page you admire | “Compare our pricing page with Linear’s. Focus on how easily a buyer can choose a plan.” |
| A board memo whose conclusion depends on several figures | “Check the claims behind the revenue forecast. Show me which figures have enough evidence to use.” |

The full instructions are in the [skill file](.claude/skills/gauntlet-verify/SKILL.md). On the supported LLM app, you can also upload the [release ZIP](https://github.com/EauDoon/gauntlet-verify/releases/latest/download/gauntlet-verify.zip) under **Customize > Skills** with code execution enabled. If you also have the upstream Gauntlet Loop installed, enable one at a time.

## How it decides

**Reference mode** helps while you are still making something. Give it a specific example and one quality you want to match. **Verification mode** checks the claims that could change a decision. For a final review of a finished document against written criteria, use [Cold Read](https://github.com/EauDoon/cold-read).

## Three formations

Light is the default. When a mistake would matter, medium covers a decision only you will act on. Full covers work that will reach a board, client or other audience. You can choose the level yourself.

```mermaid
flowchart LR
    S{{"Stakes test<br/>passes?"}} -->|no| L["Light"]
    S -->|yes| W{{"Does the result reach<br/>other people?"}}
    W -->|no| M["Medium"]
    W -->|yes| F["Full"]
```

Before reviewers start, the assistant records a limit in rounds or tokens. It tells you when the level rises, stops before exceeding the limit, and needs your decision to resume with a new limit. An unattended run leaves its result for you to release.

## Reference mode

A fresh reviewer compares your work with the reference and names the gaps an edit could fix. Blind judges see the pair in both orders. They distinguish differences in craft, such as a confusing price comparison, from clues such as a familiar brand. Each round saves a version. If progress stalls or the budget runs out, you get the best version so far and the gaps still open.

For two UTF-8 texts, use the Python helpers in the [source skill directory](.claude/skills/gauntlet-verify/). The [short guide](.claude/skills/gauntlet-verify/helpers.md) beside them covers the usual path. The options are below. The release ZIP includes them from v1.2.0; earlier ZIPs hold the skill instructions only. Run these commands from the source skill directory with Python 3.9 or later.

```sh
PROPERTY="Clarity of the first instruction"
python3 judge_packets.py --reference reference.md --attempt draft.md \
  --property "$PROPERTY" --out-parent .
```

The helper skips creating packets when the texts are identical after ignoring a leading UTF-8 byte order mark and treating CRLF, CR and LF as the same line break. Indentation, extra lines and wording still count. For distinct texts it keeps the original bytes and hashes.

Supply each option once. To change a saved command, replace the old value. A repeated option exits 1 before writing any packets, even when the values match. On success the command prints a new directory. The two reader packets contain the same texts in opposite order. Keep `operator-key.json` for yourself. It maps each pick to the attempt and records the exact input hashes. Check the texts and property for identifying details before handoff. For a full panel, [prepare all judges at once](#prepare-a-panel) instead of repeating the single-judge steps.

Set `PAIR` to that directory. Before handing out the packets, check both files and the comparison property against the saved pair. This keeps a review of tone separate from a review of clarity on the same texts.

```sh
RETURNS=$(python3 judge_returns.py start "$PAIR" --reference reference.md --attempt draft.md \
  --property "$PROPERTY")
```

If either file changed or the property differs, the command exits 1 without creating a session. Choose the right pair or prepare a new one before handoff. On both `start` and `collect`, `--property` checks the exact wording, including case and spacing. You can omit it or use it alone when the original files are unavailable.

Use each field name only once per JSON object. If a reply, saved session, roster or round history repeats a field, `judge_returns.py` stops without choosing a value. Confirm the intended reading and keep just that entry before retrying.

Use a fresh context for each reader. Give each reader only their numbered packet and matching `reply-1.json` or `reply-2.json` from `$RETURNS`. Ask them to enter `A`, `B` or `unsure` under `pick` and write their reasoning, including quoted tells, under `observations`. Keep the session and operator files with the coordinator. If a reader shares your filesystem, as a subagent does, paste the output of `view` into its brief instead of giving it a path, and choose an `--out-parent` outside the skill directory. The key sits close to each reader's files.

To prepare separate folders or replace a lost blank form after a reply arrives, use the original session.

```sh
HANDOFF=$(python3 judge_returns.py handoff "$RETURNS" --reference reference.md --attempt draft.md \
  --property "$PROPERTY")
```

Each run creates a new directory inside `$RETURNS`. Give each reader only their own subdirectory, `$HANDOFF/reader-1` or `$HANDOFF/reader-2`. Each contains the exact packet and a fresh blank form. The helper rebuilds the forms from the saved session even if an earlier form was filled in or removed. Keep any replies already received and check or collect them against the same `$RETURNS`. Running `start` again would give the new forms a different session ID.

If one reply has arrived and the other reader needs replacement files, supply the reply you kept. This creates only the missing reader's subdirectory. Use the session ID you saved when you issued the forms.

```sh
HANDOFF=$(python3 judge_returns.py handoff "$RETURNS" --expect-session "$SESSION_ID" \
  --received first-return.json --reference reference.md --attempt draft.md --property "$PROPERTY")
```

The helper finds the matching packet from the validated reply, so renaming the file is fine. It only counts replies you supply. An invalid reply, a duplicate or both completed replies stop the command before it creates a folder. Keep the original reply for collection with the replacement.

Before judging, readers with the helper can check the packet against the blank form and read the comparison without editing either file.

```sh
python3 judge_returns.py view reader-1.json reply-1.json
```

This prints only the property, instructions and texts A and B. Keep the packet exactly as received. Reformatting the JSON changes its hash. If the files do not match, ask the coordinator for the original pair of files. The `respond` command checks them again.

Save observations in a UTF-8 file, choose `A`, `B` or `unsure`, and run the following command with the received files. Supply `--pick` and `--notes` exactly once each. Both the helper and manual returns require a nonblank observation, including for `unsure`. Return the saved file to the coordinator.

```sh
python3 judge_returns.py respond reader-1.json reply-1.json --pick A --notes notes.md --out first-return.json
```

Use `--out` with a new filename. The helper checks the inputs first, then saves the complete reply without replacing any existing file. Choose another name for a revision. The destination filesystem must support hard links. Omit `--out` to print the JSON as before. Shell redirection can empty an earlier reply even when the command fails.

If you restart a review with the same packets, the old and new blank forms match the same texts. As coordinator, get the ID from the session you intend to collect and give that ID to both readers with the new forms.

```sh
python3 judge_returns.py session-id "$RETURNS" \
  --reference reference.md --attempt draft.md --property "$PROPERTY"
```

Readers can set `SESSION_ID` to the value the coordinator supplied and check it both times. Copying the value from a saved form would miss an old session.

```sh
python3 judge_returns.py view reader-1.json reply-1.json --expect-session "$SESSION_ID"
python3 judge_returns.py respond reader-1.json reply-1.json --expect-session "$SESSION_ID" \
  --pick A --notes notes.md --out replacement-return.json
```

A different ID stops the command before it prints the comparison or reply. Ask for the current blank form. Without `--expect-session`, the reader checks only the packet and form. Starting another session leaves earlier sessions available for separate reviews.

As coordinator, save the ID when you issue the forms. Add `--expect-session "$SESSION_ID"` to `handoff`, `check` or `collect` to catch a restored folder from an earlier run of the same comparison. A mismatched ID stops the command before it creates a handoff or prints a report. Use the ID saved at issue time, since asking the restored folder for its own ID would also accept the earlier run.

Check a reply as soon as it arrives, even if the other reader is still working.

```sh
python3 judge_returns.py check "$RETURNS" first-return.json \
  --reference reference.md --attempt draft.md --property "$PROPERTY"
```

The result lists only the `received` and `missing` packet names. It reveals no picks, observations or source assignments. A stale session, incomplete reply or changed input exits 1 with no report. The check is read-only and counts only the files you pass, so include both replies together to check for duplicates.

If a reply might be corrected between checking and collection, add `--pin-inbox` to `check` and save its `inboxId`. Supply `--expect-inbox "$INBOX_ID"` on `check`, `handoff` or `collect` to require the same readings. A one-reply ID works with `handoff --received` for that reply. Check both files together for a new ID before collecting. A changed pick or observation stops the command. Renaming or reordering files and reformatting the JSON leave the ID unchanged.

When the other reply arrives, keep the earlier file in place and add the new file with `--add-reply`. Use the ID you saved when checking the first reply.

```sh
python3 judge_returns.py check "$RETURNS" first-return.json \
  --expect-inbox "$INBOX_ID" --add-reply second-return.json
```

The command checks the earlier reading against the saved ID and returns a new `inboxId` for both replies without showing either pick. Keep that new ID for `collect --expect-inbox`. Either reader can reply first. A changed earlier reading or two replies for the same packet stop the update.

If a file fails, `check` and `collect` count replies from 1 in the order you supplied them. `handoff` counts `--received` arguments the same way. In a grouped panel, `--judge 2 reply 1` means the first reply after the second session. A duplicate names both positions so you can resolve it without opening the replies.

Once both arrive, use `collect` to see the picks and check that the judges read the files you are about to revise.

```sh
python3 judge_returns.py collect "$RETURNS" first-return.json second-return.json \
  --reference reference.md --attempt draft.md --property "$PROPERTY"
```

Supply both paths to check the exact bytes, including line endings. If either text changed, the command exits 1 without printing picks. Restore the reviewed versions or prepare a new pair for the revised texts. To read a past result using only its saved packets, key, session and replies, omit both paths.

If you need the original files after editing or losing a draft, use the session ID you retained when you issued the forms. Choose an existing private directory for the output.

```sh
RESTORED=$(python3 judge_returns.py recover-sources "$RETURNS" \
  --expect-session "$SESSION_ID" --property "$PROPERTY" --out-parent .)
```

Check for success before using the new folder. It contains `reference.txt` and `attempt.txt` with the original UTF-8 bytes, including any marker and line endings. You can pass those paths to `collect` to revisit the earlier comparison. Current working files stay untouched. The operator needs both original packets, the key and the saved session. Keep the folder private because the filenames reveal the source roles.

For a new round with a revised draft, keep both Python helpers together. Reuse the reference bytes and comparison property from the pinned session.

```sh
NEXT=$(python3 judge_returns.py revise "$RETURNS" --expect-session "$SESSION_ID" \
  --attempt revised.md --out-parent .)
```

Check for success and use `session-id` and `handoff` with `"$NEXT"` for fresh readers. The old session stays available. The new packets compare only the original reference and revised draft. A draft identical to either earlier text, apart from a UTF-8 marker or line endings, stops setup. Use `judge_packets.py` for a different reference, property or multi-judge panel.

The two completed files can arrive in either order. The report maps each pick back to the original text and preserves both observations. Read `orderCheck` alongside those observations.

- `same-position` names the position picked twice. Two A picks select different texts because the order reverses.
- `same-source` names the text picked in both orders, either `attempt` or `reference`.
- `inconclusive` means at least one pick was `unsure`.

These patterns alone cannot establish bias or decide a pass. Use the judges' craft and identity tells to decide the next round. Starting another return session creates fresh forms, including for a packet pair prepared with an earlier version.

#### Prepare a panel

Use `--judges 2` or `--judges 3` with both Python helpers in the same directory. This creates a separate packet pair and return session per judge, checks them against the same texts and property, and prepares both reading orders. It prints the new panel directory on success.

```sh
PROPERTY="Clarity of the first instruction"
PANEL=$(python3 judge_packets.py --reference reference.md --attempt draft.md \
  --property "$PROPERTY" --out-parent . --judges 2)
```

Check that the command succeeded before sharing any files. Inspect the texts and property for identifying details. Give each fresh context **only its own reader folder**, for example `$PANEL/readers/judge-1/reader-2`. It contains one packet and its blank reply form. A two-judge panel needs four contexts. A three-judge panel needs six. You choose and contact the readers.

Keep `$PANEL/operator` private. Save a separate copy of `$PANEL/operator/sessions.json` when issuing the forms. It maps each judge to the session ID you can give that judge's readers. Use the following session paths for the collection commands below.

```sh
RETURNS_1="$PANEL/operator/judge-1/returns"
RETURNS_2="$PANEL/operator/judge-2/returns"
```

For three judges, add `RETURNS_3="$PANEL/operator/judge-3/returns"` and supply all three sessions. Running setup again creates a fresh panel with new IDs. To resend a lost folder for the current round, use `panel-handoff` with the original sessions.

If the working files are lost, recover both texts from the panel and the separate roster saved when you issued it.

```sh
RECOVERED=$(python3 judge_returns.py panel-recover --panel-dir "$PANEL" \
  --expect-roster saved-sessions.json --property "$PROPERTY" --out-parent .)
```

The helper checks every judge against the roster and the shared comparison before creating a new private directory. It restores the original bytes in `reference.txt` and `attempt.txt`, including line endings. Omit `--property` if you only need the judges to agree on the wording. A stale roster or inconsistent packet stops recovery before either file is written.

For a revised draft, use the saved panel and the separate roster from the earlier round. This works even when the original working files are gone.

```sh
NEXT_PANEL=$(python3 judge_returns.py panel-revise --panel-dir "$PANEL" \
  --expect-roster saved-sessions.json --attempt revised.md --out-parent .)
```

The command checks every earlier session and reuses the reference bytes, comparison property and number of judges. Add `--property "$PROPERTY"` to check the wording before starting. A stale roster or a draft matching the prior attempt or reference apart from line endings or a UTF-8 marker stops setup.

After success, retain a separate copy of `$NEXT_PANEL/operator/sessions.json` under a new name. Issue only the new reader folders to fresh contexts. Use the new roster and panel for collection. The earlier round keeps its own files and replies.

#### Collect a panel

For a panel prepared above, use the whole panel directory so an omitted judge cannot make a partial inbox look complete. Check against the copy of `sessions.json` you saved separately when issuing forms.

```sh
python3 judge_returns.py panel-check --panel-dir "$PANEL" --expect-roster saved-sessions.json \
  --reply second-b.json --reply first-a.json --reply second-a.json \
  --reference reference.md --attempt draft.md --property "$PROPERTY"
```

Use the same two options with `panel-handoff` or `panel` in place of every `--judge` and `--expect-session` below. Supply replies with `--reply`. The command checks every judge against the panel’s own roster in judge number order, even after you move the panel. Without `--expect-roster` it cannot distinguish a complete replacement panel from the one you issued.

For separately prepared sessions, list them manually. Include every judge. Keep calibration replies separate from the current round.

To check the intended sessions on `panel-check` or either form of `panel`, supply one `--expect-session` per `--judge` in judge order. For two judges, add `--expect-session "$ID_1" --expect-session "$ID_2"`. Reorder the IDs when you reorder judges. Reply file order has no effect on this check. Omit all IDs for a review using only the saved folders.

While waiting for replies, check the whole panel without opening any returned files. Supply each session once and add one `--reply` per file received so far, in any order. You can start with no replies.

```sh
python3 judge_returns.py panel-check \
  --judge "$RETURNS_1" --judge "$RETURNS_2" \
  --reply second-b.json --reply first-a.json --reply second-a.json \
  --reference reference.md --attempt draft.md --property "$PROPERTY"
```

The `judges` rows follow the `--judge` order. Each lists received and missing packet names and the matching `replyNumbers`, counting from 1 in the `--reply` list. In the example, the second judge has files 1 and 3. The command shows no picks or observations and saves nothing. Include all received files each time.

Add `--show-routing` to `panel-check` when you need to locate one reader’s file. The `received` list follows packet order, while `replyNumbers` follows command order. For example, if reader 2 answered first and reader 1 third, the judge’s `replyByPacket` is `{"reader-2.json": 1, "reader-1.json": 3}`. Missing packets have no entry. Recheck after reordering the files.

If a reply is invalid, both `panel-check` and `panel` exit 1 without a report. Use the `--reply` number in the error to locate the file in the current command. For example, `--reply 5: same packet as --reply 2` means the fifth and second files concern the same reading. If a correction arrives after the panel is complete, include it alongside the original in `panel-check` to locate the conflicting files. Confirm which one the reader intended, then rerun with only that version. By default, the command stops at the first conflict and never chooses a reply for you.

When multiple corrections arrive together, add `--all-errors` to `panel-check`. After checking the sessions, it reads every supplied reply, including files beyond the panel size. It lists conflicts by file number and the first validation error for each invalid file. A blank correction can appear twice, once for the conflict and once for the unfinished reading. On error, it prints no picks, progress report or inbox ID. Resolve the conflicts and rerun with the intended files.

If another coordinator will collect the panel or resend forms, add `--pin-inbox` to `panel-check` and retain the resulting `inboxId`. Add `--expect-inbox "$INBOX_ID"` to `panel-check`, `panel-handoff` or `panel` with the same judges in the same order. Use the separate `--reply` arguments. The ID covers the sessions, comparison packets, returned picks and observations. Renaming, reformatting or reordering reply files keeps the same ID.

A new reply, a removed file or a corrected reading stops the command before it prints picks or creates a handoff. Check the updated inbox and retain a fresh ID after confirming the change. An ID for a partial inbox will differ from the completed one.

To keep the checked readings when more replies arrive, give `panel-check` the old files as `--reply` and each new file as `--add-reply`.

```sh
python3 judge_returns.py panel-check --panel-dir "$PANEL" --expect-roster saved-sessions.json \
  --expect-inbox "$INBOX_ID" --reply first-a.json --reply second-b.json \
  --add-reply first-b.json --add-reply second-a.json
```

This checks the prior readings against the retained ID and returns a new `inboxId` covering all the files. File numbers count the old group first, then the additions. A changed or missing earlier reading or a duplicate stops the update. Use the new ID and list all files as `--reply` for collection.

For a session error, count `--judge` arguments from 1. If two sessions disagree, the error names both positions and the fields that differ. Check them against the intended `--reference`, `--attempt` and `--property` before collecting. The first judge can be the one using an older draft.

To replace missing handoffs across the panel, use the same inbox and session order with `panel-handoff`. Choose an existing output directory.

```sh
HANDOFF=$(python3 judge_returns.py panel-handoff --out-parent . \
  --judge "$RETURNS_1" --judge "$RETURNS_2" \
  --expect-session "$ID_1" --expect-session "$ID_2" \
  --reply second-b.json --reply first-a.json --reply second-a.json \
  --reference reference.md --attempt draft.md --property "$PROPERTY")
```

Only missing readers get folders under the new directory. For example, if the first judge still needs reader 2, share only `$HANDOFF/judge-1/reader-2` with that reader. Judge numbers follow the order on this command. Each folder contains the original packet and a blank form for the same session. Keep the replies you already have. A duplicate, an invalid session or a complete panel leaves no new directory.

When `complete` is true and you are ready to see the picks, change `panel-check` to `panel`. Supply the current paths to all replies in any order. The command matches each reply to its session and packet again, so earlier file numbers can change when you move or rename files.

```sh
python3 judge_returns.py panel \
  --judge "$RETURNS_1" --judge "$RETURNS_2" \
  --reply first-b.json --reply second-a.json --reply second-b.json --reply first-a.json \
  --reference reference.md --attempt draft.md --property "$PROPERTY"
```

For a shorter coordinator handoff, add `--compact` to either form of `panel`. The one-line JSON contains the shared `property` and `sha256` once at the top level. Each entry in `judges` keeps the session, both complete readings and the order check, in the same order as the standard report. Repeated observations and dissenting picks stay separate. To recover the standard report, copy the two shared fields into each judge and keep just the `judges` array under its usual key. Use this only after collecting every reply, when the coordinator is ready to see picks.

If any judge is missing a reply, `panel` exits 1 without showing any results. Use `panel-check` to see which packets are missing. If your replies are already grouped, you can still give both paths after each session. Use one form per command.

```sh
python3 judge_returns.py panel \
  --judge "$RETURNS_1" first-a.json first-b.json \
  --judge "$RETURNS_2" second-a.json second-b.json \
  --reference reference.md --attempt draft.md --property "$PROPERTY"
```

Add a third `--judge` for a third judge. Each entry in `judges` is a complete `collect` report in the order supplied. A repeated packet directory or session, mismatched texts or instructions, a different property or an invalid reply stops the whole command without printing picks. Review both observations for every judge. The coordinator still checks that judges were independent and that each session belongs to this round.

```mermaid
flowchart LR
    N["Name the bar,<br/>write the ceiling"] --> C["Isolated<br/>critic"]
    C --> FX["Fix and<br/>snapshot"]
    FX --> J["Blind judges,<br/>both orders"]
    J -->|craft tell| C
    J -->|identity only| D(["Done"])
    J -->|stall or ceiling| P(["Park the<br/>best snapshot"])
```

### Track open findings across rounds

Keep a private JSON array in round order. Give each saved draft a distinct ID. Enter the number of open critic findings and open craft tells after reviewing the evidence. Exclude identity tells. Use `null` for craft only when no judge ran.

```json
[
  {"snapshot":"one",   "critic":5, "craft":null},
  {"snapshot":"two",   "critic":1, "craft":1},
  {"snapshot":"three", "critic":2, "craft":0},
  {"snapshot":"four",  "critic":3, "craft":1}
]
```

Run `python3 judge_returns.py trajectory rounds.json`. Each `total` adds open critic findings to open craft tells, and each delta is the change in that total from the previous round. A tell stays open until a later verdict drops it, so an unjudged round keeps the tells from the last verdict. Drafts before the first verdict are charged the tells it found. Here the totals are 6, 2, 2 and 4.

A loop stalls after two verdicts in a row with no drop, each compared with the verdict before it. An unjudged round cannot stall it. Here that happens at round 4, so `stalledAt` is 4. Snapshots two and three tie for fewest issues. Both appear in `bestSnapshots` for a parked review. Any rows after the first stall stay visible but are excluded from that choice.

At light one judge waits for the critic. Until it has run, `judgeDue` appears when critic findings hold or rise, or reach zero after round one. It can appear at a round ceiling, because a verdict on the latest draft finishes that round. It does not appear once a token ceiling stops the loop, or after the verdict, because light then fixes the craft tells, has the critic recheck them, and stops. Medium and full owe a verdict every round. Seat the judge on that draft and replace the `null` in its row with the number of craft tells it names.

The helper cannot infer craft tells or a Done verdict from picks. On Done use the judged snapshot. Keep the original ceiling and other stopping rules in force.

#### Check the budget before another round

Supply the ceiling you wrote down before review. For a round limit, use the same history as above. For a token limit, add a positive integer `tokens` to every row with that round's measured cost. You can leave those costs in the file when you check a round limit alone. Give the original estimate for the first round as `--first-cost`.

```sh
python3 judge_returns.py trajectory rounds.json --max-rounds 3
python3 judge_returns.py trajectory costs.json --max-tokens 10000 --first-cost 3000
```

With either ceiling you can start with an empty array. The helper checks the initial estimate, then uses the last measured cost to forecast the next round. After rounds costing 3,000 and 4,000 tokens, the next 4,000 would take the total to 11,000. The second command reports `stopReason` of `ceiling` with two eligible rounds. An estimate exactly at the limit fits.

`ceiling.spent` counts the eligible rounds or their actual token costs. A round that fit the forecast can still cost more than expected. Its actual cost counts in full. `ceiling.nextCost` is the estimate at the stopping point. An earlier stall takes precedence. A null stop reason means neither check stopped the review. The full history and its first stall stay visible, but only eligible rounds contribute to `bestSnapshots`. The command never starts a round.

## Verification mode

After the draft's own checks, independent reviewers look for contrary evidence, trace claims to the original source, redo calculations, and check live figures and dates. One reviewer takes about five claims, because starting a reviewer costs more than checking a few. A correction that a reviewer worded and quoted from the source is final if you paste it unchanged. Any other correction goes back for a recheck, with the conclusions that depend on it. If isolation is unavailable, the result says that only a self-check ran.

```mermaid
flowchart LR
    SC["Self-checks"] --> AF["Atomic facts,<br/>clusters, ceiling"]
    AF --> KT["Isolated verifiers<br/>run six kill tests"]
    KT --> RV["Label, fix,<br/>re-verify dependents"]
```

Each claim gets one label. A tier A source is a primary record, such as a filing. Tier B means named reporting from an established outlet or a document from a counterparty.

- **verified** (one tier A source, or two independent tier B)
- **reported** (a single tier B)
- **unverified** (everything else, including figures whose sources disagree)

### Trace the claims to recheck

When a figure changes, a later conclusion may need a fresh review even if its wording stayed the same. In `claims.json`, give each claim an ID. List the IDs it relies on, including an empty list for a claim with no dependencies.

```json
{
  "units": [],
  "price": [],
  "cost": [],
  "revenue": ["units", "price"],
  "margin": ["revenue", "cost"],
  "headline": ["margin", "revenue"]
}
```

From the [source skill directory](.claude/skills/gauntlet-verify/), run the standalone Python helper.

```sh
python3 recheck_claims.py claims.json --changed units
```

Here the `recheck` list contains `units`, `revenue`, `margin` and `headline`. Add `--changed cost` if the cost changed too. A `via` value of `null` marks a change you supplied. For other claims, follow `via` back to a changed input to see one reason for the recheck. Shared conclusions and circular references appear once each.

To assign work in dependency order, add `--stages`. With both `--changed units` and `--changed cost`, the first stage contains `units` and `cost`. Then check `revenue`, then `margin`, then `headline`. Claims within one stage can be checked together. Each stage waits for every affected input, even when the conclusion itself was marked changed. A circular dependency among affected claims stops scheduling and lists the blocked claims. Omit `--stages` for the original impact list and reasons.

For a long correction list, save the IDs as a JSON array such as `["price", "units"]` and pass `--changed-file edits.json`. You can add more IDs with `--changed`. Repeated IDs result in one check.

When only some estimates are available, use `--scoped-minutes` with `--minutes`. Every runnable check in the selected plan still needs a positive whole number. You may omit estimates for unaffected, deferred or blocked claims. Add `--target-times` to a timed plan with one or more `--target` options to see when each conclusion can be checked. A blocked or unaffected target has no finish time.

Add `--explain-deadline` to a deadline comparison to see one longest dependency chain, the delay no extra verifiers can remove and the total work in verifier-minutes. A chain of six and four minutes always misses a nine-minute deadline. Three independent five-minute checks can also miss it with two verifiers. The latter miss depends on staffing. The volume estimate is a lower bound, so meeting it alone does not guarantee a fit.

The v1.2.0 ZIP does not have `--changed-file`, `--scoped-minutes`, `--target-times` or `--explain-deadline`. Use the helper from this repository for them.

To compare team sizes, add `--stages --workers 3 --minutes minutes.json --deadline 14` to a recheck. Supply a positive whole number of minutes for each claim ID. The staffing report lists the estimated finish for one, two and three verifiers in order. The first count meeting the deadline is an estimate for these schedules and is `null` if all of them miss. The main timeline still uses the requested team size. Comparisons support up to 32 verifiers.

If scheduling stops, run `python3 recheck_claims.py claims.json --changed units --diagnose`. You can assign the work in `runnableStages` while tracing the blocked claims. Each group in `cycles` contains claims that depend on each other, including a single claim that cites itself. The `waiting` list contains downstream conclusions outside those groups. For example, if revenue also depends on margin, revenue and margin form a group and the headline waits for them.

Diagnosis prints a report and exits 2 when work remains blocked. Review the circular inputs against the original evidence, then rerun with `--stages` for a complete schedule. With no affected cycle, diagnosis exits 0. Both modes accept `--previous`.

When only two verifiers are available, add `--workers 2` to `--stages` or `--diagnose`.

```sh
python3 recheck_claims.py claims.json --changed units --changed price --changed cost --stages --workers 2
```

The first stage checks units and price. Cost waits for a free verifier and can run alongside revenue in the second stage. Margin waits for both, then headline follows. The helper puts waiting claims ahead of newly available work. Each claim takes one slot for one stage. Omit the limit to see all parallel work.

If a long dependency chain is waiting behind independent tasks, try `--critical-first` with `--workers`.

```sh
python3 recheck_claims.py claims.json --changed units --changed cost --changed price --stages --workers 2 --critical-first
```

Here checking units and price first lets revenue start alongside cost. The review takes four stages instead of five. The helper tries the longest remaining chains first and keeps that order only when it saves at least one stage compared with the usual queue. It does not guarantee the shortest possible plan. With `--diagnose` it compares only runnable work and reports the same blocked claims.

When revising a draft, keep the previous map and compare it to the new one.

```sh
python3 recheck_claims.py claims.json --previous earlier.json
```

New claims and changes to a claim’s direct inputs start a recheck of that claim and its dependents. The separate `removed` list identifies retired IDs for manual review. Reordering inputs alone has no effect. Use stable claim IDs across drafts. Add `--changed ID` for wording, values or evidence labels that changed without a change in inputs. Both maps must be complete. Add `--stages` for the checking order.

If you saved the wording of each claim, use the same IDs in two JSON objects mapping each claim to its nonblank text. Each must cover its corresponding map exactly. Run `python3 recheck_claims.py claims.json --previous earlier.json --compare-text before.json after.json`. The report lists matching IDs whose exact text changed under `textChanged` and schedules their dependents even when no inputs changed. New and removed IDs still follow the map comparison. Text stays out of the report. Use `--changed` for changes to evidence outside the saved text.

To plan a review of just the headline, use the full map and name the conclusion you need.

```sh
python3 recheck_claims.py claims.json --changed units --changed cost --target headline --stages
```

The schedule includes every affected input the headline depends on, even when a shorter path also reaches it. Repeat `--target` for several conclusions. The report lists the selected `targets` and any other affected claims under `deferred`. An unaffected target adds no work. A cycle outside the selected work can wait, while a cycle needed by a target still blocks its schedule. Use `--diagnose` with the same targets to see why.

To explain why a conclusion needs review, add `--explain` to a targeted command.

```sh
python3 recheck_claims.py claims.json --changed units --changed cost --target headline --explain
```

Under `paths`, the headline has two contributing changes. One path runs from units through revenue to the headline. The other runs from cost through margin to the headline. Each target gets one shortest path per contributing change, including changes found with `--previous`. A changed target includes a path containing only itself. An unaffected target gets an empty list. Use `--stages` for the full work order or `--diagnose` to trace changes through a cycle.

A short path from a changed input can miss a circular dependency on another branch. Combine `--explain` and `--diagnose` to see which cycles hold up each target.

```sh
python3 recheck_claims.py claims.json --changed units --target headline --target revenue --explain --diagnose
```

For example, if margin also depends on itself, the path from units through revenue to the headline still looks clear. Under `blockedBy`, the headline shows `[["margin", "headline"]]` and revenue shows `[]`. Each path starts at a member of a blocking group in `cycles` and follows one shortest route to the target. A target inside a cycle has a one-item path for that group. An empty list means no affected cycle blocks the target. Check `runnableStages` for any work it still needs.

Check deferred claims before relying on them. Omit `--target` to plan the entire review again. With `--previous`, the removed list still covers the whole earlier map.

An unknown ID or duplicate claim key stops the command without printing a partial list. Review the map for omitted relationships. Give each affected claim to its verifier for the usual checks. The list assigns no evidence labels.

## Offline review atlas

[Download the atlas](docs/review-atlas.html) using GitHub’s **Download raw file** control, then open it in a browser. It works offline. Choose a stage to see who reviews what, or download a brief for your own project.

## Tested on 04-11-2026

In a two-round comparison, a reviewer found five regressions after the first edit. In a separate fact check, reviewers caught two errors. The test environment blocked the primary sources, so every claim ended marked **unverified**. All measured runs used Claude models. [Test report](audits/2026-11-04-live-evals.md) · [Run log](logs/verification-runs.md)

## Speed and cost, 24-12-2026

Fresh judges compared the results of the old and new instructions without knowing which was which. On the fact check they found no difference. On the rewrite they preferred the new one in four of six readings and called two even.

| Task | Tokens before | Tokens now | Seconds before | Seconds now |
|---|---|---|---|---|
| Fact check ten claims, full | 929k to 963k | 288k to 294k | 354 | 172 to 176 |
| Rewrite an opening to match an example, light | 380k to 603k | 370k | 210 to 214 | 200 to 203 |

Two or three runs a side on one model, so read this as a direction. [Method and limits](audits/2026-12-24-speed-and-cost.md)

## Evidence behind the rules

<details>
<summary><b>The 03-11-2026 rules and the research behind each</b></summary>

<br>

They were checked through abstracts, summaries, and the repositories themselves, not full paper text.

| Rule | Source |
|---|---|
| Each judge runs in both orders, on a pair captured the same way | Zheng et al., "Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena", NeurIPS 2023; Wang et al., "Large Language Models are not Fair Evaluators", arXiv 2305.17926 |
| A wrong pick, no pick, or a split panel is not a pass; only tells count | Clark et al., "All That's 'Human' Is Not Gold", ACL 2021; Rathi et al., arXiv 2407.08853 (displaced Turing test judges) |
| Judges are fresh each round and never see earlier verdicts | Pan et al., "Spontaneous Reward Hacking in Iterative Self-Refinement", arXiv 2407.04549 |
| Snapshot every round, recheck passed areas, keep the best snapshot | Huang et al., "Large Language Models Cannot Self-Correct Reasoning Yet", ICLR 2024; [Claude of Duty process note](https://github.com/mshumer/Claude-of-Duty#process-note), 25-07-2026 |
| One owner per coupled system; the builder owns the diagnosis | Claude of Duty process note |
| Claims split into atomic facts | Min et al., "FActScore", EMNLP 2023; Wei et al., "Long-form factuality in large language models" (SAFE), NeurIPS 2024 |
| The source must state the claim with the same metric, period, and unit | Liu, Zhang, and Liang, "Evaluating Verifiability in Generative Search Engines", Findings of EMNLP 2023 |
| A kill must match the claim and can be contested once | Wang et al., "Factcheck-Bench", Findings of EMNLP 2024 |
| Each judge is calibrated before round one at medium and full | Russell, Karpinska, and Iyyer, "People who frequently use ChatGPT for writing tasks are accurate and robust detectors of AI-generated text", ACL 2025 (detection skill varies widely between judges) |
| The verifier answers the open question before comparing | Dhuliawala et al., "Chain-of-Verification Reduces Hallucination in Large Language Models", Findings of ACL 2024 |
| Instructions stay under 20,000 bytes | Claude Code docs, [skill content lifecycle](https://code.claude.com/docs/en/skills) |

</details>

## Credit and license

Matt Shumer developed the Gauntlet Loop for [Claude of Duty](https://github.com/mshumer/Claude-of-Duty). His [original prompt](https://github.com/mshumer/Claude-of-Duty/blob/main/prompt.md) and [write-up](https://somethingbig.ai/gauntlet-loop) describe the method. Jay E at [RoboNuggets](https://robonuggets.com) published the [original skill](https://github.com/robonuggets/gauntlet-loop). This fork adds independent fact checking and scales reviews to the stakes. [Change history](CHANGELOG.md) · [CC BY 4.0 license](LICENSE)

For background on AI reviewers, see [Anthropic’s guide to building effective agents](https://www.anthropic.com/engineering/building-effective-agents).
