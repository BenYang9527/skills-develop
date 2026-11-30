---
name: correct
description: "Find recurring agent mistakes and propose enforceable fixes. Try architecture first, then types, lint, tests, and docs last. Use for /correct."
---

# Correct

Find recurring mistakes and propose changes that prevent the next agent from making them. Present the proposal for the operator to review; do not implement it during this investigation.

Assume every contributor is an agent that sees only the files it opened, copies the nearest example, and takes the shortest path that compiles. Design the repo so a change that looks right from one file is right for the whole repo.

## Find the mistake classes

First, read relevant historical task records, commits, reverts, review comments, agent instruction files, and comments that explain workarounds. Group the mistakes into classes. A class counts once it has happened twice.

## Choose the highest level that works

Consider these as proposed changes:

1. **Eliminate it with architecture.** Give each piece of state one owner and each task one supported way. Hide internals so the wrong import fails. Replace hand-synced lists with one source of truth. Delete old ways and dead code an agent would copy.
2. **Enforce it with types so the bad state can't be written.** If bad code still compiles, add a lint or CI check whose error names the file, type, or function to use instead. If the pattern is already common, fail only when a change adds more.
3. **Test the behavior.** Fix or delete any test that still passes when the behavior it checks breaks, or that fails when only the internals change.
4. **Write docs or agent rules last, only for judgment calls.** Nothing fails when an agent skips them.

## Propose and verify

For each proposed fix, identify the affected files, tradeoffs, and verification plan: prove each new check fails on a real past mistake, and run the same command locally and in CI. Check CI availability; if absent, report: "CI not configured; CI verification pending." If unknown, report that it has not been verified. Propose exceptions on the offending line with a reason, an expiry date, and a human's approval.

## Rule table

Include proposed rule-table changes that pair each rule with what enforces it. If a rule already exists without enforcement, treat it as a repeat and propose enforcement at the highest level. Propose dropping a rule once its mistake can't happen.

**Reply:** each class with its evidence, proposed fix, tradeoffs, affected files, verification, and why a higher level didn't work. Wait for the operator's decision.
