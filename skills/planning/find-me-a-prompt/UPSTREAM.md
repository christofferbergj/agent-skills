# find-me-a-prompt: source and adaptations

## Source and credit

- Original author: Emil Kowalski. `PROMPTS.md` credits the author of each prompt and links the post it came from.
- Canonical source: [emilkowalski/skill](https://github.com/emilkowalski/skill).
- Original skill and resources: [`skills/find-me-a-prompt`](https://github.com/emilkowalski/skill/tree/f5ea3bc7340940483154e298c5c30905bad43b94/skills/find-me-a-prompt), with `SKILL.md` and `PROMPTS.md`.
- Tracking policy: upstream `main`; review the listed skill directory and the license. Upstream keeps the prompts current with their posts, so this library doesn't read the posts.
- Imported from commit: `f5ea3bc7340940483154e298c5c30905bad43b94`.
- Reviewed through commit: `f5ea3bc7340940483154e298c5c30905bad43b94`.
- Fidelity checked through: `f5ea3bc7340940483154e298c5c30905bad43b94`.
- Last upstream review: 2027-01-01.
- License: [MIT, copyright 2026 Emil Kowalski](LICENSE), retained from the [pinned upstream license](https://github.com/emilkowalski/skill/blob/f5ea3bc7340940483154e298c5c30905bad43b94/LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- The suggestions end with a /next-options choice that runs the first one, in the format line and the example, where upstream asks "Which one should I run?". /next-options owns how replies end, and a bare number there means discussing that item.

`agents/openai.yaml`, this record, and the retained license are locally maintained packaging.

## Maintenance

Compare future upstream changes against the reviewed-through revision for the listed directory and license. Record adopted, adapted, and excluded changes before advancing the baseline.

## Review history

| Date       | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| ---------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 2027-01-01 | `f5ea3bc7340940483154e298c5c30905bad43b94` | Imported `SKILL.md` and `PROMPTS.md` at the owner's request to adapt Emil's new skills, with all three /council members for it. It looks through a project and says, with evidence, which of 18 collected prompts are worth running, which no local skill does: /next-options offers the step after known work, and /improve-animations `audit` covers motion only. Kept user-invoked, as upstream marks it, so no session loads its description and /next-options never offers it. Kept the `layout-shift` prompt, because upstream already suggests /fix-layout-shift in its place when that is installed. Fidelity passes in both directions. |
