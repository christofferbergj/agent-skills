# show-me-your-work: source and local adaptations

## Source and credit

- Original author: Lauren Tan, known as Poteto.
- Canonical source: [cursor/plugins, Pstack](https://github.com/cursor/plugins/tree/main/pstack).
- Original skill: [`pstack/skills/show-me-your-work/SKILL.md`](https://github.com/cursor/plugins/blob/e5136d82418d2db3165ea1050d17577cd618cc05/pstack/skills/show-me-your-work/SKILL.md), including its skill-local resources.
- Tracking policy: upstream `main`, scoped to `pstack/`.
- Imported from commit: `e5136d82418d2db3165ea1050d17577cd618cc05`.
- Reviewed through commit: `b4a4f6151b8e77f8d71045f09f553a733cf0ed37`.
- Fidelity checked through: `b4a4f6151b8e77f8d71045f09f553a733cf0ed37`.
- Last upstream review: 2026-11-17.
- License: [MIT, copyright 2026 Lauren Tan](LICENSE). Retain this notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.

Local maintenance on 2026-12-13: the description opens with "Use in a Pstack task" instead of "Use for Pstack", so the Pstack scope covers every listed trigger, not only the first trigger. This local repair leaves the upstream reviewed-through position unchanged.

## Maintenance

Invoke `/maintain-skills` for repository-wide upkeep, including this suite's supporting files and shared consumers. Reinstalling from this repository refreshes the adaptation; it does not merge Cursor's originals.

Keep the original import fixed. Advance the reviewed-through baseline only after the relevant delta is fully resolved and checks pass. Record adopted, adapted, and excluded changes and their reasons.

| Review date | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| ----------- | ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-10-15  | `e5136d82418d2db3165ea1050d17577cd618cc05` | Imported and adapted the complete pinned skill and required resources for the agreed portable suite. Retained original intent; replaced host-specific integration and policy where necessary.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| 2026-10-21  | `190d28736eff128ec94f502a22c7fe0c4b56cd37` | No upstream change since `e5136d8`. Re-imported upstream's text at the owner's request, replacing a condensed rewrite that dropped the column definitions, the example, what to log, the default locations, and the committed-scripts rule. Applied only library-wide adaptations: installed names, model invocation scoped to Pstack tasks, the run's transcript found through the host API or /pstack-recall instead of Cursor's `agent-transcripts/`, and the cross-vendor reviewer and its model through /pstack-swarm. `references/decision-log-template.tsv` and `scripts/log.sh` match upstream. No skill-specific divergence remains. Fidelity passes in both directions; catalog validation passes. Final review: the Attention section's placement defers to /reply-shape and /next-options.                                  |
| 2026-11-17  | `b4a4f6151b8e77f8d71045f09f553a733cf0ed37` | Upstream `2f87c85` (“shorter skill texts”) has the cross-model trail review spawn on another vendor's model instead of a different model family, and drops the fast-or-standard speed choice. Adopted the vendor wording, still through /swarm's cross-vendor route; the speed sentence was already /swarm's. Fidelity holds in both directions; no skill-specific divergence. Owner's rule on #113 (2026-11-17): returned the reviewer's effort sentence to upstream's “pick each subagent's reasoning level”, through /swarm. Kept reading the transcript through the host or /recall and running `scripts/log.sh` from the skill directory under reason 1, the cross-vendor reviewer through /swarm under reason 1, and the Attention section placed by /reply-shape and /next-options under reason 3. No skill-specific divergence. |
