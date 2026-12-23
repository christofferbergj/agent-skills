---
name: everystate
description: "Use to run everystate, a TLA+ model checker that needs no Java: model-check a contract or design where several devices, tabs, or writers interleave or a rule says what must eventually happen, also before the code exists; or check a recorded run of the real system against a spec with `everystate conform`. For a chart of the states, use statechart."
---

# Everystate

A model checker tries every order of steps in a small model of a design. It checks the model, not the code, so it adds the most where a check of the real code is weakest: several devices, tabs, or writers that interleave, a rule about what must eventually happen, and a contract whose code does not exist yet. No concurrency is needed for the order to matter: one client calling a workflow whose records move through guarded statuses can break a promise by the order and combination of its calls, such as matching two invoices against one receipt. It replaces no check of the real code. Whether one function is right for every input is a question for a property test or a verifier that runs on the code.

`everystate` is a TLA+ model checker in one binary, without Java. It reads ordinary `.tla` specs and TLC `.cfg` files, and it keeps TLC's output and exit codes.

## Run

Work in a scratch folder outside the repo. Pin the version in every command, so that a rerun uses the same checker:

```sh
npx -y everystate@0.4.14 Spec.tla                    # reads Spec.cfg beside it
npx -y everystate@0.4.14 -config Rung.cfg Spec.tla   # another configuration of the same spec
npx -y everystate@0.4.14 -json Spec.tla              # the result as one JSON object, the last line of stdout
```

| Exit            | Meaning                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| --------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0               | Every reachable state was checked, and no rule broke.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| 10              | An assumption or postcondition is false or cannot be evaluated.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| 11              | Deadlock: a state has no next step. Set `CHECK_DEADLOCK FALSE` when stopping there is a correct end.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| 12              | An invariant or an invariant part of a `PROPERTY` (such as `[]P`) broke, or a finite temporal counterexample completed during the search.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| 13              | Another `PROPERTY` broke, such as an "eventually" rule or a rule about steps.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| 150, 151        | The spec does not parse or reuses a name in scope, such as a parameter with a definition's name, or the `.cfg` is wrong, such as `INIT` given twice, or neither `INIT` nor `SPECIFICATION` for a module with variables. As in TLC, an invariant or `PROPERTY` that is constant is decided before the search: `TRUE` is not checked, and anything else, such as `FALSE`, gives 151.                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| 77              | A `PROPERTY` holds of every behaviour, such as `\A d \in Devices : <>P` on a rung where `Devices` is empty, and the checker refuses it.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| 1               | The command line is wrong, such as an option the checker does not know.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| 75, 14, 76, 255 | The checker could not evaluate the spec. The message names what failed, and the code is TLC's for that error: 75 in most places, 76 for an error in an invariant after the first state, 14 for a failed `Assert` in an action, and 255 when a standard operator such as `Head` fails in an action or the error is in an "eventually" rule, which stops the check before a deadlock or a broken invariant found later, or in the same initial state. Inside a function value, such as `[i \in S \|-> Head(s)]` in a variable's next value, the error can give 75 in place of 14 or 255. So can an error in an "eventually" rule in an initial state, when checking the initial states again raises another error, such as one in an invariant. With `-Xmx`, 255 and an `OutOfMemoryError` line mean the run passed the memory limit. |

The JSON object has `status`, and the state counts once the search has run. On a broken rule it also has `trace`, the `{action, state}` steps that reach the break. `name` gives the broken rule. When a counterexample breaks several "eventually" rules, `name` is the first of them in the `.cfg`, and the text output names them all.

Three common mistakes give exit 75 in an action. The last two give 76 in an invariant after the first state:

- An action leaves a variable without a next value. Name the variable in the action, or in its `UNCHANGED`.
- A `.cfg` boolean is `TRUE` or `FALSE`. In a constant, the checker reads `true` as a model value, and the run stops where the spec uses it as a boolean. After `CHECK_DEADLOCK`, `true` is a `.cfg` error, exit 151.
- Comparing values of different types, such as `1 = "done"`, is an error, as in TLC. Give each variable one type in every state.

