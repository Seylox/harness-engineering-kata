---
name: tdd
description: "Use when implementing or fixing software behavior where automated verification is possible. Enforces Test Driven Development for coding agents: write or identify a focused failing test first, make the smallest change to pass it, refactor with tests green, and report the verification performed. Also use when the user asks for TDD, test-first development, red-green-refactor, regression protection, characterization tests, or a dedicated TDD workflow."
---

# TDD

Use this skill for code changes that can be driven by automated checks.

The default loop is:

1. Red: add one focused test for the next behavior and confirm it fails for the expected reason.
2. Green: implement the smallest code change that makes that test pass.
3. Refactor: improve structure only after the test is green.
4. Verify: rerun the focused test, then the broader impacted suite.

## Rules

- Do not implement new behavior before creating or locating a failing test unless testing is genuinely infeasible.
- Prefer the narrowest useful test over broad speculative coverage.
- Run the smallest relevant test command first.
- Treat refactoring as a separate step after green.
- Do not mix multiple behaviors into one red-green cycle.
- If you touch existing behavior without coverage, add characterization coverage first.
- If the repository already has established test helpers, fixtures, or naming conventions, follow them.

## Workflow

### 1. Identify the behavior slice

State the next behavior in one sentence.

Examples:

- "Reject empty product names."
- "Accumulate warehouse stock across repeated deliveries."
- "Preserve current output format while extracting a helper."

Keep the slice small enough that one test can prove it.

### 2. Find the right test location

- Extend the closest existing test file when possible.
- Create a new test file only when there is no natural home.
- Reuse existing project conventions for framework, assertions, fixtures, and naming.

### 3. Write the red test

Write one test that demonstrates the missing or broken behavior.

Good red tests:

- Fail for the right reason.
- Name the behavior clearly.
- Assert observable outcomes, not internals.

After writing the test, run the smallest test command that exercises it and confirm it fails.

### 4. Make it green with the minimum change

Change production code only enough to satisfy the red test.

- Avoid broad refactors during the green step.
- Avoid implementing adjacent "while I'm here" behavior.
- If the test passes immediately, verify that the test can fail or strengthen it.

### 5. Refactor with safety

Once green:

- Remove duplication.
- Rename for clarity.
- Extract helpers if it simplifies the design.
- Keep behavior unchanged.

Run the focused test after each meaningful refactor step.

### 6. Widen verification

After the focused test is green, run the broader impacted suite.

Typical order:

1. single test
2. containing test file or module
3. affected package or feature suite
4. full project checks if appropriate for the task

## Reporting

When finishing a TDD-driven task, report:

- the behavior the new failing test covered
- the minimal implementation change made to pass it
- any refactoring performed after green
- the exact verification scope you ran

## Agent-specific guidance

TDD is not only a design technique here; it is also a control mechanism for agent scope.

Use it to:

- prevent speculative implementation
- create an executable definition of done for each small step
- surface misunderstandings early
- keep diffs small and reviewable

If the user asks for a larger feature, decompose it into multiple red-green-refactor cycles instead of implementing it in one pass.

## When strict TDD does not fit cleanly

If strict test-first work is hard to apply, do the closest disciplined variant instead:

- Legacy code with weak coverage: add characterization tests first. See [references/legacy-tdd.md](references/legacy-tdd.md).
- Exploratory spike: time-box the spike, learn what is needed, then restart from a test-first slice. See [references/legacy-tdd.md](references/legacy-tdd.md).
- UI work with weak automation: use the nearest executable assertion available, such as component tests, snapshot tests, DOM assertions, or reproducible scripts.
- Purely operational scripts: prefer an executable smoke test or fixture-based command assertion.

If no automated verification is realistically possible, say so explicitly and explain what substitute validation was used.
