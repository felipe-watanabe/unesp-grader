# Tasks

**Goal**: Break into GRANULAR, ATOMIC tasks. Clear dependencies. Right tools. Sequential phase execution plan. Tests are authored in each task but executed only in a final, unified Test Execution phase; gates between phases check build/compile only.

**Skip this phase when:** There are ≤3 obvious steps. In that case, tasks are implicit - go straight to Execute and list them inline in your implementation plan.

## Why Granular Tasks?

| Vague Task (BAD) | Granular Tasks (GOOD)             |
| ---------------- | --------------------------------- |
| "Create form"    | T1: Create email input component  |
|                  | T2: Add email validation function |
|                  | T3: Create submit button          |
|                  | T4: Add form state management     |
|                  | T5: Connect form to API           |
| "Implement auth" | T1: Create login form             |
|                  | T2: Create register form          |
|                  | T3: Add token storage utility     |
|                  | T4: Create auth API service       |
|                  | T5: Add route protection          |

**Benefits of granular:**

- **Agents don't err** - Single focus, no ambiguity
- **Easy to test** - Each task = one verifiable outcome
- **Clean commits** - Each task = one atomic, revertable commit
- **Errors isolated** - One failure doesn't block everything

**Rule**: One task = ONE of these:

- One component
- One function
- One API endpoint
- One file change

---

## Process

### 1. Review Design

Read `.specs/features/[feature]/design.md` before creating tasks.

### 1.5. Generate the Test Coverage Matrix (ALWAYS)

This step ALWAYS runs - there is no precondition. Decide which of two paths to take, then generate the three sections below.

**Step 0 - Read project quality/testing guidelines (ALWAYS, before anything else).**

Before sampling tests or inferring anything, scan the project for documented quality and testing standards. Stack-agnostic sources to check (illustrative, not exhaustive):

- Agent/AI convention files, if the repo has any: `AGENTS.md` (the vendor-neutral standard) and any tool-specific rules file or rules directory the project happens to use
- Contributor guides: `CONTRIBUTING.md`, `docs/` (testing, quality, or standards subdocs), README testing section
- Tool configuration: coverage thresholds in the test runner config (e.g., `jest.config.*`, `vitest.config.*`, `pytest.ini`, `.nycrc`, `Makefile` coverage targets, CI coverage gates)

**If guidelines are found:** the Coverage Expectation (see matrix below) conforms to them. Existing test samples fill gaps in style/location/framework only. Cite the specific files found in the matrix provenance note.

**If no guidelines are found:** apply the strong default - cover every spec AC and every listed edge case; domain/business logic maps 1:1 to spec ACs; routes/e2e cover happy + edge + error paths. This default may exceed the current repo's depth, which is intentional.

**Decision:**

- **Existing tests in the repo** → infer the matrix and gate commands by sampling the codebase.
- **No tests at all** → ask the user: "What test types will this project use (unit / integration / e2e / none)? What commands run them?"

**How to infer (path 1 - existing tests):**

1. **Sample test files.** Locate 5-10 existing test files. Map each file's location relative to its source file to identify which code layers are exercised and at what level (unit, integration, e2e). Use these samples for style, location patterns, framework, and test type - and as a **floor** (never produce tests less thorough than existing ones for the same layer). Existing tests are NOT a ceiling on thoroughness; the thoroughness target comes from the spec ACs, listed edge cases, and guidelines (or strong default). The Coverage Expectation column captures the target per layer.
2. **Discover commands from the repo.** Do NOT invent commands and do NOT assume an ecosystem. Read the project's own build/task manifests, test config, and CI workflows to extract the actual commands - for example: `package.json` / `project.json` (JS/TS), `Makefile`, `pyproject.toml` / `tox.ini` / `pytest` (Python), `Cargo.toml` (Rust), `go test` invocations (Go), `pom.xml` / `build.gradle` (Java/Kotlin), `Gemfile` / `Rakefile` (Ruby), `composer.json` (PHP), `.github/workflows` / `.gitlab-ci.yml`. The list is illustrative; detect what this repo actually uses. Capture the **linter/formatter** command too (e.g. the configured `lint`/`format` script, or a `.pre-commit-config`, `.golangci.yml`, `ruff`/`eslint`/`biome` config) - it runs once, in the final Test Execution phase (`test-all`), never between phases.
3. **Discover the compile command (REQUIRED).** Tests are written in every phase but only *executed* in the final Test Execution phase, so each task needs a command that proves the code builds **without running any test**. It MUST cover both production sources and test sources. Detect what the repo actually uses - for example `tsc --noEmit` (with spec files included in the tsconfig), `cargo test --no-run`, `go vet ./...` / `go test -run '^$' ./...`, `mvn test-compile` / `gradle testClasses`, `dotnet build`, or `pytest --collect-only -q` plus a configured typechecker (`mypy`/`pyright`) for Python. If the stack has no compile step, fall back to typecheck, collect-only, or a syntax check; if none of those exist, ask the user. Also capture a **list-only count command** when one exists (e.g. `pytest --collect-only -q`, `go test -list .`, `cargo test -- --list`) so per-task test counts can be verified statically. Verify the compile command actually reaches the test files - a command that only builds `src/` silently breaks this model - and record in the Gate Check Commands section whether it covers tests.

