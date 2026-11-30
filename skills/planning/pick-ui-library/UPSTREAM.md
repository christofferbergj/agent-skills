# pick-ui-library: source and adaptations

## Source and credit

- Original author: Emil Kowalski.
- Canonical source: [emilkowalski/skill](https://github.com/emilkowalski/skill).
- Original skill and resources: [`skills/pick-ui-library`](https://github.com/emilkowalski/skill/tree/0f2e23b32bb1265e84cff8d3e75785fec953fb1b/skills/pick-ui-library), with `SKILL.md`.
- Tracking policy: upstream `main`; review the listed skill directory and the license.
- Imported from commit: `0f2e23b32bb1265e84cff8d3e75785fec953fb1b`.
- Reviewed through commit: `cdc447ac47ade70daa931b5134a56f9ba0b26e95`.
- Fidelity checked through: `cdc447ac47ade70daa931b5134a56f9ba0b26e95`.
- Last upstream review: 2026-11-30.
- License: [MIT, copyright 2026 Emil Kowalski](LICENSE), retained from the [pinned upstream license](https://github.com/emilkowalski/skill/blob/0f2e23b32bb1265e84cff8d3e75785fec953fb1b/LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.

`agents/openai.yaml`, this record, and the retained license are locally maintained packaging.

## Maintenance

Compare future upstream changes against the reviewed-through revision for the listed directory and license. Record adopted, adapted, and excluded changes before advancing the baseline.

## Review history

| Date       | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                         |
| ---------- | ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-11-14 | `0f2e23b32bb1265e84cff8d3e75785fec953fb1b` | Imported `SKILL.md` as written, without the fixed greeting. First import; the skill was not installed before. Fidelity passes in both directions: the only differences from upstream are the dropped greeting and formatter output. Repository checks and catalog validation pass.                                                                               |
| 2026-11-30 | `cdc447ac47ade70daa931b5134a56f9ba0b26e95` | Delta `64eb3de..cdc447a`. Adopted `3fea8f7` (#55) as written: the drawers and bottom sheets row recommends Base UI Drawer in place of Vaul. `cdc447a` (#56) packages the repository as a Claude Code plugin and does not touch this skill. Fidelity passes in both directions: the only differences from upstream are the dropped greeting and formatter output. |
| 2026-11-30 | `cdc447ac47ade70daa931b5134a56f9ba0b26e95` | Local change, no upstream revision reviewed: now model-invoked, and the description limits the agent starting it to the user naming /pick-ui-library or picking an option that names it, because /next-options' UI chains offer it, by AGENTS.md's /next-options rule and the library-wide Packaging adaptation. The skill text is unchanged, so fidelity holds. |
