# gestures: source and adaptations

## Source and credit

- Original author: Emil Kowalski.
- Canonical source: [emilkowalski/skill](https://github.com/emilkowalski/skill).
- Original skill and resources: [`skills/gestures`](https://github.com/emilkowalski/skill/tree/0f2e23b32bb1265e84cff8d3e75785fec953fb1b/skills/gestures), with `SKILL.md`.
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

| Date       | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| ---------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-11-14 | `0f2e23b32bb1265e84cff8d3e75785fec953fb1b` | Imported `SKILL.md` as written. First import; the skill was not installed before. Fidelity passes in both directions: the only differences from upstream are formatter output. Repository checks and catalog validation pass.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| 2026-11-30 | `cdc447ac47ade70daa931b5134a56f9ba0b26e95` | Delta `64eb3de..cdc447a`. Adopted `3fea8f7` (#55) as written: drawers and bottom sheets default to Base UI's Drawer, keeping Vaul where a project already uses it; the sheet section becomes the iOS sheet curve with Base UI class names, a rule to drop the transition while `data-swiping` is set, and `data-base-ui-swipe-ignore` in place of `data-vaul-no-drag`; the description adds Base UI Drawer. `cdc447a` (#56) packages the repository as a Claude Code plugin and does not touch this skill. Emil's shared inputs, the README's plugin-install section and `.claude-plugin/`, need no local change, since this library installs its skills with the Skills CLI; `sharedReviewedThrough` advances to `cdc447a`. Fidelity passes in both directions: the only differences from upstream are formatter output. |
| 2026-12-14 | `8660acef2380863cd8a6f40febd208e4f396d0d2` | Adopted the link to this skill’s before/after examples and documentation as written in `afa942f` (#68). Fidelity passes in both directions for the skill and its resources. The license is unchanged.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