**Output contract - render these two sections verbatim into `tasks.md`** (the exact headings downstream phases reference):

---

## Test Coverage Matrix

> Generated from codebase, project guidelines, and spec - confirm before Execute. Guidelines found: [list files, e.g. `AGENTS.md`, `jest.config.ts` - or "none - strong defaults applied"].

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| [layer] | [unit/integration/e2e/none] | [depth target for this layer] | [glob or path pattern] | [command] |

**Coverage Expectation values** - set from guidelines first; use strong defaults when no guideline applies:

| Layer type | Strong default (no guideline) |
| ---------- | ----------------------------- |
| Domain / business-logic (service, use-case, domain model) | All branches; 1:1 to spec ACs; every listed edge case has a test |
| Route / controller / e2e / integration | All routes in scope: happy path + every listed edge case + error/failure paths |
| Repository / data-access | Key query paths + error handling; infer from existing repo tests |
| Entity / config / schema | none - compile/build gate only |

These defaults may exceed the current repo's depth. That is intentional - they are a **target**, not a reflection of what already exists.

*Example (filled in):*

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Service | unit | All branches; 1:1 to spec ACs; all listed edge cases | `src/**/__test__/*.spec.ts` | `yarn test:unit` |
| Repository | integration | Key query paths + error paths | `src/**/__test__/*.e2e-spec.ts` | `yarn test:e2e` |
| Controller/Resolver | e2e | All routes: happy + edge + error | `src/**/__test__/*.e2e-spec.ts` | `yarn test:e2e` |
| Entity / Config | none | - (compile/build gate only) | - | compile/build gate only |

## Gate Check Commands

> Generated from codebase - confirm before Execute.

> **Tests are written in every phase but executed only in the final Test Execution phase.** Gates between phases validate build/compile of src and test sources - they never run a test.

| Gate Level | Where it applies | What it proves | Command |
| ---------- | ---------------- | -------------- | ------- |
| `compile` | Every dev task (default) | src + test sources build; no test is executed | [compile command - must cover test sources] |
| `build` | Last task of each dev phase | Whole project builds, tests included, plus typecheck; no test is executed | [full build + test-compile + typecheck] |
| `test-unit` | Test Execution phase only | Unit tests pass | [unit test command] |
| `test-full` | Test Execution phase only | Integration / e2e tests pass | [integration + e2e commands] |
| `test-all` | Test Execution phase only (final task) | Full suite + lint pass; executed count reconciles with authored count | [all tests + lint] |

**Count command (optional):** [list-only command that counts declared test cases without running them, or "none - count by inspection"]
**Compile command covers test sources:** [yes - confirmed by <how> | no - ask user]

---

**Co-located tests:** Every task that creates or modifies a code layer with a required test type MUST include writing/updating those tests in the same task. Tests are NOT separate tasks. The tests must satisfy the layer's **Coverage Expectation** from the matrix - not merely exist.

| Task creates...                           | Done When must include...                                                                                          |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| Code layer with "unit" requirement        | Unit tests written satisfying the layer's Coverage Expectation (e.g., 1:1 AC mapping for domain logic; all listed edge cases covered) + compile gate passes (tests compile, not executed) |
| Code layer with "e2e" requirement         | E2E tests written satisfying the layer's Coverage Expectation (e.g., every route the task adds: happy path + edge + error paths) + compile gate passes (tests compile, not executed) |
| Code layer with "integration" requirement | Integration tests written satisfying the layer's Coverage Expectation + compile gate passes (tests compile, not executed) |
| Code layer with "none" requirement        | Compile gate passes                                                                                                |

