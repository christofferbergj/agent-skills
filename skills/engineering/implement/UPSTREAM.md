# implement: source and adaptations

## Source and credit

- Original author: Matt Pocock.
- Canonical source: [mattpocock/skills](https://github.com/mattpocock/skills).
- Original skill and resources: [`skills/engineering/implement`](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/engineering/implement).
- Tracking policy: upstream `main`; inspect the entire public skills inventory for additions, removals, category moves, and relevant shared documentation. Exclude personal skills and the recorded user exclusions.
- Imported from commit: `49dd158d1076134a641b33efb035946536778336` (1.3.1).
- Reviewed through commit: `4cf254eb8ad1036500595515332f8b3030c25cce`.
- Fidelity checked through: `4cf254eb8ad1036500595515332f8b3030c25cce`.
- Last upstream review: 2026-12-16.
- Upstream stage: `engineering`. Experimental and frozen status is retained in the combined catalog.
- License: [MIT, copyright 2026 Matt Pocock](LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- Apply /principles before coding and verification and in delegated briefs; preserve accepted scope, shared artifacts, and current review evidence.
- Reuse approved seams and the canonical spec, compose shared TDD and review, reconcile domain changes, and refresh affected review after fixes. Commit and draft-PR delivery follow the invoking grant.

## Maintenance

Invoke `/maintain-skills` for the combined maintenance guide and catalog. Its source comparison includes both Pstack and Matt Pocock in one update review. Compare baseline, candidate, and local files; retain intentional adaptations rather than overwriting them. Imported history is immutable. Advance this reviewed-through position only when the relevant delta and shared inputs are resolved and required validation passes.

| Review date | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                      |
| ----------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-10-15  | `49dd158d1076134a641b33efb035946536778336` | Imported the complete pinned skill and resources; adapted host execution, artifact ownership, and delivery boundaries for the combined library. Validate with the combined catalog and targeted workflow fixtures.                                                                                            |
| 2026-10-21  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | No upstream change since `49dd158`. First fidelity check: restored three dropped upstream rules (ask when a reference is ambiguous, the typecheck and single-file test cadence with one full-suite run, and committing to the current branch). Final review stays delegated to /review-loop.                  |
| 2026-12-01  | `fe3b143d813e0d9f0b22531e4e4c5f239745d643` | Adopted the commit-before-review order from fe3b143. Review the scoped commit through /review-loop and commit verified fixes on top when authorized. Restored the explicit tracker fetch and title for a ticket reference. Verified the order against /review-loop’s commit-range and working-change targets. |
| 2026-12-05  | `72188b29f453b07d5759c56e303e1542cb1cea92` | Upstream `f56eded` (#1548) fetches a ticket's spec along with the ticket. Adopted in step 1. The shared doc `docs/engineering/implement.md` describes the same change. Fidelity holds in both directions.                                                                                                     |
| 2026-12-16  | `4cf254eb8ad1036500595515332f8b3030c25cce` | Adapted `830563b` (#1608). Step 4 gives /review-loop all session commits for the accepted work as its fixed point, or the working changes without commit authority. Verified that a two-commit packet included both commits and checked fidelity in both directions.                                          |
