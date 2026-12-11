import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

test("the explainer creates the skills directory before installing into it", () => {
  const html = readFileSync(new URL("../docs/index.html", import.meta.url), "utf8");
  const snippet = /<pre class="install"><code>([\s\S]*?)<\/code><\/pre>/.exec(html);
  assert.ok(snippet, "the explainer should include the install commands");
  const lines = snippet[1].trim().split(/\r?\n/).map((line) => line.trim());
  const create = lines.indexOf("mkdir -p ~/.claude/skills");
  const copy = lines.indexOf("cp -r gauntlet-verify/.claude/skills/gauntlet-verify ~/.claude/skills/");
  assert.ok(create >= 0 && copy > create, "prepare the destination before copying the skill");
});