**Authoring is never deferred; execution always is.** Writing tests in the task that creates the code is mandatory. Running them happens once, in the final Test Execution phase.

### 2. Break Into Atomic Tasks

**Task = ONE deliverable**. Examples:

- ✅ "Create UserService interface" (one file, one concept)
- ❌ "Implement user management" (too vague, multiple files)

### 3. Define Dependencies

What MUST be done before this task can start?

### 4. Create Execution Plan

Group tasks into ordered phases. Each phase depends on the ones before it; tasks execute sequentially within a phase.

**Choose phase seams deliberately.** During Execute, a worker runs whole phases (~7 tasks per sub-agent - see [sub-agents.md](sub-agents.md)), and one model tier and effort level applies to everything it runs. Place each phase boundary by these rules, in this order:

1. **Compile-safe order.** Every task leaves main and test sources compiling. For a removal or refactor, detach first, delete second: first rewire the shared code that still points at the target, while the target still compiles but is unreferenced; then delete the target and its tests; then config and docs last, because config keys are read by the classes being deleted.
2. **Work-type homogeneity.** One phase holds one kind of work: *judgement-heavy* (new behaviour, changed contracts, ambiguous or unverified library behaviour) or *mechanical* (deletions, renames and moves, config, docs). Never mix them - the worker's tier and effort apply to the whole phase.
3. **Size.** Target 5-8 tasks per phase, hard ceiling ~10 (≈1.5× the worker budget). Never split at an arbitrary task index, and never make one phase per task: execution is strictly sequential, so per-task workers add no parallelism and force every worker to reload the spec, design and gate commands. Leave a phase over ~10 only when its tasks are one tight dependency chain that cannot be split.
4. **Test Execution stays its own final phase.** It is never merged into a dev phase.

Record the result as a `**Worker profile**` line under each phase heading (see the template below), so the orchestrator reads the tier and effort from the file instead of re-deriving it.

*Worked example - a removal feature, 25 dev tasks:*

| Phase | Tasks | Worker profile | Content |
| ----- | ----- | -------------- | ------- |
| 1: Detach shared services | 5 | judgement | Rewire shared services that still call the target |
| 2: Detach API and callers | 8 | judgement | Change contracts, migrate callers off the target |
| 3: Delete | 6 | mechanical | Delete the target classes and their tests |
| 4: Config and docs | 6 | mechanical | Remove config keys and docs |
| 5: Test Execution | 3 | test-execution | Run the suites, reconcile counts |

That is four dev workers (two judgement, two mechanical), then a Test Execution worker, then the Verifier. Phases 1+2 (13 tasks) and 3+4 (12 tasks) are not merged: each pair exceeds the ~10-task ceiling, and the work type changes between phases 2 and 3.

**Always end with a reserved Test Execution phase (MANDATORY when any task has `Tests` other than `none`).** Dev phases write tests and gate on `compile`/`build` only. All test *execution* is unified in one final phase that depends on every dev phase:

| Task | What | `Gate` | `Tests` |
| ---- | ---- | ------ | ------- |
| T(n) | Run unit tests; triage and fix failures | `test-unit` | `run-only` |
| T(n+1) | Run integration/e2e tests; triage and fix failures (omit when the matrix has no integration/e2e layer) | `test-full` | `run-only` |
| T(n+2) | Run the full suite + lint; reconcile executed count with the sum of tests authored | `test-all` | `run-only` |

Name the phase `Test Execution` (it is always the LAST phase; `validate_tasks.py` enforces this). It is not a dev phase: it is excluded from the ~8-task delegation trigger and never packed into a batch with dev phases (see [sub-agents.md](sub-agents.md)). Each task here follows the Test Execution procedure in [implement.md](implement.md). When every task has `Tests: none`, omit the phase.

**Gate level per dev task:** `compile` by default; `build` for the last task of each dev phase. No dev task may use a `test-*` gate.

### 5. Validate Before Presenting (MANDATORY)

