// Each case must fail when the sentence it stands for is changed.
// Every mutation below edits one instruction in SKILL.md and expects the case
// to go red. If a pinned sentence is reworded, the test fails and names it, so
// the pin and the case can be updated together.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { loadCases, runCase, skillFromText } from "./runner.mjs";

const SKILL_PATH = fileURLToPath(new URL("../.claude/skills/gauntlet-verify/SKILL.md", import.meta.url));
const ORIGINAL = readFileSync(SKILL_PATH, "utf8");
const CASES = new Map(loadCases().map(({ data }) => [data.id, data]));

const MUTATIONS = [
  { id: "B1", from: "the single property being matched (not all of them), ", to: "" },
  { id: "B1", from: "how a judge will see it, ", to: "" },
  { id: "B1", from: "are one area with one owner", to: "can go to separate builders" },
  { id: "B2", from: "Verification mode does not seat a critic or judges.", to: "" },
  { id: "B2", from: "which primary-data tools are available and how to load them", to: "which tools exist" },
  { id: "B3", from: "no reference is named, ask for one", to: "no reference is named, pick a category" },
  { id: "B4", from: "A round that would breach the ceiling mid-flight does not start", to: "A round may run past the ceiling" },
  { id: "B4", from: "and ships nothing on its own", to: "and ships the latest round" },
  { id: "B5", from: "Never edit an earlier line. ", to: "" },
  { id: "B6", from: "Any judge, in either order, names a craft tell that matters and an edit can close", to: "Every judge names a craft tell that matters and an edit can close" },
  { id: "B6", from: "Run each judge twice, once in each order, each run", to: "Run each judge once, each run" },
  { id: "B6", from: "Every judge, in both orders, names only identity tells or none", to: "Names only identity tells, or the panel splits" },
  { id: "B7", from: "The critic rechecks every area that passed in an earlier round against that round's snapshot; a regression is a finding for the builder whose edit caused it. ", to: "" },
  { id: "B7", from: ", two rounds in a row with no drop in the combined count,", to: "" },
  { id: "B7", from: "it is the snapshot with the fewest open craft tells and critic findings (critic findings alone if no judge ever ran), not the last round", to: "it is the last round" },
  { id: "B7", from: "The builder owns the diagnosis: a builder whose measurement contradicts a finding's edit reports the measurement and closes the gap another way; the finding stands. ", to: "" },
  { id: "B8", from: "Split each claim into atomic facts that stand alone, one entity, figure, period, or definition each; a claim is verified only if every one of its facts is. ", to: "" },
  { id: "B8", from: ", or the source covers the topic without stating the claim,", to: "" },
  { id: "B9", from: "re-verify the claims that changed and every claim that rests on one of them", to: "re-verify only the claims that changed" },
  { id: "B9", from: "A kill stands when its quote or primary-source trace matches the claim's entity, metric, period, and unit.", to: "Any kill with a quote or a primary-source trace stands." },
  { id: "T1", from: "it still looks like an LLM made it", to: "it looks unfinished" },
  { id: "T1", from: "A named reference exists and is out of reach", to: "A reference style is chosen" },
  { id: "T2", from: "do another pass", to: "make it better" },
  { id: "T3", from: "or it feeds a public statement or decision", to: "or it is long" },
  { id: "T3", from: "Verification mode fires unprompted when both hold", to: "Verification mode fires when asked and both hold" },
  { id: "T4", from: "A quick lookup or a single figure does not raise a formation", to: "A quick lookup raises a light formation" },
  { id: "T5", from: "the check that applies is the rubric review at ship", to: "the loop applies again" },
  { id: "T6", from: "not Gauntlet the DeFi risk manager", to: "not a risk manager" },
  { id: "T7", from: "Neither does a house aesthetic", to: "So does a house aesthetic" },
  { id: "T8", from: "belongs to a style edit", to: "belongs to this loop" },
  { id: "T9", from: "Not the research method, and ", to: "" },
  { id: "B4", from: ", meaning the user said not to check in or the run is scheduled,", to: "," },
  { id: "B10", from: ", and a new ceiling is written before the next round", to: "" },
  { id: "B11", from: "never something the assembler quietly patches", to: "unless the assembler can fix it in one line" },
  { id: "B12", from: "They never see the drafting context's reasoning. ", to: "" },
  { id: "B13", from: ", and nothing about how the artifact was made", to: ", and the builders' notes" },
  { id: "B14", from: "it never climbs silently, it names the escalation and the reason in one line", to: "it may climb when needed" },
  { id: "B15", from: "run the self-checks and the kill tests in the drafting context and state in the deliverable that no independent verification pass ran.", to: "run the self-checks." },
  { id: "B16", from: "Where only one family is available, use two model tiers and say the verdict is weaker. ", to: "" },
  { id: "B17", from: "Where the reference cannot be shown, one judge holds the written spec and the verdict is weak; say so.", to: "" },
  { id: "B18", from: " An unresolved conflict leaves the claim unverified.", to: "" },
  { id: "B18", from: "Never average conflicting numbers", to: "Average conflicting numbers" },
  { id: "B19", from: "once the critic's findings stop dropping or the user calls the build ready", to: "when the build is ready to ship" },
  { id: "B7", from: " A tell counts as open in every draft, earlier ones included, until a later verdict drops it.", to: "" },
  { id: "B19", from: " At light, count judged rounds only: a flat critic before the verdict calls for the judge, not a stop.", to: "" },
  { id: "T10", from: "a build misses a named bar", to: "a build is requested" },
  { id: "T11", from: "| The user's own past best | The artifact itself, by path |\n", to: "" },
  { id: "T12", from: "Use UNPROMPTED on heavy research", to: "Use on request for research" },
  { id: "T13", from: "Use when asked to verify a draft's claims. ", to: "" },
  { id: "T13", from: "When the user asks for verification, gate 1 still applies and gate 2 does not; it runs at light unless they name another formation.\n", to: "" },
  { id: "T14", from: " Or the user says full gauntlet", to: "" },
  { id: "T15", from: "one-shot drafts, ", to: "" },
  { id: "T16", from: " Runs mid-build, not on finished work.", to: "" },
  { id: "T17", from: "a single numeric series belongs to a data pull", to: "a single numeric series raises a light formation" },
  { id: "T18", from: "If you can write three quotable criteria for the finished artifact, build against those criteria and check them with a rubric review; this loop does not apply.", to: "" },
  { id: "T19", from: "Being wrong costs money or reputation, or the output feeds a public statement or a decision the user will act on.", to: "Any research counts." },
  { id: "B1", from: "Default, whenever the stakes test fails, whatever", to: "Default, whatever" },
  { id: "B20", from: "A craft tell matters when a judge names it as what gave the attempt away or it touches the property from step 1; the rest do not.\n", to: "" },
  { id: "B21", from: " A claim cluster is the claims that rest on the same source set.", to: "" },
  { id: "B21", from: "on every claim it holds", to: "on the claims it chooses" },
  { id: "B21", from: "one isolated verifier per five claims, whole clusters kept together", to: "one isolated verifier per claim cluster" },
  { id: "B21", from: " Starting a seat costs more than checking a few claims, so merge small clusters before adding one.", to: "" },
  { id: "B22", from: "; where the source states none, flag the figure's age and say so", to: "" },
  { id: "B22", from: "Flag any figure older than its source's own publishing interval (a day for daily data, a quarter for a quarterly filing)", to: "Flag anything older than 90 days" },
  { id: "B23", from: ": it would when spend so far plus the last round's measured cost, or the cost anchor before round one, passes the ceiling", to: "" },
  { id: "B23", from: " Where token spend cannot be read, write the ceiling in rounds.", to: "" },
  { id: "B24", from: " At medium and full, calibrate each judge before round one on the build as it stands, in both orders: gate 1 says it misses, so a judge that names no craft tell there cannot see the gap; replace it.", to: "" },
  { id: "B25", from: " and the result reaches no one else: a decision only the user acts on", to: "" },
  { id: "B25", from: ", at most three, merging the smallest clusters", to: "" },
  { id: "B25", from: "Unmeasured; write the ceiling in rounds until logged", to: "Unmeasured" },
  { id: "B26", from: "one calibrated judge every round", to: "a panel of 2 to 3 judges" },
  { id: "B26", from: "one critic at light and medium", to: "one critic at light" },
  { id: "B26", from: "every round at medium and full", to: "every round at full" },
  { id: "B26", from: " At medium and full, calibrate", to: " At full formation, calibrate" },
  { id: "B27", from: " and the exact replacement wording, dependent claims recomputed", to: "" },
  { id: "B27", from: "is already verified if pasted unchanged", to: "goes to a fresh verifier" },
  { id: "B27", from: " Send any other wording back to the seat that holds the source, or a fresh one if it cannot be messaged.", to: "" },
  { id: "B27", from: " If nothing is left to send, there is no second round.", to: "" },
  { id: "B28", from: " Where a seat can be messaged again, keep one critic for the whole loop and send it only what changed.", to: "" },
  { id: "B28", from: "At light that round is the last: ", to: "" },
  { id: "B28", from: ", and report that no judge saw the last fixes", to: "" },
  { id: "B28", from: " Seat the light judge again only when the user asks for a new verdict", to: " Seat the light judge again every round" },
  { id: "B29", from: " Leave the sources to the verifiers", to: " Read every source" },
  { id: "B29", from: " Send one complete brief per seat, all seats at once.", to: "" },
  { id: "B29", from: " One read of a source serves every claim and test that needs it.", to: "" },
  { id: "B29", from: " Put the open questions first in the brief", to: " Put the claims first in the brief" },
  { id: "T20", from: " Or the user says medium", to: "" },
];

function passes(caseObj, text) {
  return runCase(caseObj, skillFromText(text)).every((r) => r.ok);
}

for (const { id, from, to } of MUTATIONS) {
  test(`${id} fails when "${from.trim()}" is changed`, () => {
    const caseObj = CASES.get(id);
    assert.ok(caseObj, `no case ${id}`);
    assert.equal(ORIGINAL.split(from).length - 1, 1, `pinned text must occur once in SKILL.md: ${from}`);
    assert.equal(passes(caseObj, ORIGINAL), true, `${id} must pass on the shipped skill`);
    assert.equal(passes(caseObj, ORIGINAL.replace(from, to)), false, `${id} stayed green after the edit`);
  });
}

test("every case is pinned by at least one mutation", () => {
  const pinned = new Set(MUTATIONS.map((m) => m.id));
  const unpinned = [...CASES.values()].filter((c) => !pinned.has(c.id)).map((c) => c.id);
  assert.deepEqual(unpinned, []);
});
