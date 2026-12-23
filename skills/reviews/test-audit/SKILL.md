---
name: test-audit
description: Use when reviewing test quality or cleaning up tests, within a focused scope or an entire suite.
---

# Test audit

Optimize for confidence and useful feedback at justified cost. Preserve meaningful contracts. Treat suspicious test shapes as leads requiring investigation rather than deletion verdicts.

## 1. Set scope and authority

Use the user's existing instructions to determine scope and mode:

- **Audit:** Inspect, review, or recommend without editing.
- **Cleanup:** A request to clean up, prune, repair, or implement findings authorizes scoped test and test-support edits. Inspect first, then continue without asking for approval already given.
- **Campaign:** For all tests in a repository, monorepo, or subsystem, read [references/campaign.md](references/campaign.md). Use its exhaustive inventory and batch sequence with the criteria below. Campaign defines completeness; audit versus cleanup still determines editing authority.

For a bare invocation without a task, default to audit. Review the complete requested scope. Distinguish out-of-scope, unreviewed, and reviewed-but-blocked work. Continue independent work when a consequential decision is unresolved; ask only about the affected boundary.

Keep product behavior, public APIs, dependencies, CI gates, and coverage thresholds outside test cleanup unless separately authorized. Propose product fixes and production simplifications separately. Follow existing authorization for commits and publication.

Complete when the mode, in-scope tests, exclusions, and editing boundary are identified.

## 2. Discover the project and baseline

Read applicable root and scoped instructions, then actively delegate separable discovery through /swarm. By default, launch three read-only subagents in parallel:

- **Test inventory:** Read manifests, runner configuration, CI definitions, and engineering docs. Map test files, shared support, discovery, routing, and commands.
- **Production behavior:** Trace production owners, entry points, callers, and dependency contracts behind the tests.
- **Test value:** Inspect assertions, overlapping tests, and maintenance costs. Return evidence for repair, consolidation, and deletion candidates.

Give each subagent the scope, applicable instructions, and Step 3 criteria. Require file references, evidence, and unresolved questions. The parent reconciles results into one inventory and ledger and owns final decisions, edits, and validation. Use fewer subagents for narrow scopes or limited capacity. If delegation is unavailable or prohibited, follow /swarm's disclosed fallback: work sequentially and record it.

Identify unit, component, integration, contract, end-to-end, visual, property, architecture, and tooling tests actually present, including colocated tests and embedded examples executed by CI. Record shared fixtures and cross-package consumers. Exclude generated or vendored files only with a stated reason; inspect their generators or owning tests when relevant.

Record the starting revision and working-tree state when available. Run the relevant baseline commands before editing, using the same environment and selection intended for final validation. For this baseline and for the final runs, record each suite's duration from an uncached run, and its slowest files where the runner reports them. Distinguish test duration, wall time, and CI job time. Measure expensive new setup, a suspected slowdown, or a performance claim separately. Distinguish product failures, flaky results, infrastructure failures, skipped tests, and tests not run. Investigate pre-existing failures while preserving meaningful coverage. Continue static inspection and independent work when execution is unavailable.

Complete when discovery results are reconciled and the requested scope has an inventory, discovered commands, and baseline results or explicit execution limits.

## 3. Evaluate and record decisions

