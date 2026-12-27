# to-spec: source and adaptations

## Source and credit

- Original author: Matt Pocock.
- Canonical source: [mattpocock/skills](https://github.com/mattpocock/skills).
- Original skill and resources: [`skills/engineering/to-spec`](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/engineering/to-spec).
- Tracking policy: upstream `main`; inspect the entire public skills inventory for additions, removals, category moves, and relevant shared documentation. Exclude personal skills and the recorded user exclusions.
- Imported from commit: `49dd158d1076134a641b33efb035946536778336` (1.3.1).
- Reviewed through commit: `5beb35b040e3de97e54fa9e386d7e42d15c295c2`.
- Fidelity checked through: `5beb35b040e3de97e54fa9e386d7e42d15c295c2`.
- Last upstream review: 2026-10-21.
- Upstream stage: `engineering`. Experimental and frozen status is retained in the combined catalog.
- License: [MIT, copyright 2026 Matt Pocock](LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- Softened: the triage label vocabulary, and the `ready-for-agent` label on a published issue, apply only when the project has them. /setup-matt-pocock-skills writes that vocabulary only beside /triage, which this library retired, so upstream's request to rerun setup for it could never succeed (2026-12-27).
- Invoke /principles for synthesis and completion; carry accepted design and proof constraints into the spec and retain unresolved conflicts as blockers without an extra interview.
- Softened: upstream applies `ready-for-agent` unconditionally; here it applies only when no design or acceptance blocker remains, because a principle conflict leaves the spec unready.
- Publication runs within the existing action grant, and the closing criterion accepts a locally saved spec when publication is outside it (the Authority adaptation).

## Maintenance

Invoke `/maintain-skills` for the combined maintenance guide and catalog. Its source comparison includes both Pstack and Matt Pocock in one update review. Compare baseline, candidate, and local files; retain intentional adaptations rather than overwriting them. Imported history is immutable. Advance this reviewed-through position only when the relevant delta and shared inputs are resolved and required validation passes.

| Review date | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                           |
| ----------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 2026-10-15  | `49dd158d1076134a641b33efb035946536778336` | Imported the complete pinned skill and resources; adapted host execution, artifact ownership, and delivery boundaries for the combined library. Validate with the combined catalog and targeted workflow fixtures.                                                                                                 |
| 2026-10-21  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | No upstream change since `49dd158`. First fidelity check: restored two upstream rules softened without a recorded reason (checking the seams with the user, and the long, extremely extensive user-story list). Recorded the conditional ready label and the local-save fallback with reasons.                     |
| 2026-11-10  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | Local change (#88), no upstream revision reviewed: now model-invoked, and the description limits the agent starting it to the user naming /to-spec or picking an option that names it, by AGENTS.md's /next-options rule and the library-wide Packaging adaptation (ADR 0007, revised 2026-11-09). Fidelity holds. |
| 2026-12-27  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | Local change, no upstream revision reviewed: the triage labels became optional, as the adaptation above records, because the owner retired /triage.                                                                                                                                                                |