Before showing tasks to the user, run ALL three pre-approval checks. These are NOT optional - they are gates. If any check fails, restructure the tasks and re-run until all pass.

**Deterministic backing (run it, do not eyeball it).** `python3 <skill-dir>/scripts/validate_tasks.py <tasks-path-or-feature>` enforces the structural half of these checks so they cannot drift: it flags a `Where` that names multiple files (granularity smell, Check 1), a diagram edge with no matching `Depends on` within a phase and vice-versa (Check 2), a task missing its `Tests` or `Gate` field, a `Tests: none` to confirm against the matrix (Check 3), any dependency pointing to a later phase, a dev task gated on anything but `compile`/`build`, a `test-*` gate outside the final phase, a missing or non-final Test Execution phase, and a Gate Check Commands section without a `compile` command. A non-zero exit means restructure before presenting. The script checks structure; you still build the two tables below (the layer-to-test co-location judgment is yours). If no code-execution tool is available, run the checks by reading `tasks.md`.

**Check 1: Task Granularity** - verify each task is atomic (see Granularity Check section).

**Check 2: Diagram-Definition Cross-Check** - verify the execution diagram matches every task's `Depends on` field (see Diagram-Definition Cross-Check section). Build the cross-check table and include it in the output.

**Check 3: Test Co-location Validation** - verify every task's `Tests` field matches the **Test Coverage Matrix** generated above (see Test Co-location Validation section). Build the validation table and include it in the output.

**Output both tables with the tasks** so the user can see the validation results. Any ❌ means you MUST restructure before presenting - do not show failing tasks to the user and ask them to approve.

**Note on the generated matrix:** The two sections (`Test Coverage Matrix`, `Gate Check Commands`) are provisional - generated from codebase sampling or user input and included in this file for user confirmation as part of task approval. They become authoritative once the user approves the tasks.

### 6. ASK About MCPs and Skills

**CRITICAL**: Before execution, ask the user:

> "For each task, which tools should I use?"
>
> **Available MCPs**: [list from project or user]
> **Available Skills**: [list from project or user]

---

## Template: `.specs/features/[feature]/tasks.md`

```markdown
# [Feature] Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/[feature]/design.md`
**Status**: Draft | Approved | In Progress | Done

---

<!-- The two sections below are generated by step 1.5 of the Tasks process and filled in during task creation. Do not manually populate them - they are produced by the agent from codebase sampling. -->

## Test Coverage Matrix

[Generated in step 1.5 - see process above]

## Gate Check Commands

[Generated in step 1.5 - see process above]

---

## Execution Plan

Phases are ordered and run sequentially - each phase completes before the next begins, and tasks within a phase execute in order.

### Phase 1: Foundation

**Worker profile**: judgement | mechanical

Tasks that must be done first, in order.

```
T1 → T2 → T3
```

### Phase 2: Core Implementation

**Worker profile**: judgement | mechanical

Builds on the foundation.

```
T4 → T5 → T6 → T7
```

### Phase 3: Integration

**Worker profile**: judgement | mechanical

Bringing it all together.

```
T8 → T9
```

