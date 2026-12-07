# prototype: source and adaptations

## Source and credit

- Original author: Emil Kowalski.
- Canonical source: [emilkowalski/skill](https://github.com/emilkowalski/skill).
- Original skill and resources: [`skills/prototype`](https://github.com/emilkowalski/skill/tree/f2a50de0df80919bea4a498af1c7d2b38bce5ebf/skills/prototype), with `SKILL.md` and `PICKER.md`.
- Tracking policy: upstream `main`; review the listed skill directory and the license.
- Imported from commit: `f2a50de0df80919bea4a498af1c7d2b38bce5ebf`.
- Reviewed through commit: `f2a50de0df80919bea4a498af1c7d2b38bce5ebf`.
- Fidelity checked through: `f2a50de0df80919bea4a498af1c7d2b38bce5ebf`.
- Last upstream review: 2026-12-07.
- License: [MIT, copyright 2026 Emil Kowalski](LICENSE), retained from the [pinned upstream license](https://github.com/emilkowalski/skill/blob/f2a50de0df80919bea4a498af1c7d2b38bce5ebf/LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.

`agents/openai.yaml`, this record, and the retained license are locally maintained packaging.

## Maintenance

Compare future upstream changes against the reviewed-through revision for the listed directory and license. Record adopted, adapted, and excluded changes before advancing the baseline.

## Review history

| Date       | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ---------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 2026-12-07 | `f2a50de0df80919bea4a498af1c7d2b38bce5ebf` | First import, by owner decision after a council round (Claude, Codex, Gemini), which reverses the catalog's exclusion of `prototype` as a job /design-prototype already did. The two do different jobs: this skill builds working variants of one UI piece at Emil Kowalski's craft bar, with a picker that replays motion, and promotes the pick; /design-prototype skips polish to compare a page's layout, a flow, or a state model. The owner's evidence: a prototype of how a processing state should look ran /design-prototype, and the owner then asked for an /emil-design-eng check of its transitions. Imported `SKILL.md` and `PICKER.md` as written, apart from the library-wide adaptations: the greeting is dropped, and the skill is model-invoked, since /pstack-mode's Prototype playbook and /next-options' new-UI chain invoke it, with a description sentence that limits the agent to starting it when the user names it or picks an option naming it. Fidelity passes in both directions: the only other differences from upstream are formatter output. Repository checks and catalog validation pass. |
