# Instructions for coding agents

For an agent that changes this repository. The skill does not use this file.

## How much to test

1. While you work, run only the tests for what you changed:

   ```sh
   node --test evals/readme-sync.test.mjs                              # one Node test file
   python3 -m unittest discover -s scripts -p test_recheck_claims.py   # one Python test file
   ```

2. When the change is finished, run the full set once. CI runs it again on the pull request.

   ```sh
   python3 scripts/check_skill.py   # needs pyyaml
   npm test
   npm run evals
   ```

3. If a check fails, fix the cause and run only the failed check again.

Do not run a passing check again when no file has changed since. Do not benchmark, or compare the old and new versions, unless the task asks for it.

Check as much as you need to when a bug is hard to reproduce or a change is risky. Here that means the stopping rules, judge packets, and claim rechecks.

Never skip, weaken or delete a test to get a pass. Report the commands you ran and their results.