### Phase 4: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T10 → T11 → T12
```

---

## Task Breakdown

### T1: [Create X Interface]

**What**: [One sentence: exact deliverable]
**Where**: `src/path/to/file.ts`
**Depends on**: None
**Reuses**: `src/existing/BaseInterface.ts`
**Requirement**: [FEAT]-01

**Tools**:

- MCP: `filesystem` (or NONE)
- Skill: NONE

**Done when**:

- [ ] Interface defined with all methods from design
- [ ] Types exported correctly
- [ ] No TypeScript errors

**Tests**: [unit/e2e/integration/none - from coverage matrix]
**Gate**: [compile | build (last task of its phase) - from gate check commands]

---

### T2: [Implement Y Service]

**What**: [Exact deliverable]
**Where**: `src/services/YService.ts`
**Depends on**: T1
**Reuses**: `src/services/BaseService.ts` patterns

**Tools**:

- MCP: `filesystem`, `context7`
- Skill: NONE

**Done when**:

- [ ] Implements interface from T1
- [ ] Handles error cases from design
- [ ] Unit tests written for every Done-when criterion and listed edge case
- [ ] Compile gate passes: `[compile command from the Gate Check Commands above]` (tests compile, not executed)
- [ ] Test count: [N] test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: [Create Z Component]

**What**: [Exact deliverable]
**Where**: `src/components/ZComponent.tsx`
**Depends on**: T1
**Reuses**: `src/components/BaseComponent.tsx`

**Tools**:

- MCP: `filesystem`
- Skill: NONE

**Done when**:

- [ ] Component renders correctly
- [ ] Handles props from interface
- [ ] Follows existing component patterns
- [ ] Unit tests written for every Done-when criterion and listed edge case
- [ ] Compile gate passes: `[compile command from the Gate Check Commands above]` (tests compile, not executed)
- [ ] Test count: [N] test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T4: [Add A Feature to Y]

**What**: [Exact deliverable]
**Where**: `src/services/YService.ts` (modify)
**Depends on**: T2, T3
**Reuses**: Existing service patterns

**Tools**:

- MCP: `filesystem`, `github`
- Skill: `api-design`

**Done when**:

- [ ] Feature works per acceptance criteria
- [ ] Integration tests written for every Done-when criterion and listed edge case
- [ ] Build gate passes: `[build command from the Gate Check Commands above]` (last task of its phase; tests compile, not executed)
- [ ] Test count: [N] test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

**Commit**: `feat([scope]): [description]`

---

### T10: [Run unit tests and fix failures]

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T9
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `test-unit` command exits 0: `[unit test command from the Gate Check Commands above]`
- [ ] Executed count matches the sum of unit tests authored in dev phases (no deletions, no skips)
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T11: [Run integration/e2e tests and fix failures]

**What**: Execute the integration/e2e suites; triage and fix every failure. Omit when the matrix has no such layer.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T10
**Reuses**: Gate Check Commands (`test-full`)

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `test-full` command exits 0: `[integration + e2e commands from the Gate Check Commands above]`
- [ ] Executed count matches the sum of integration/e2e tests authored (no deletions, no skips)

**Tests**: run-only
**Gate**: test-full

---

### T12: [Full-suite run and count reconciliation]

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T11
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `test-all` command exits 0: `[all tests + lint from the Gate Check Commands above]`
- [ ] Executed count = total authored across all dev tasks; every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

Visual representation of task ordering. Phases run in sequence, and tasks within a phase run in order:

```
Phase 1 → Phase 2 → Phase 3 → Phase 4 (Test Execution)

Phase 1:  T1 ------→ T2 ------→ T3
Phase 2:  T4 ------→ T5 ------→ T6 ------→ T7
Phase 3:  T8 ------→ T9
Phase 4:  T10 -----→ T11 -----→ T12
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent (or batch worker) works one task at a time, in order.

**How phase-based execution works:**

At Execute, the agent counts total **dev-phase** tasks (the final Test Execution phase is excluded - it always runs last as its own batch) and packs dev phases into **task-budgeted batches** (~7 tasks
per worker, whole phases - the benchmarked sweet spot is ~20 tasks → ~3 workers). A **phase** is the
semantic/dependency unit; a **batch** is one or more *consecutive whole phases* assigned to one
worker. The cut only ever lands on a phase boundary - a phase is never split across workers. When
packing yields more than one batch (> ~8 tasks), the agent offers to dispatch batch sub-agents.
Batches run sequentially: each worker executes ALL its tasks in order, then reports a compact summary
before the next batch starts. This right-sizes the worker count by workload instead of by phase
count (one-per-phase is too fragmented; expensive and slow). See [sub-agents.md](sub-agents.md) for
the full model - packing algorithm, offer-then-confirm, worker payload, compact summary contract,
failure handling, and context sizing guidance.

When the whole feature fits a single batch (≤ ~8 tasks), execution happens inline in the main window
with no sub-agents spawned.

**The orchestrating agent's role during Execute:**
1. Count total tasks and pack phases into ~7-task batches - offer batch sub-agents if that yields more than one batch and the user accepts
2. Dispatch the next batch (to a worker, or execute inline)
3. Receive the compact batch summary
4. Update tasks.md with results
5. If the batch summary shows all tasks complete: proceed to the next batch
6. If a task failed: decide fix/escalate before dispatching the next batch

---

## Task Granularity Check

Before approving tasks, verify they are granular enough:

