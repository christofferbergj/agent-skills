# choreograph: source and adaptations

## Source and credit

- Original author: Emil Kowalski.
- Canonical source: [emilkowalski/skill](https://github.com/emilkowalski/skill).
- Original skill and resources: [`skills/choreograph`](https://github.com/emilkowalski/skill/tree/0f2e23b32bb1265e84cff8d3e75785fec953fb1b/skills/choreograph), with `SKILL.md` and `RECIPES.md`.
- Tracking policy: upstream `main`; review the listed skill directory and the license.
- Imported from commit: `0f2e23b32bb1265e84cff8d3e75785fec953fb1b`.
- Reviewed through commit: `8660acef2380863cd8a6f40febd208e4f396d0d2`.
- Fidelity checked through: `8660acef2380863cd8a6f40febd208e4f396d0d2`.
- Last upstream review: 2026-12-14.
- License: [MIT, copyright 2026 Emil Kowalski](LICENSE), retained from the [pinned upstream license](https://github.com/emilkowalski/skill/blob/0f2e23b32bb1265e84cff8d3e75785fec953fb1b/LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.

`agents/openai.yaml`, this record, and the retained license are locally maintained packaging.

## Maintenance

Compare future upstream changes against the reviewed-through revision for the listed directory and license. Record adopted, adapted, and excluded changes before advancing the baseline.

## Review history

| Date       | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| ---------- | ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-11-14 | `0f2e23b32bb1265e84cff8d3e75785fec953fb1b` | Imported `SKILL.md` and `RECIPES.md` as written, without the fixed greeting. First import; the skill was not installed before. Fidelity passes in both directions: the only differences from upstream are the dropped greeting and formatter output. Repository checks and catalog validation pass.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| 2026-12-10 | `5feb47473c2b4f0b160c7d82f5361e0669e6864f` | Delta `fba220c..5feb474` on the skill changes only the greeting section this library drops. 5feb474 (#64) keeps the greeting for a user who runs the skill with no request and otherwise starts on the request, so a skill loaded mid-task no longer stops at it. Kept the section dropped, comparing reasons as the contract asks when upstream changes a local divergence: upstream gives the greeting no job beyond a bare invocation, whose reply /reply-shape and /next-options own, and `pick-ui-library`, `prototype`, and `review-animations`, which upstream marks user-invoked and this library loads by model, keep the wording that stops a loaded skill, so one rule for the suite still needs the drop. No local change. Fidelity passes in both directions: apart from formatter output, the only differences from upstream are the dropped greeting and the divergences this record lists. |
| 2026-12-14 | `8660acef2380863cd8a6f40febd208e4f396d0d2` | Adopted the link to this skill’s before/after examples and documentation as written in `afa942f` (#68). Fidelity passes in both directions for the skill and its resources. The license is unchanged.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
