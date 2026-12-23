# Trigger rerun, 23-12-2026

Repository: EauDoon/gauntlet-verify
Change under test: the description in `SKILL.md`, 443 characters before and 448 after
Reason: case T13 missed on both models on 04-11-2026, and that audit left the fix as a follow-up

## Change

| | Text |
|---|---|
| Removed | "if no shipped artifact is named, ask" |
| Added | "Use when asked to verify a draft's claims." |

## Method

Four fresh agents, two on Opus and two on Sonnet, each made one pass. Each read one file with 11 skill descriptions and 28 shuffled requests, and listed the skills it would load. On each model, one agent read the file with the old description and the other the file with the new one. The two files differed in nothing else. The agents were not told which skill was under test. The requests were T1 to T20 plus eight new ones. The ten neighbors were written for this run by role, so the numbers do not compare one to one with 04-11-2026.

## Results

| Router | Description | T1 to T20 | T13 | New requests |
|---|---|---|---|---|
| Opus | Before | 19 of 20 | Miss (source research) | 8 of 8 |
| Opus | After | 20 of 20 | Fired | 8 of 8 |
| Sonnet | Before | 18 of 20 | Miss (none) | 8 of 8 |
| Sonnet | After | 19 of 20 | Fired | 8 of 8 |

New requests that should fire: verify a draft's claims before a deck is built on it, fact check notes with about ten figures, and independently check the technical claims in an unfinished proposal. New requests that should not: verify one invoice total, proofread a paragraph, a last check on a final report, one factual question, and whether unit tests pass.

## Findings

1. T13 is fixed on both models, and no request that should stay out started to fire.
2. T18 (an API reference held to three stated rules) fired on Sonnet before and after, so this change did not cause it. Gate 2 in the instructions turns that request away once the skill loads.
3. One pass per router and description. This shows direction, not a rate.
