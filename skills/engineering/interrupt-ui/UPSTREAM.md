# interrupt-ui: source and adaptations

## Source and credit

- Original author: Emil Kowalski.
- Canonical source: [emilkowalski/skill](https://github.com/emilkowalski/skill).
- Original skill: [`skills/interrupt-ui`](https://github.com/emilkowalski/skill/tree/fba220cc17cf5699e925e6b7eac006c36eed0d00/skills/interrupt-ui), with `SKILL.md`.
- Tracking policy: upstream `main`; review the listed skill directory and the license.
- Imported from commit: `fba220cc17cf5699e925e6b7eac006c36eed0d00`.
- Reviewed through commit: `fba220cc17cf5699e925e6b7eac006c36eed0d00`.
- Fidelity checked through: `fba220cc17cf5699e925e6b7eac006c36eed0d00`.
- Last upstream review: 2026-12-09.
- License: [MIT, copyright 2026 Emil Kowalski](LICENSE), retained from the [pinned upstream license](https://github.com/emilkowalski/skill/blob/fba220cc17cf5699e925e6b7eac006c36eed0d00/LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.

`agents/openai.yaml`, this record, and the retained license are locally maintained packaging.

## Maintenance

Compare future upstream changes against the reviewed-through revision for the listed directory and license. Record adopted, adapted, and excluded changes before advancing the baseline.

## Review history

| Date       | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| ---------- | ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-12-09 | `fba220cc17cf5699e925e6b7eac006c36eed0d00` | Imported `SKILL.md` as `fba220c` added it, without the fixed greeting. No local skill does its job: it runs on a built web app, interrupts each animation halfway in a browser, and fixes the cause, reporting what broke and what held. /review-animations and /improve-animations read motion code and list interruptibility as one criterion among many, without driving the app or, for /improve-animations, editing it; /animate, /choreograph, /gestures, and /emil-design-eng cover interruption while motion is built; /break-ui stresses UI with data, not timing; and /fix-layout-shift drives the app for a different defect. The skill is web-only: CSS, React, Motion, and Base UI. Its references to `gestures`, `review-animations`, and `remove-animations` already name local skills. Emil's workflow pages, which /next-options' UI chains follow, don't list it, and his skills page files it under refining and reviewing as mostly a maintenance task, so no chain or /pstack-mode playbook routes to it; its description triggers it. Fidelity passes in both directions: apart from formatter output, the only difference from upstream is the dropped greeting. |
