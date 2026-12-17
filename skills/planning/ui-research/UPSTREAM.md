# ui-research: source and adaptations

## Source and credit

- Original author: Emil Kowalski.
- Canonical source: [emilkowalski/skill](https://github.com/emilkowalski/skill).
- Published as [UI Research](https://aiforui.dev/skills/ui-research) in [Emil’s announcement](https://x.com/emilkowalski/status/2133541558259515411). The catalog tracks the original repository name, which redirects to [emilkowalski/skills](https://github.com/emilkowalski/skills).
- Original skill and resources: [`skills/ui-research`](https://github.com/emilkowalski/skill/tree/ea0f5d899893ac08b4ca2e6d7742366844f86882/skills/ui-research), with `SKILL.md`.
- Tracking policy: upstream `main`; review the listed skill directory and the license.
- Imported from commit: `ea0f5d899893ac08b4ca2e6d7742366844f86882`.
- Reviewed through commit: `ea0f5d899893ac08b4ca2e6d7742366844f86882`.
- Fidelity checked through: `ea0f5d899893ac08b4ca2e6d7742366844f86882`.
- Last upstream review: 2026-12-17.
- License: [MIT, copyright 2026 Emil Kowalski](LICENSE), retained from the [pinned upstream license](https://github.com/emilkowalski/skill/blob/ea0f5d899893ac08b4ca2e6d7742366844f86882/LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- Limit the handoff content to the link and one sentence. Upstream limits the entire reply, which conflicts with /reply-shape and /next-options when their session hooks are active.

`agents/openai.yaml`, this record, and the retained license are locally maintained packaging.

## Maintenance

Compare future upstream changes against the reviewed-through revision for the listed directory and license. Record adopted, adapted, and excluded changes before advancing the baseline.

## Review history

| Date       | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| ---------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 2026-12-17 | `ea0f5d899893ac08b4ca2e6d7742366844f86882` | Imported `SKILL.md` at the owner's request. It compares real interfaces before a build and gives one recommendation or a handoff. /research writes general findings to the repo, /pick-ui-library chooses a dependency, and Pstack’s Prototype playbook gathers visual directions before /prototype builds variants. The local README covers upstream’s new listing. Kept `ask-emil` excluded because the description already routes UI questions here and the report points to /prototype when feel remains open. Neither a playbook nor a /next-options chain requires research before prototyping. Kept upstream’s mention of the retired `animation-vocabulary` for naming effects under the suite rule for excluded skills. Fidelity checked both ways against `ea0f5d8`. The differences are the dropped greeting, the handoff wording recorded above and formatting. The MIT notice matches upstream. |