Keep the state space finite, and bound a run with `-Xmx4g` when the model might not be finite: the checker has no memory limit of its own, and the prebuilt binary stops past that size with exit 255 and an `OutOfMemoryError` line that names the limit. A safety check can discard expanded states and reconstruct a counterexample from its steps. A graph dump and specs whose steps have side effects keep the states in memory, and some temporal properties do too. Use one worker for small models. On a larger safety search, `-workers auto` uses the available cores and gives the same verdict. For a larger model, `-simulate num=10000` checks random behaviours, and a pass then covers only the behaviours it generated. `npx -y everystate@0.4.14 pcal Spec.tla` translates a PlusCal algorithm in the module.

The npm package runs a prebuilt binary on macOS and Linux for x64 and arm64, and on Windows for x64. Elsewhere it falls back to WebAssembly, which gives the result only as the JSON object on the last line of stdout, with no text report, refuses `-simulate`, `-workers`, `-lncheck`, `-Xmx`, and `pcal` with exit 1 and `test` with exit 2, and leaves `trace` out of the JSON. On WebAssembly, run each `.cfg` on its own in place of `test`, and run the other refused options and `pcal` where the prebuilt binary runs.

To run every `.cfg` of the ladder that [step 2](#build-a-model-you-can-trust) writes at once, list each rung in a JSON manifest with the outcome it must end in, and pass the manifest to `test` with `--format jsonl`. `expect` is `ok` by default, `safety` for a rung that must end with exit 12, `liveness` for 13, or `exit:N`. `test` prints one JSON line for each rung, with `expected`, `got`, `pass`, and the `log` file that holds its report and trace, then a `summary` line, and exits 0 only when every rung ended as expected:

```sh
npx -y everystate@0.4.14 test --format jsonl ladder.json   # [{"spec": "Spec.tla"}, {"spec": "Spec.tla", "cfg": "Rung.cfg", "expect": "safety"}]
```

## Build a model you can trust

1. **Write the model from the contract.** Take the steps from whatever states the promise: an API contract, a protocol, or the code. Write one variable for each piece of state that a rule is about, and one action for each step that can interleave with another. On each action, write a comment that names the endpoint, message, or function it stands for. One step in the model must be one indivisible step in the system: a read and then a write are two actions, unless a lock or a transaction makes them one. Include the failures: a lost message, a timeout, a retry, a crash. Done when every action names what it stands for.
2. **Give each assumption its own constant.** An assumption is anything the contract leaves open or the system may not do, such as "the server rejects a stale write" or "a rejected client retries". Write one `.cfg` for each combination worth a question. These configurations are the **ladder**, and each one is a rung. Constants also bound the model: two or three devices and three retries show most design bugs. Done when no action has an assumption fixed inside it.
3. **State the rules.** Write a type invariant first, because it catches mistakes in the model. Then write each promise as an `INVARIANT` for "never", or as a `PROPERTY` for "eventually", which needs fairness in `Spec`. For a workflow whose records move through statuses, add the `PROPERTY` that every record reaches a final status, which finds a record that can get stuck, and set `CHECK_DEADLOCK FALSE`: a finished workflow has no next step, so otherwise the check can stop with exit 11 at a finished state before that property is checked. Keep each rule as the contract states it: a rule that breaks on a rung is a finding about that rung's assumptions. Done when the type invariant is in every `.cfg`, every promise is an `INVARIANT` or a `PROPERTY`, `Spec` has fairness for each `PROPERTY`, and a workflow's `.cfg` files have the final-status `PROPERTY` and `CHECK_DEADLOCK FALSE`.
4. **Reproduce a known finding first.** When the system has a known bug, or another check has a finding, name the rung on which the model must show it, and run that rung before any other. A model that cannot show what is known to be true is wrong. Done when the named rung gives the known finding's exit code and trace, or the report says that nothing was known.
5. **Keep a control for each promise.** A control is a rung on which that rule must break, with exit 12 or 13 as the table says. A rule that has never broken proves nothing. Done when every promise has a control and you have seen that rule break on it.
6. **Run every rung.** `test` runs them all against their expected outcomes, as [Run](#run) shows. Retell each trace as a short story in the system's words, and check each of its steps against the contract or the code: either the system can take the step, or the model allows a step that the system cannot take. Change the model only to remove such a step, never to make a rule pass. Done when every rung has an exit code and every trace has that verdict.

## Replay on the real system

A finding is **model-level** until the real system has **replayed** it. Two replays close the gap, one from each side.

**A trace from the model.** Drive the real system through the trace, one step for each action, as a test or a live repro. If the system does not end where the trace ends, the model is wrong until you show that it is not.

**A run from the system.** Record a real run, and ask whether a rung allows it:

```sh
npx -y everystate@0.4.14 conform -trace run.jsonl -config Rung.cfg Spec.tla
```

| Exit   | Meaning                                                                                                                                                |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 0      | The run is a behaviour of this rung.                                                                                                                   |
| 20     | It is not. The report names the first line that the spec cannot match, the closest step that the spec allows, and what differs.                        |
| 12     | The rung allows the run, and the run breaks one of the rung's invariants.                                                                              |
| 13     | The rung allows the run, and the run breaks a `PROPERTY` of the rung that is a rule about steps, such as `[][A]_v`, or a predicate on the first state. |
| 21, 22 | The trace is malformed, or the checker tracked too many candidate states to give a verdict.                                                            |

Exit 20 says that the system and the model differ at that line. When the report carries a hint, follow it first, as [the options](references/conform.md) say. If the mismatch remains, decide against the system which of them is wrong. When a stand-in for the system made the run, such as a mock or a local fake, the line is where the stand-in and the contract differ. Exit 12 or 13 says that the real system took a path that breaks the rule on this rung. On a control, that is the finding replayed, and the report's advice to fix the model does not apply. Exit 0 covers the runs you recorded, on the variables you logged. When a partial trace matches both safe and unsafe states, the command exits 0 with a note about the undecided rule, and exits 12, or 13 when the rule is a `PROPERTY`, once a later line rules the safe states out. Log the missing values or model-check that rule. A finite trace cannot establish an "eventually" rule: a pass names each one in a note, and the model checker covers them.

To record a run, write a trace, or pick a `conform` option such as `-hidden`, read [the trace format and options](references/conform.md).

## Worked example

`references/example/Sync.tla` models two devices that save one shared note. `CheckVersion` and `Retry` are its assumptions, and its three `.cfg` files are the ladder. Run these in a copy of the folder to see each result.

| Arguments after `npx -y everystate@0.4.14`                             | Exit | What it shows                                                                     |
| ---------------------------------------------------------------------- | ---- | --------------------------------------------------------------------------------- |
| `Sync.tla`                                                             | 0    | Both promises hold when the server checks versions and a rejected device retries. |
| `-config NoCheck.cfg Sync.tla`                                         | 12   | The control for `NoLostEdit`: the second save overwrites the first.               |
| `-config NoRetry.cfg Sync.tla`                                         | 13   | The control for `EventuallyAllSaved`: a rejected device never saves.              |
| `conform -trace run-ok.jsonl Sync.tla`                                 | 0    | A recorded run with one rejected save and a retry is allowed.                     |
| `conform -trace run-stale-accepted.jsonl Sync.tla`                     | 20   | Line 5: the system accepted a stale save that the contract rejects.               |
| `conform -trace run-stale-accepted.jsonl -config NoCheck.cfg Sync.tla` | 12   | The same run is the `NoCheck` rung's lost edit, replayed on the real system.      |

## Cross-check with TLC

Before relying on a pass or reporting a finding, check the same spec and `.cfg` with TLC through /statechart. Compare verdicts and state counts. For a broken liveness property, pass `-lncheck final` to everystate to match /statechart's end-of-search check, or compare only the verdict. The two checkers can otherwise stop at different points in the search.

/statechart uses TLC 2.19. Everystate 0.4.14 follows TLC's 6 November 2026 development build, which changed the precedence of `SUBSET`, `UNION`, and `DOMAIN`. If a spec parses differently, put parentheses around the intended expression and rerun both. Report a remaining disagreement with the TLC version and use TLC's result for that version.

## Report

Give the person who decides:

- what the model stands for, and where its steps came from;
- each rung with its constants and its exit code, and which rungs are controls;
- each finding as steps in the system's words, marked model-level or replayed, with how you replayed it;
- the bounds, the assumptions, and what the model leaves out, because a pass covers the model at those bounds and nothing more;
- whether TLC agreed, or that you ran no cross-check.

A model that must guard the code after this task is a lasting check. `/create-formal-verification-skill` builds one, and only the user can start it, so name that command for them.
