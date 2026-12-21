# benchmark-checklist: source and local adaptations

## Source and credit

- Original author: Lauren Tan, known as Poteto.
- Canonical source: [cursor/plugins, Pstack](https://github.com/cursor/plugins/tree/main/pstack).
- Original skill: [`pstack/skills/benchmark-checklist/SKILL.md`](https://github.com/cursor/plugins/blob/e5136d82418d2db3165ea1050d17577cd618cc05/pstack/skills/benchmark-checklist/SKILL.md), including its skill-local resources.
- Tracking policy: upstream `main`, scoped to `pstack/`.
- Imported from commit: `e5136d82418d2db3165ea1050d17577cd618cc05`.
- Reviewed through commit: `6e5454d3122958dd6a90e7299668a37cf2440ec3`.
- Fidelity checked through: `6e5454d3122958dd6a90e7299668a37cf2440ec3`.
- Last upstream review: 2026-12-22.
- License: [MIT, copyright 2026 Lauren Tan](LICENSE). Retain this notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- Name `sysctl -n hw.logicalcpu` beside `nproc` for the core count, because macOS does not ship `nproc`.

## Maintenance

Invoke `/maintain-skills` for repository-wide upkeep, including this suite's supporting files and shared consumers. Reinstalling from this repository refreshes the adaptation; it does not merge Cursor's originals.

Keep the original import fixed. Advance the reviewed-through baseline only after the relevant delta is fully resolved and checks pass. Record adopted, adapted, and excluded changes and their reasons.

| Review date | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ----------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 2026-10-15  | `e5136d82418d2db3165ea1050d17577cd618cc05` | Imported and adapted the complete pinned skill and required resources for the agreed portable suite. Retained original intent; replaced host-specific integration and policy where necessary.                                                                                                                                                                                                                                                                                                                                  |
| 2026-10-21  | `190d28736eff128ec94f502a22c7fe0c4b56cd37` | No upstream change since `e5136d8` in `pstack/skills/benchmark-checklist/`. First fidelity check: restored upstream's fixed minimum of five alternating runs per side, which the import had softened to a budget-scaled count, and recorded the model-invoked mode, the macOS core-count command, and the completion line.                                                                                                                                                                                                     |
| 2026-10-21  | `190d28736eff128ec94f502a22c7fe0c4b56cd37` | Dropped divergences now covered by the library-wide adaptations (#18).                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| 2026-11-17  | `b4a4f6151b8e77f8d71045f09f553a733cf0ed37` | Upstream `2f87c85` (“shorter skill texts”) drops the pointer to the Opening a PR playbook from the one-primary-number rule. Adopted. Fidelity holds in both directions; the macOS core-count divergence is still present and needed. Owner's rule on #113 (2026-11-17): dropped the completion line, an optional criterion added for this repository's style. Kept the macOS core-count command under reason 4, because `nproc` does not exist on macOS, where T3 Code runs.                                                   |
| 2026-12-22  | `6e5454d3122958dd6a90e7299668a37cf2440ec3` | Audit: no upstream change to `pstack/skills/benchmark-checklist/` since `b4a4f61`. Restored upstream's description with the library-wide Pstack trigger scope. The import's rewrite had added “comparing eval results” as a trigger without a recorded divergence, but the checklist covers only performance numbers, and /principle-explain-the-number sends only those here and holds its own questions for an eval result. Fidelity passes in both directions; the macOS core-count divergence is still present and needed. |
