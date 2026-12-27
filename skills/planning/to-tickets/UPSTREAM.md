# to-tickets: source and adaptations

## Source and credit

- Original author: Matt Pocock.
- Canonical source: [mattpocock/skills](https://github.com/mattpocock/skills).
- Original skill and resources: [`skills/engineering/to-tickets`](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/engineering/to-tickets).
- Tracking policy: upstream `main`; inspect the entire public skills inventory for additions, removals, category moves, and relevant shared documentation. Exclude personal skills and the recorded user exclusions.
- Imported from commit: `49dd158d1076134a641b33efb035946536778336` (1.3.1).
- Reviewed through commit: `255351f0a1d3a3a1b6fcf87200c1110f5e8c5777`.
- Fidelity checked through: `255351f0a1d3a3a1b6fcf87200c1110f5e8c5777`.
- Last upstream review: 2026-11-30.
- Upstream stage: `engineering`. Experimental and frozen status is retained in the combined catalog.
- License: [MIT, copyright 2026 Matt Pocock](LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- Softened: the triage label vocabulary, and the `ready-for-agent` label on a published issue, apply only when the project has them. /setup-matt-pocock-skills writes that vocabulary only beside /triage, which this library retired, so upstream's request to rerun setup for it could never succeed (2026-12-27).
- Reversed: upstream sequences every wide refactor as expand-contract. Local delegates the strategy to /principle-migrate-callers-then-delete-legacy-apis, which holds both the coordinated branch and upstream's expand-contract batches and integration branch, and the graph represents its verification units and compatibility gates. Reason: /principles owns principle selection, and internal callers alone do not justify coexistence.
- Approval the user already gave for the same slices and edges is retained, so a rerun does not re-ask. Keep one canonical dependency graph with observable acceptance and truthful local or published state.
- Invoke /principles for decomposition and completion.

## Maintenance

Invoke `/maintain-skills` for the combined maintenance guide and catalog. Its source comparison includes both Pstack and Matt Pocock in one update review. Compare baseline, candidate, and local files; retain intentional adaptations rather than overwriting them. Imported history is immutable. Advance this reviewed-through position only when the relevant delta and shared inputs are resolved and required validation passes.

| Review date | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                              |
| ----------- | ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-10-15  | `49dd158d1076134a641b33efb035946536778336` | Imported the complete pinned skill and resources; adapted host execution, artifact ownership, and delivery boundaries for the combined library. Validate with the combined catalog and targeted workflow fixtures.                                                                                                    |
| 2026-10-21  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | No upstream change since `49dd158`. First fidelity check: restored the user as the approver of the breakdown, which the retained-approval clause had dropped. Re-recorded the wide-refactor delegation as a reversal with its reason.                                                                                 |
| 2026-10-21  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | Dropped divergences now covered by the library-wide adaptations (#18).                                                                                                                                                                                                                                                |
| 2026-11-10  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | Local change (#88), no upstream revision reviewed: now model-invoked, and the description limits the agent starting it to the user naming /to-tickets or picking an option that names it, by AGENTS.md's /next-options rule and the library-wide Packaging adaptation (ADR 0007, revised 2026-11-09). Fidelity holds. |
| 2026-11-28  | `bbadaa631c37af594e5a05c9cefacd9956136b18` | Delta `6f7f783..bbadaa6`; `5beb35b..6f7f783` changes none of the tracked files. Adopted 9223538 and 70c7fbb as written: a ticket's Parent section names the parent issue's title followed by its tracker reference, and no longer says to omit the section. Fidelity passes in both directions.                       |
| 2026-11-30  | `255351f0a1d3a3a1b6fcf87200c1110f5e8c5777` | Delta `bbadaa6..255351f`. Adopted `255351f` (#1505) as written: the issue template's heading becomes `## Parent (optional)`, so a ticket without a parent issue omits the section. Fidelity passes in both directions.                                                                                                |
| 2026-12-27  | `255351f0a1d3a3a1b6fcf87200c1110f5e8c5777` | Local change, no upstream revision reviewed: the triage labels became optional, as the adaptation above records, because the owner retired /triage.                                                                                                                                                                   |
