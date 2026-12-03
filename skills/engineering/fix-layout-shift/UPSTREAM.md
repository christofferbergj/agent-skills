# fix-layout-shift: source and adaptations

## Source and credit

- Original author: Emil Kowalski.
- Canonical source: [emilkowalski/skill](https://github.com/emilkowalski/skill).
- Original skill and resources: [`skills/fix-layout-shift`](https://github.com/emilkowalski/skill/tree/f2a50de0df80919bea4a498af1c7d2b38bce5ebf/skills/fix-layout-shift), with `SKILL.md`, `CATALOG.md`, and a measuring script in `scripts`.
- Tracking policy: upstream `main`; review the listed skill directory and the license.
- Imported from commit: `f2a50de0df80919bea4a498af1c7d2b38bce5ebf`.
- Reviewed through commit: `f2a50de0df80919bea4a498af1c7d2b38bce5ebf`.
- Fidelity checked through: `f2a50de0df80919bea4a498af1c7d2b38bce5ebf`.
- Last upstream review: 2026-12-03.
- License: [MIT, copyright 2026 Emil Kowalski](LICENSE), retained from the [pinned upstream license](https://github.com/emilkowalski/skill/blob/f2a50de0df80919bea4a498af1c7d2b38bce5ebf/LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.

`agents/openai.yaml`, this record, and the retained license are locally maintained packaging.

## Maintenance

Compare future upstream changes against the reviewed-through revision for the listed directory and license. Record adopted, adapted, and excluded changes before advancing the baseline.

## Review history

| Date       | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ---------- | ------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-12-03 | `f2a50de0df80919bea4a498af1c7d2b38bce5ebf` | Imported `SKILL.md`, `CATALOG.md`, and `scripts/shifts.cjs` as `cbf2854` added them and `f2a50de` revised them, without the fixed greeting. No local skill records layout shifts and fixes them end to end: `break-ui` lists a slow image and digit jitter among its worst cases, and `mobile-native` covers viewport units. Left out `Untitled`, a one-line note that repeats Hard Rule 4 and that nothing links to. Fidelity passes in both directions for the three imported files: the only differences from upstream are the dropped greeting and formatter output. Emil's workflow pages, which /next-options' UI chains follow, list the skill only in their navigation, so the chains stay as they are. Repository checks and catalog validation pass. On a test page, `run` recorded a late banner pushing a button 64px, and `compare` built side-by-side videos with Debian's ffmpeg 7.1.5. Review found defects in `shifts.cjs` and two contradictory completion rules; they stay as upstream wrote them until the owner decides whether to report them upstream. |
