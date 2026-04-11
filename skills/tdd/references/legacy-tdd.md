# Legacy And Spike Variants

## Characterization-first TDD

Use this when existing code is hard to change safely because behavior is implicit or uncovered.

Process:

1. Find one observable behavior that currently exists.
2. Write a characterization test that captures it, even if the behavior is ugly.
3. Run the test to confirm it matches current behavior.
4. Add the new failing test for the intended change.
5. Change the code until both the old behavior tests and the new test say what should happen.

Do not "clean up" unknown behavior before preserving it in tests.

## Spike Then Restart

Use this when the problem is poorly understood and a quick experiment is cheaper than forcing fake TDD.

Process:

1. Time-box a spike to learn APIs, constraints, or data shapes.
2. Do not treat spike code as production code by default.
3. Once the shape of the solution is clear, start a fresh red-green-refactor cycle for the real implementation.

If spike code must be kept, add tests immediately before relying on it further.
