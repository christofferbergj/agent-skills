# Library architecture

This repository owns one skill library, combining upstream adaptations with local workflows. Skills are grouped by task under `skills/<category>/<skill-name>/`, rather than by author. The [usage guide](usage.md) explains which workflow to choose; each `SKILL.md` defines its behavior.

## Sources and adaptations

| Source                                                                       | What it contributes                                                                                                       |
| ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| [Matt Pocock's skills](https://github.com/mattpocock/skills)                 | Interviews, domain modeling, specs, tickets, implementation, and shared engineering workflows.                            |
| [Lauren Tan's Pstack](https://github.com/cursor/plugins/tree/main/pstack)    | Task playbooks, design and coding principles, evidence requirements, and specialist helpers.                              |
| [Cursor's Thermos](https://github.com/cursor/plugins/tree/main/thermos)      | Independent correctness and maintainability review rubrics.                                                               |
| [OpenClaw](https://github.com/openclaw/openclaw)                             | The source material adapted into `test-audit`.                                                                            |
| [Emil Kowalski's skills](https://github.com/emilkowalski/skills)             | Web UI craft: building, reviewing, and auditing motion, gestures, and interface polish.                                   |
| [Oliver Cederborg's addystack](https://github.com/olivercederborg/addystack) | The cross-model review loop, lettered next options, reply layout, and the T3 project coordinator, taken as principles.    |
| [Theo Browne's tstack](https://github.com/t3dotgg/tstack)                    | The council, one review from each model maker the session can run.                                                        |
| [Caldo's skills](https://github.com/caldoai/skills)                          | The whole-codebase refactor in `untangle-codebase` and the test pruning in `prune-tests`.                                 |
| [Hugo Richard's pr-writing](https://github.com/HugoRCD/hr-folio)             | Evidence by kind of change, honesty rules, and the ELI5 in `pr`, taken as principles.                                     |
| [Matt Carey's everystate](https://github.com/mattzcarey/everystate)          | Running a TLA+ model check without Java and checking a recorded run against a spec, in `everystate`, taken as principles. |

These are owned adaptations, not live mirrors. Oliver's, Hugo's, and Matt Carey's skills are the exception: `review-loop`, `next-options`, `reply-shape`, and `coordinator` are first-party skills built on Oliver's ideas, `pr` takes Hugo's beside Matt Pocock's template, `everystate` is a first-party skill built on Matt Carey's, and maintenance reviews their changes for ideas worth adopting rather than for text fidelity. Local changes translate Cursor-specific execution into supported host tools, preserve explicit user entrypoints, bound delegation, and connect shared artifacts and principles. First-party skills such as `principles` supply integration behavior. Each derived skill's `UPSTREAM.md` records its exact source, imported and reviewed revisions, local adaptations, and decisions; its `LICENSE` retains the upstream notice. Additional inherited credits stay with their owning skill.

Skills keep their upstream names. The [adaptation contract](../skills/agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) sets when a rename is allowed, and each mapping records its reason, such as Matt's `prototype` becoming `design-prototype` beside Emil Kowalski's separate `prototype`, or Pstack's `poteto-mode` becoming `pstack-mode`. The [catalog](../skills/agents/maintain-skills/catalog.json) records each mapped suite's mappings and exclusions, and Matt's upstream stages; Pstack's [suite index](../skills/agents/pstack-mode/suite.json) owns its mapping. Personal and course-specific Matt skills, explicit user retirements, and Pstack's dormant Benny service workflows remain excluded. Emil Kowalski publishes new skills at [aiforui.dev/skills](https://aiforui.dev/skills). `maintain-skills` checks that page for them and imports a new skill only when the skill is useful to the owner. Emil Kowalski's skills for other stacks, for jobs a local skill already does, or for routing that skill descriptions, /pstack-mode, or /next-options already cover remain excluded.

## How the workflows compose

`pstack-mode` is the default coordinator for building and fixing. It plans through code, settling design questions with prototypes and `/architect` sketches, and writes a plan only through its Multi-phase plan playbook once a design has settled ([ADR 0005](adr/0005-plan-through-code-by-default.md)). Matt's flow, `grill-with-docs` → `to-spec` → `to-tickets` → `implement-spec`, is the option for an effort that spans sessions and should be written down and split into tickets first; `implement-spec` runs each ticket through a `pstack-mode` playbook, so both flows build through the same playbooks. Its interview, planning, implementation, testing, and review owners invoke `/principles` in the current phase and before completion. The selector discovers installed principle descriptions, reads the applicable owners, and passes their resolved instructions to workers. Each principle keeps its rules in one place; the selector does not contain a second rule list.

Both flows end implementation with `/review-loop`. The **counterpart**, the other vendor's model, reviews the change while `/code-review` runs its Standards and Spec axes and a same-model critic runs `/thermo-nuclear-review`'s correctness and security audit, which a second Codex task also runs when Claude leads and the diff changes code; the coordinator verifies every finding, fixes what holds, and re-reviews the delta with the counterpart until a round is clean. A small diff away from sensitive paths gets only the counterpart in round 1, and `/pr`'s evidence check makes a missing review or an unverified UI change visible in the PR body. In T3 Code the counterpart runs as a tracked child task with an explicit model and effort, through `/swarm`'s T3 route; elsewhere it uses the other vendor's CLI. `/next-options`, loaded at session start by an opt-in hook, ends replies with the next step, offering lettered options that follow these flows' stages when the user decides; the same hook can load `/reply-shape`, which lays out the rest of each reply.

In T3 Code, `coordinator` runs a project from one pinned thread and brings the user one decision card at a time ([ADR 0006](adr/0006-coordinate-t3-projects-from-a-pinned-thread.md)). It normally starts a worker child task per PR or research question. When the user requests one combined PR, it directly supervises ticket writers and one integrator: tickets end at checked commits, the integrator alone writes the integration branch and final PR, and whole-feature proof precedes the final merge. Both delivery modes use isolated worktrees and `pstack-mode` playbooks. This T3 branch protocol leaves `implement-spec` as the separate executor for its accepted spec and ticket graph. Elsewhere, `pstack-mode`'s Orchestrate playbook runs such a program.

`pstack-mode` chooses and executes a task playbook once the user invokes it, by typing it or by picking the `/next-options` offer that names it ([ADR 0007](adr/0007-keep-pstack-mode-explicit-and-offer-it.md)). It uses the same selector and shared owners. An accepted spec and ticket graph goes to `implement-spec`, so switching coordinators does not start another planning process. Installation or an individual helper invocation does not activate the mode.

| Responsibility                                            | Shared owner             |
| --------------------------------------------------------- | ------------------------ |
| Agent instructions and skill mechanics                    | `/writing-for-agents`    |
| Project vocabulary, domain artifacts, and qualifying ADRs | `/domain-modeling`       |
| Architecture vocabulary and interface depth               | `/codebase-design`       |
| Red/green testing mechanics                               | `/tdd`                   |
| Standards and spec review                                 | `/code-review`           |
| Cross-model review rounds and their fixes                 | `/review-loop`           |
| Correctness and security audit                            | `/thermo-nuclear-review` |
| PR descriptions                                           | `/pr`                    |
| Reply layout                                              | `/reply-shape`           |
| Reply endings                                             | `/next-options`          |
| Host delegation, writer isolation, and review fallback    | `/swarm`                 |
| Principle selection and composition                       | `/principles`            |
| Whole-library upkeep and upstream review                  | `/maintain-skills`       |

Principles operate within the calling phase and accepted scope. An interview retains its confirmation boundary; planning does not become implementation. Migration strategy belongs to `/principle-migrate-callers-then-delete-legacy-apis`, and test-quality criteria belong to `/principle-test-behavior-not-implementation`; workflow owners defer to them rather than prescribing competing rules. Runtime proof uses the actual user or caller path through available tools, including browser or Computer Use controls when available. Missing proof remains an explicit gap.

## Shared project artifacts

`/domain-modeling` resolves the invoking project's conventions. New projects default to `GLOSSARY.md`, optional `GLOSSARY-MAP.md`, and `docs/adr/`; existing `context.md`, `CONTEXT.md`, or domain-model files retain their roles and names. Setup's `docs/agents/domain.md` points agents to these artifacts; it is consumer guidance, not a second domain model.

Both flows preserve one accepted spec and ticket graph. The coordinator reconciles canonical documents while delegates return proposals. Setup, personal model preferences, mutable runtime caches, and private execution history stay separate from installed instructions. Host-dependent workflows check their actual capabilities; installation alone does not establish runtime compatibility. See [agent compatibility](usage.md#agent-compatibility) and the [validation history](reviews/README.md) for tested branches and limits.

## Maintenance and publication

`/maintain-skills` keeps sourced skills current with their upstreams. Its [adaptation contract](../skills/agents/maintain-skills/references/ADAPTATION.md) defines the library-wide adaptations every sourced skill shares and how each upstream change is adopted, adapted, excluded, or held; each `UPSTREAM.md` lists only that skill's own divergences. Upstream changes are adopted by default, and divergences are kept small so the library keeps benefiting from upstream maintenance.

The [maintenance guide](../skills/agents/maintain-skills/MAINTENANCE.md) owns the helper commands, runtime state, checks, and maintenance branches. The [versioned scheduled prompt](../skills/agents/maintain-skills/references/scheduled-prompt.md) defines each mode's budget and the action grant; saved scheduled tasks own cadence and model. Incomplete reviews retain their baselines. Scheduled runs prepare validated draft PRs; merging requires separate authorization.

Skills CLI installs snapshots of this repository, including each skill's supporting files. Refresh from this repository after publication; installing same-named upstream copies over the adaptations loses the integration. The [main README](../README.md#install) owns installation and required companion skills, [Contributing](../CONTRIBUTING.md) owns repository checks, and the [ADRs](adr/README.md) preserve design rationale. Dated research and review records are evidence for their recorded snapshots, not current operating instructions.