Use the [candidate patterns](#candidate-patterns) to prioritize inspection. Read each test's setup, assertions, parameter rows, relevant production paths, and overlapping coverage. Investigate callers, dependency contracts, CI routing, and history as needed. Apply /principle-test-behavior-not-implementation, which owns the test-quality criteria, through these questions. For each test, determine:

1. **Contract:** What observable behavior, invariant, or independent requirement does it protect?
2. **Regression:** What credible incorrect implementation would make it fail, and do its assertions detect that failure?
3. **Independence:** Can its expected result disagree with the implementation, or does the test manufacture both sides?
4. **Boundary:** Does it exercise a public interface or stable boundary suitable for the contract? Which behavior-preserving implementation changes should leave its assertions passing?
5. **Distinct contribution:** What useful fault detection, diagnosis, or executable documentation does it add beyond remaining tests?
6. **Feedback and cost:** Are its intent and failures clear? Does its useful feedback justify its execution and maintenance cost?

Use requirements, documented interfaces, bug history, protocol rules, worked examples, and established caller expectations as evidence. Formal specifications are useful evidence, not a prerequisite for useful coverage. Missing documentation or history leaves uncertainty. If the intended behavior cannot be established, retain the test pending clarification and mark it unresolved.

Prefer the lowest-cost stable boundary that can expose the failure. Keep pure rules close to their implementation through stable interfaces; keep integration tests for wiring, serialization, storage, lifecycle, and transport risks that isolated tests cannot reach. Keep critical workflows at the user boundary. Choose one primary owner per contract, while preserving distinct value at other layers. Assert only properties required by the contract; test setup may adapt when construction changes.

Use existing dependency seams to control collaborators. Prefer practical real implementations or maintained fakes over mocks. Verify that doubles honor the dependency contracts the test exercises, and identify integration or contract evidence for simulated behavior. Exercise the production behavior under test rather than supplying it through a double.

Retain snapshots, source inspections, exact text, geometry, call ordering, slow tests, and mocks when they independently protect an intentional contract, such as an accessible interaction, wire format, visual baseline, architecture rule, package surface, or migration. Distinguish verifying a published export contract from mechanically copying the current export list. Lack of internal callers alone does not establish that a public export is obsolete.

Maintain a concise ledger of value, decisions, and evidence before editing. Group cases only when their evidence and decision match; split parameter rows with different rationales. Record skipped or disabled execution separately from value.

| Test or parameter cases | Contract / credible failure | Decision | Value and surviving evidence | Validation |
| ----------------------- | --------------------------- | -------- | ---------------------------- | ---------- |

Use these decisions:

- **KEEP:** Retain useful, distinct feedback at justified cost.
- **REPAIR:** Preserve the contract while fixing assertions, setup, determinism, clarity, cost, or the exercised boundary.
- **CONSOLIDATE:** Move necessary cases into a named surviving suite before removing duplication.
- **DELETE:** Remove tests with no justified contribution once evidence establishes that no meaningful contract is lost or an identified surviving test already protects it.
- **UNRESOLVED:** Preserve existing coverage; state the missing evidence or decision.

For DELETE and CONSOLIDATE, identify the exact surviving proof and compare inputs, negative cases, assertions, integration paths, and execution in CI. Alternatively, explain why the test protects no meaningful contract. Inspect history when available; record its absence honestly. Overlapping names, setup, executed lines, pattern matches, and a green suite after deletion do not establish redundancy.

For REPAIR, identify the test defect, the useful feedback the repair restores, and evidence appropriate to that repair. Existing assertions may remain unchanged. If a refactor breaks a test, check for a real behavior change first. If the contract still holds, fix the test rather than preserving the old implementation.

Complete when every in-scope test or distinct case group has a decision and evidence. In audit mode, proceed to Step 6 with recommendations; in cleanup mode, continue below.

## 4. Apply cleanup by behavior

Group edits by the behavior or subsystem that owns them. Transfer unique cases before deleting their old home. When cases repeat the same steps with different inputs, share the steps and keep each distinct scenario visible. Choose table-driven cases or shared fixtures for readability and stable setup rather than line reduction alone, and prefer a shared fixture over another boot.

Repair the recorded test defects. Fix flakiness at its cause while preserving assertions and meaningful scenarios; retries are not a substitute for that repair, and a longer timeout only buys time until the repair lands. The fix must hold on very slow and very fast machines, so wait on the real completion condition, not elapsed time. In asynchronous end-to-end tests, wait for the required observable state using the harness's bounded wait; an action returning does not prove its downstream work completed.

Before replacing a fixture or double, check which failures the replacement would miss. For example, a fixed answer can hide a caller dropping an argument. Check the relevant inputs instead of copying the implementation. Before regenerating a snapshot that fails in CI, reproduce the mismatch on the failing job's OS and runtime.

Remove obsolete setup from the tests you change, and newly unused fixtures, imports, snapshots, helpers, and setup. Preserve support used by other packages. Keep test discovery and existing CI routing correct when moving tests; do not weaken gates or quarantine tests to make the result green.

For any new or rewritten test, answer the value questions in Step 3, then ask what wrong implementation would still pass. Review the existing cases for that behavior as a group first, and treat nearby code as an example, not a template. Extend an existing test before adding a new one, and add a layer only for a distinct failure existing coverage misses. Skip runtime assertions that only repeat a type guarantee. If a test needs many internal mocks, try the next public interface or propose a design change before adding scaffolding. For a bug regression, demonstrate failure on the pre-fix behavior for the intended reason where feasible, then success after the fix. If that cannot be run, record the unverified claim.

Complete when every authorized decision is applied or explicitly blocked, unique cases have an owner, and obsolete setup in changed tests and newly unused support are removed without affecting shared consumers.

## 5. Validate preservation

Keep files stable during validation. Finish or stop the relevant run before editing its inputs, preserving unrelated processes and working changes.

1. Run the smallest affected suite, then relevant sibling and cross-package consumers and repository-required gates. Use commands discovered from the project.
2. Confirm moved tests are discovered and executed, and meaningful parameter cases remain represented. Where a removed source scan or plan assertion guarded a script or command, exercise its owning executable or dry run.
3. Delegate the preservation comparison through /swarm to a subagent that did not propose the affected changes, using Step 2's fallback when needed. Compare the original contracts and cases against surviving assertions, and look for paths the production code never reaches and assertions that cannot fail. Check unique inputs, errors, boundary cases, security, accessibility, ordering, interactions, integration paths, and CI environments where applicable. Restore missing contracts at their appropriate owner.
4. Validate repairs against their recorded defects. For high-risk or ambiguous assertions, use a focused negative control or small temporary mutation to show that the retained test catches the intended failure. Work in isolation and restore only the changes made for that check, preserving user edits. Do not require exhaustive mutation testing for routine cleanup.
5. Run applicable formatting/static checks and inspect the final diff for accidental scope expansion, dead support, weakened assertions, and configuration changes. Before completing removal batches, run the project's existing unused-file, export, and dependency checks where available. Inspect findings against shared consumers and published contracts; report unavailable checks and propose production or public API removals separately.

Reconcile baseline and final results. Report commands, test selection, outcomes, and unavailable environments accurately. Cached results do not prove newly edited tests ran. Stop optional validation once concrete risks are addressed and required gates are satisfied.

Complete when every affected contract has surviving evidence or a recorded unresolved gap, and every required check has a result or explicit execution blocker.

## 6. Report

State whether the result is a read-only audit, completed cleanup, or partial work. Summarize decisions and representative findings; provide the complete ledger for exhaustive campaigns without pasting every KEEP into the chat. Include:

- Scope and inventory reconciliation, including exclusions and unresolved items.
- Deleted or consolidated tests and what protects their contracts now.
- Repaired tests and retained false positives worth explaining.
- Baseline versus final validation, durations, slowest files, failures, skipped or unexecuted checks.
- Product defects or production simplifications requiring separate work.

Report review coverage separately from execution results. Test counts and line reductions do not prove safety.

Complete when the user can distinguish completed work from unresolved decisions and unverified claims. Claim completed cleanup only when every in-scope test is reviewed and every authorized decision is handled. Unresolved decisions make cleanup partial; qualify execution limits separately.

## Candidate patterns

Search for these leads, then apply Step 3 before deciding:

- Expected values computed by the same code under test, or read from an input that code can change; assertions comparing a declaration with a copy of itself.
- Mocks or fixtures that supply the behavior or result the production path should produce.
- Persistence asserted against a store path the production code never writes.
- Capability flags asserted instead of the promised delivery or acknowledgement.
- Assertion-free execution with no meaningful success/failure contract; account for implicit assertions such as "does not throw."
- Source scans, snapshots, whole-object comparisons, counts, private calls, or incidental copy that detect edits without identifying a broken contract.
- Duplicate cases or layers with no distinct value.
- Tests that exercise helpers while missing the real entry-point wiring.
- Negative tests that pass because an earlier, unrelated guard rejects the input.
- Broad assertions that cannot distinguish the intended result from a meaningful failure.
- Timing sleeps, shared mutable state, test ordering, uncontrolled clocks or randomness, and leaked resources.
- Test-only exports or hooks, obsolete fixtures, skipped suites, and disabled assertions.
- Names that promise behavior the input and assertions never exercise.
- Opaque setup or failures, expensive execution, or frequent maintenance with little useful feedback.

## Provenance

Adapted from OpenClaw test-audit and its campaign workflow. Before updating upstream material or attribution, read [UPSTREAM.md](UPSTREAM.md) for source revisions, license, and local adaptations.
