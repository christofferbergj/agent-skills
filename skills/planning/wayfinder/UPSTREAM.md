# wayfinder: source and adaptations

## Source and credit

- Original author: Matt Pocock.
- Canonical source: [mattpocock/skills](https://github.com/mattpocock/skills).
- Original skill and resources: [`skills/engineering/wayfinder`](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/engineering/wayfinder).
- Tracking policy: upstream `main`; inspect the entire public skills inventory for additions, removals, category moves, and relevant shared documentation. Exclude personal skills and the recorded user exclusions.
- Imported from commit: `49dd158d1076134a641b33efb035946536778336` (1.3.1).
- Reviewed through commit: `8497ce434abe59d36dc159ef47d46b4f84912c4f`.
- Fidelity checked through: `8497ce434abe59d36dc159ef47d46b4f84912c4f`.
- Last upstream review: 2026-12-13.
- Upstream stage: `engineering`. Experimental and frozen status is retained in the combined catalog.
- License: [MIT, copyright 2026 Matt Pocock](LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- Ready research tickets go to /research as one batch, and the session collects every terminal result before stopping, where upstream fires subagents and stops: a host subagent reports to its coordinator session. Canonical map and ticket edits stay with Wayfinder; pushing the research branch follows the existing grant.
- Read the decision type from the configured tracker: the remote `wayfinder:<type>` label, or the `Type:` field for local Markdown, so upstream's "the body never states the type" is dropped (local repair, 2026-10-20).

## Maintenance

Invoke `/maintain-skills` for the combined maintenance guide and catalog. Its source comparison includes both Pstack and Matt Pocock in one update review. Compare baseline, candidate, and local files; retain intentional adaptations rather than overwriting them. Imported history is immutable. Advance this reviewed-through position only when the relevant delta and shared inputs are resolved and required validation passes.

| Review date | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                       |
| ----------- | ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-10-15  | `49dd158d1076134a641b33efb035946536778336` | Imported the complete pinned skill and resources; adapted host execution, artifact ownership, and delivery boundaries for the combined library. Validate with the combined catalog and targeted workflow fixtures.                                                                                                                                                                                             |
| 2026-10-21  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | No upstream change since `49dd158`. First fidelity check: restored upstream's throwaway `research/<name>` branch that gets no PR (upstream #576), which the batch rewrite had replaced, and fixed the capitalization of step 1's invocation. Moved the 2026-10-20 type-field repair into the adaptations list.                                                                                                 |
| 2026-10-21  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | Dropped divergences now covered by the library-wide adaptations (#18).                                                                                                                                                                                                                                                                                                                                         |
| 2026-10-29  | `a496f5513d4a4cf889bc48e189e579f4b0bdf6aa` | Upstream `7739eae` (#1341) and `a496f55` (#1342) start every subagent with a fresh context window rather than a fork. Carried the rule into /swarm's execution contract, the delegation owner, so both suites receive it, including Codex's `fork_turns` and Claude Code's `fork` type. No local change: research tickets go to /research, which dispatches through /swarm. Fidelity holds in both directions. |
| 2026-11-10  | `a496f5513d4a4cf889bc48e189e579f4b0bdf6aa` | Local change (#88), no upstream revision reviewed: now model-invoked, and the description limits the agent starting it to the user naming /wayfinder or picking an option that names it, by AGENTS.md's /next-options rule and the library-wide Packaging adaptation (ADR 0007, revised 2026-11-09). Fidelity holds.                                                                                           |
| 2026-12-05  | `72188b29f453b07d5759c56e303e1542cb1cea92` | Upstream `e007eb3` (#1549) lets the prototype skill define prototype tickets, cutting the inline description. Adopted, naming the local /design-prototype. Fidelity holds in both directions.                                                                                                                                                                                                                  |
| 2026-12-13  | `8497ce434abe59d36dc159ef47d46b4f84912c4f` | Adopted as written: upstream `8497ce4` (#1585) has step 4 of a ticket session add the context pointer under the map's `## Decisions so far` heading, where it said to append it to the map's Decisions-so-far; the tracker files of /setup-matt-pocock-skills take the same change. Fidelity holds in both directions.                                                                                         |
