# software-factory: source and adaptations

## Source and credit

- Original author: Matt Pocock.
- Canonical source: [mattpocock/skills](https://github.com/mattpocock/skills).
- Original skill and resources: [`skills/in-progress/software-factory`](https://github.com/mattpocock/skills/tree/5863806dd4e15c63174bee4e7515a4256792ecfa/skills/in-progress/software-factory).
- Tracking policy: upstream `main`; inspect the entire public skills inventory for additions, removals, category moves, and relevant shared documentation. Exclude personal skills and the recorded user exclusions.
- Imported from commit: `4ae2317ddb22b046e26455e4f9c9b3aaaf62212d`.
- Reviewed through commit: `abeeaf95660ba9e8b7c753eb38f441ca707a8823`.
- Fidelity checked through: `abeeaf95660ba9e8b7c753eb38f441ca707a8823`.
- Last upstream review: 2026-11-20.
- Upstream stage: `in-progress`. Experimental and frozen status is retained in the combined catalog.
- License: [MIT, copyright 2026 Matt Pocock](LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- None beyond the library-wide adaptations. `SKILL.md`, `EXAMPLE-TASKS.md`, and the four slot surveys are upstream's text as written; the quoted frontmatter `description` was a divergence until upstream quoted it at `abeeaf9`. `agents/openai.yaml` is locally owned packaging.

## Maintenance

Invoke `/maintain-skills` for the combined maintenance guide and catalog. Compare baseline, candidate, and local files; retain intentional adaptations rather than overwriting them. Imported history is immutable. Advance this reviewed-through position only when the relevant delta and shared inputs are resolved and required validation passes. The surveys carry upstream's own survey date; refresh them only from upstream.

| Review date | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ----------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 2026-11-01  | `4ae2317ddb22b046e26455e4f9c9b3aaaf62212d` | Imported at the owner's answer to the 2026-11-01 run's question (PR #56): upstream `4ae2317` (#1316) adds this user-invoked glossary for designing a software factory, with `EXAMPLE-TASKS.md` and slot surveys for ticket trackers, git hosts, runners, and observability platforms. No local skill does this job. It invokes no other skill and names no host tools, so it needs no companion row and no adaptation. Filed under `skills/planning/` beside the grilling skills it's meant to accompany.                |
| 2026-11-01  | `4ae2317ddb22b046e26455e4f9c9b3aaaf62212d` | Quoted the frontmatter `description`: after #56 merged, `npx skills add` skipped the skill with "YAML parse error: Nested mappings are not allowed in compact mappings", because the unquoted value holds `: `. Recorded as a divergence. Fidelity holds in both directions.                                                                                                                                                                                                                                             |
| 2026-11-13  | `5863806dd4e15c63174bee4e7515a4256792ecfa` | Adopted d18183f as written: the Task entry's _Avoid_ line now limits the avoided words to names for the task and says a CI vendor's workflow file and jobs are where a task is wired up, and `EXAMPLE-TASKS.md`'s explore task reproduces the ticket's claims where it can, leaves its findings on the ticket for the implementer, and never pushes. No other file or the license changed. The quoted `description` divergence still holds, since upstream's value is still unquoted. Fidelity holds in both directions. |
| 2026-11-20  | `abeeaf95660ba9e8b7c753eb38f441ca707a8823` | Upstream `abeeaf9` quotes the description, which holds a colon, so its new `check-frontmatter` script parses it. The local copy already quotes it, so no text changes. The shared `package.json` and `scripts/check-frontmatter.mjs` are upstream's own repository tooling, excluded; `pnpm check` validates local frontmatter. Fidelity stands.                                                                                                                                                                         |
| 2026-12-13  | `abeeaf95660ba9e8b7c753eb38f441ca707a8823` | Audit, no upstream revision reviewed. Upstream has quoted the `description` since `abeeaf9`, as the 2026-11-20 row found, so the adaptations list no longer records it as a divergence. Compared `SKILL.md`, `EXAMPLE-TASKS.md`, and the four slot surveys with upstream at `abeeaf9`: they differ only in formatter output. Fidelity passes in both directions, and the header now gives `abeeaf9` as fidelity-checked and 2026-11-20 as the last upstream review.                                                      |
