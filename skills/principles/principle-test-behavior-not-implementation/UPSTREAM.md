# principle-test-behavior-not-implementation: source and local adaptations

## Source and credit

- Original author: Lauren Tan, known as Poteto.
- Canonical source: [cursor/plugins, Pstack](https://github.com/cursor/plugins/tree/main/pstack).
- Original skill: [`pstack/skills/principle-test-behavior-not-implementation/SKILL.md`](https://github.com/cursor/plugins/blob/e5136d82418d2db3165ea1050d17577cd618cc05/pstack/skills/principle-test-behavior-not-implementation/SKILL.md), including its skill-local resources.
- Tracking policy: upstream `main`, scoped to `pstack/`.
- Imported from commit: `e5136d82418d2db3165ea1050d17577cd618cc05`.
- Reviewed through commit: `69cc6836c79e0fe9ec02748f638d76b2caf0f554`.
- Fidelity checked through: `69cc6836c79e0fe9ec02748f638d76b2caf0f554`.
- Last upstream review: 2026-12-12.
- License: [MIT, copyright 2026 Lauren Tan](LICENSE). Retain this notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- The last paragraph adds Matt Pocock's mock-drift rule from /tdd (`5bcbaba`, mattpocock/skills#1580): a boundary mock's returns, errors, and writes come from the real dependency's recorded responses, docs or types, or a contract test. /tdd delegates its test-quality anti-patterns to this principle, the shared owner of test-quality criteria, so the rule lives here for both suites, as the adaptation contract's Pstack rule allows where Matt Pocock's skills need it. Drop it if Pstack states the same rule.

## Maintenance

Invoke `/maintain-skills` for repository-wide upkeep, including this suite's supporting files and shared consumers. Reinstalling from this repository refreshes the adaptation; it does not merge Cursor's originals.

Keep the original import fixed. Advance the reviewed-through baseline only after the relevant delta is fully resolved and checks pass. Record adopted, adapted, and excluded changes and their reasons.

| Review date | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| ----------- | ------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-10-15  | `e5136d82418d2db3165ea1050d17577cd618cc05` | Imported and adapted the complete pinned skill and required resources for the agreed portable suite. Retained original intent; replaced host-specific integration and policy where necessary.                                                                                                                                                                                                                                                                                                                           |
| 2026-10-21  | `190d28736eff128ec94f502a22c7fe0c4b56cd37` | Audit: no upstream change to the skill since `e5136d8`. Compared every upstream rule and recorded divergence in both directions. Recorded the invocation-mode change; the body matches upstream. No SKILL.md change. Invocations resolve, metadata matches model invocation, and catalog validation passes.                                                                                                                                                                                                             |
| 2026-10-21  | `190d28736eff128ec94f502a22c7fe0c4b56cd37` | Dropped divergences now covered by the library-wide adaptations (#18).                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| 2026-11-17  | `b4a4f6151b8e77f8d71045f09f553a733cf0ed37` | Upstream `2f87c85` (“shorter skill texts”) compresses the principle to its rules and drops the Why, cross-reference, and example prose; the description is unchanged. Adopted as written, including folding the contract examples into one paragraph and dropping the invariant paragraph and the restated-constant cause. Fidelity holds in both directions; no skill-specific divergence. Owner's rule on #113 (2026-11-17): no skill-specific divergence remains to drop or keep; fidelity holds in both directions. |
| 2026-12-12  | `69cc6836c79e0fe9ec02748f638d76b2caf0f554` | No upstream change to the skill since `b4a4f61`. Added Matt Pocock's mock-drift rule from /tdd's `5bcbaba` (mattpocock/skills#1580) to the last paragraph, because /tdd delegates its implementation-coupled and tautological anti-patterns here and this principle owns test-quality criteria for both suites; the new divergence is recorded above. Fidelity passes in both directions: every upstream rule survives unchanged, and the one divergence is needed while Pstack lacks the rule.                         |
