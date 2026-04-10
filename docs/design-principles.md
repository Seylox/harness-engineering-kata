# Design Principles

These principles were extracted from the refactoring work on the Python warehouse app while implementing stock reservations with expiry.

## 1. Protect behavior before changing structure

- Add regression coverage for existing behavior before modifying code.
- Add full coverage for new features as they are introduced.
- Use tests as the constraint that makes aggressive refactoring safe.

## 2. Separate orchestration from domain state

- Let the application service coordinate use-cases.
- Let state-owning objects enforce their own rules and transitions.
- Avoid one class directly mutating every data structure in the system.

## 3. Replace stringly-typed rules with explicit types

- Use named types for commands and statuses instead of passing raw strings through the system.
- Make invalid states harder to express.
- Keep important domain concepts visible in the type system.

## 4. Parse and validate at the boundary

- Treat input parsing as a boundary concern, not business logic.
- Validate command shape and numeric fields before dispatching to handlers.
- Fail deterministically for malformed input instead of relying on incidental exceptions.

## 5. Keep write paths and read paths distinct

- Mutating workflows and reporting/query workflows have different responsibilities.
- Model read concerns explicitly with snapshots or query objects.
- Do not force presentation code to reconstruct business state from internals.

## 6. Prefer public query APIs over test reach-through

- Tests should verify behavior through stable public interfaces where possible.
- Avoid coupling tests to private attributes and storage layout.
- If behavior is important to assert, expose a deliberate read model for it.

## 7. Isolate presentation from application logic

- Formatting console output is a separate concern from executing commands.
- Renderers should consume snapshots, not internal state.
- This keeps the core logic reusable outside a CLI.

## 8. Split modules by responsibility once boundaries are clear

- Keep domain models, application coordination, and rendering in separate modules.
- Split files when a module starts carrying multiple reasons to change.
- Module boundaries should follow responsibilities, not arbitrary size targets.

## 9. Extract shared transitions before adding more features

- Repeated state changes should become dedicated operations.
- Shipping, restocking, releasing, and expiring should each have one canonical implementation path.
- Duplication in state transitions is a maintenance risk because it creates inconsistent behavior over time.

## 10. Stop when the next changes are optional, not corrective

- Continue refactoring while it removes architectural friction.
- Stop when further changes are mainly stylistic or speculative.
- “Clean enough to stand behind” is the target, not endless polish.
