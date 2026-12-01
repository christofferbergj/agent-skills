# perfect-docs: source and adaptations

## Source and credit

- Original author: Matt Pocock.
- Canonical source: [mattpocock/skills](https://github.com/mattpocock/skills).
- Original skill and resources: [`skills/in-progress/perfect-docs`](https://github.com/mattpocock/skills/tree/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/in-progress/perfect-docs).
- Tracking policy: upstream `main`, including the skill directory, root license, public skills inventory and shared documentation.
- Imported from commit: `fe3b143d813e0d9f0b22531e4e4c5f239745d643`.
- Reviewed through commit: `fe3b143d813e0d9f0b22531e4e4c5f239745d643`.
- Fidelity checked through: `fe3b143d813e0d9f0b22531e4e4c5f239745d643`.
- Last upstream review: 2026-12-01.
- Upstream stage: `in-progress`.
- License: [MIT, copyright 2026 Matt Pocock](LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply, including glossary resolution through /domain-modeling.
- A forward mention can occur in an acyclic graph drawn in the wrong order. Distinguish reordering concepts from resolving a cycle in their prerequisites.
- Compare export entries with public exports. Check CLI, configuration and environment entries against their own definitions, since upstream requires these entries even when they have no corresponding export. A CLI flag entry gives its spelling, accepted values, default and effect where applicable, since an export signature cannot describe a flag.
- Carry the previous published URL manifest forward and test every historical URL, so later releases still check old redirects and aliases. A heading moved across pages needs a route from the original page and fragment. For a removed fragment with no replacement, keep an alias on the surviving page or its redirect destination. Check the destination on the built site, including retained fragment aliases. The owner chose to maintain these corrections locally.

## Maintenance

| Review date | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| ----------- | ------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-12-01  | `fe3b143d813e0d9f0b22531e4e4c5f239745d643` | Imported 4bf7591 and adadb05, including the six topic files, one quick start per mode, and the five CI checks. The upstream in-progress README announces the skill. /technical-writing addresses individual documents, while this skill covers site-wide learning order, public surface coverage and URL continuity. Compared the complete source and local package and exercised a TypeScript example broken by a source rename, mixed export and CLI entries, concept ordering, and URL and fragment changes. |
| 2026-12-02  | `fe3b143d813e0d9f0b22531e4e4c5f239745d643` | Rechecked the local corrections kept in #155. Restored build regeneration of the committed URL manifest alongside cumulative redirect coverage, so removals remain visible in review and later releases still test them.                                                                                                                                                                                                                                                                                        |