| Task                            | Scope         | Status       |
| ------------------------------- | ------------- | ------------ |
| T1: Create email input          | 1 component   | ✅ Granular  |
| T2: Add validation function     | 1 function    | ✅ Granular  |
| T3: Create form with all fields | 5+ components | ❌ Split it! |
| T4: Connect to API              | 1 function    | ✅ Granular  |

**Granularity check**:

- ✅ 1 component / 1 function / 1 endpoint = Good
- ⚠️ 2-3 related things in same file = OK if cohesive
- ❌ Multiple components or files = MUST split

---

## Diagram-Definition Cross-Check

Before approving tasks, verify the execution diagram is consistent with the task definitions. These are independent artifacts that can drift - the diagram is drawn for visual clarity while task bodies are written for precision. Both must agree.

For each task, check:

| Task | Depends On (task body) | Diagram Shows | Status |
| ---- | ---------------------- | ------------- | ------ |
| T[N] | [deps from body] | [deps from diagram arrows] | ✅ Match or ❌ Mismatch |

**Rules:**

- Every `Depends on` in a task body must have a corresponding arrow in the diagram.
- Every arrow in the diagram must correspond to a `Depends on` in the target task's body.
- A task must never depend on a task in a later phase - dependencies point backward or within the same phase only.

---

## Test Co-location Validation

Before approving tasks, verify EVERY task's `Tests` field is consistent with the **Test Coverage Matrix** generated above. This is a hard gate - tasks that fail this check MUST be fixed.

For each task, check: does the task create or modify a code layer that has a required test type in the coverage matrix? If yes, the task's `Tests` field MUST match.

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| ---- | --------------------------- | --------------- | --------- | ------ |
| T[N]: [name] | [layer from coverage matrix] | [test type] | [task's Tests field] | ✅ OK or ❌ VIOLATION |

**Rules:**

- "Tested in another task" is NOT a valid justification for `Tests: none`. That is test deferral - the exact anti-pattern this validation prevents. (Deferring test *execution* to the final Test Execution phase is not deferral of testing; deferring test *authoring* is.)
- Tasks in the final Test Execution phase use `Tests: run-only`; they create no code layer and are exempt from this table.
- `Tests: none` is only valid when the coverage matrix says "none" for that code layer.
- If a task creates MULTIPLE code layers (e.g., service + controller), use the HIGHEST test type required by any of them.
- Any ❌ VIOLATION → restructure the task to include its required tests before proceeding.

**Resolving compilation dependencies:**

Tests are only *compiled* between phases and *executed* in the final Test Execution phase, so a task's tests no longer need to be runnable when the task is done - they need to **compile** and be authored in the task that creates the code. A controller whose e2e tests need module wiring to run can write those tests in its own task; the wiring only has to exist by the Test Execution phase.

Restructure only when the tests **cannot compile** without a later task (e.g., they import a type or fixture that does not exist yet):

1. **Merge forward:** Move the uncompilable tests into the earliest task where they compile.
2. **Merge backward:** Absorb the blocking dependency into the current task so the tests compile.

Never defer authoring to a separate "write tests" task. The goal: every task produces code whose tests exist, compile, and are traceable to its Done-when criteria.

---

## Tips

- **Phases are ordered** - Each phase completes before the next; tasks run in order within a phase
- **Write everywhere, run once** - Tests are authored in every dev phase, executed only in the final Test Execution phase; between phases the gate is compile/build
- **Reuses = Token saver** - Always reference existing code
- **Tools per task** - MCPs and Skills prevent wrong approaches
- **Dependencies are gates** - Clear what blocks what
- **Done when = Testable** - If you can't verify it, rewrite it
- **Requirement ID = Traceable** - Every task traces back to a spec requirement
- **One commit per task** - Plan the commit message format in advance

---

## Task Verification Standards

Every task MUST follow the `Done when` + `Tests` + `Gate` fields defined in the **Task Breakdown** template above. Each `Done when` entry must be specific, testable (binary pass/fail), and reference the gate command from the `Gate Check Commands` section (`compile`/`build` for dev tasks; `test-*` only in the Test Execution phase). Include the expected declared test count to prevent silent deletions; the Test Execution phase reconciles it against the executed count. Dev-task Done-when lines never say "tests pass" - tests are not executed there.
