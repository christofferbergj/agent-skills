# The trace format for `everystate conform`

## Record a run

Write one JSON line for each step of the model, at the place where the step takes effect, with the model's action and variable names. Two places work:

- **In the system.** A small function appends `{action, params, state}` to the file that an environment variable names, and does nothing when the variable is unset. Call it in the code where each step takes effect.
- **In a client.** A test or a script drives the system and writes one line for each response, with the values that the response shows. A client cannot see a step inside the system, such as a timeout or a lost message, so check its log with `-hidden`.

Write the lines in the order in which the steps happened. With several processes, write through one ordered log, or log each process on its own and check each log with `-hidden`.

Log the variables that the promise is about, and name the action. The fewer variables a line holds, the more runs conform.

## A line

A trace is JSON Lines, or one JSON array of the same objects. `example/run-ok.jsonl` is a trace of `example/Sync.tla`.

| Key      | Meaning                                                                                                                     |
| -------- | --------------------------------------------------------------------------------------------------------------------------- |
| `action` | The name of the spec action that happened. Without it, any action can match.                                                |
| `params` | The action's arguments, in order as `["d1"]` or by name as `{"d": "d1"}`, for an action `Save(d)` under `\E d \in Devices`. |
| `state`  | The values of some or all variables after the step. A variable that the line leaves out can have any value.                 |

The checker ignores other keys, such as `ts` and `msg`, and it ignores a line with neither `action` nor `state`. So the observations can sit in an ordinary structured log. The first observation is the initial state. When the first observation names an action, the checker takes the initial state as not logged.

## Values

The checker reads each JSON value by the type that the spec's value has.

| JSON                        | Matches the TLA+ value                                                                                                       |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `true`, `3`, `"abc"`        | The boolean, the integer, the string.                                                                                        |
| `"d1"`                      | Also the model value `d1`.                                                                                                   |
| `[1, 2]`                    | The sequence `<<1, 2>>` in that order, or the set `{1, 2}` in any order.                                                     |
| `{"a": 1}`                  | The record `[a \|-> 1]`, or a function such as `[d \in Devices \|-> ...]` whose keys are strings, model values, or integers. |
| `{"d1": "saved", "...": 0}` | A record or a function with at least that entry. Use it when one process logs only its own entry.                            |
| `null`, `1.5`               | Nothing.                                                                                                                     |

`[]` matches both `<<>>` and `{}`.

## Options

| Option           | Meaning                                                                                                                                                                                                                                                                                                                                                                    |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `-config FILE`   | The rung to check against. The default is the `.cfg` beside the spec.                                                                                                                                                                                                                                                                                                      |
| `-hidden N`      | Up to N steps that the log does not show can happen before each observation. The default is 0: the log shows every step.                                                                                                                                                                                                                                                   |
| `-stutter`       | An observation without `action` can be a snapshot of a state that did not change. Use it for a log that samples state.                                                                                                                                                                                                                                                     |
| `-behavior`      | Also print one full behaviour of the spec that matches the trace, with the variables that the log leaves out.                                                                                                                                                                                                                                                              |
| `-json`          | The result as one JSON object, with `status` and, on a mismatch, `line`, `lastMatched`, `nearest`, `enabled`, and, when the checker has advice, `hints`. A broken rule has status `invariant` or `property`, with `name` and `line`. Read `notes` when a partial observation leaves a rule undecided; `notes` also names the "eventually" rules that a trace cannot check. |
| `-limit N`       | The cap on the spec states that the checker tracks at once. The default is 100000, and exit 22 says that the run reached it.                                                                                                                                                                                                                                               |
| `-noconstraints` | Ignore the rung's `CONSTRAINT` and `ACTION_CONSTRAINT` bounds, for a run that the report hints went past one.                                                                                                                                                                                                                                                              |

When the report hints that `-hidden` or `-stutter` would make the trace match, the log misses steps or repeats them. Fix the logging first, and loosen the check only when the log cannot show the step. When it hints that a matching state is outside a bound, rerun with `-noconstraints`.
