# wizard: source and adaptations

## Source and credit

- Original author: Matt Pocock.
- Canonical source: [mattpocock/skills](https://github.com/mattpocock/skills).
- Original skill and resources: [`skills/engineering/wizard`](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336/skills/engineering/wizard).
- Tracking policy: upstream `main`; inspect the entire public skills inventory for additions, removals, category moves, and relevant shared documentation. Exclude personal skills and the recorded user exclusions.
- Imported from commit: `49dd158d1076134a641b33efb035946536778336` (1.3.1).
- Reviewed through commit: `72188b29f453b07d5759c56e303e1542cb1cea92`.
- Fidelity checked through: `72188b29f453b07d5759c56e303e1542cb1cea92`.
- Last upstream review: 2026-12-05.
- Upstream stage: `engineering`. Experimental and frozen status is retained in the combined catalog.
- License: [MIT, copyright 2026 Matt Pocock](LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- Copy envfile.py beside the wizard and require Python 3. Serialize literal dotenv values without shell evaluation, preserve complete multiline records and file modes, and verify the actual consumer; reject unsupported quoting before writes.
- Step 4 points at the helper's unit tests.
- Triggers on any script, scheduled or not, that needs a human to act. Each stage names the account it runs as by email or ID, checks its readable result right away, repeats on `❌`, and the run ends with every check marked `✅` or `❌`. The owner found this walk-through far easier to follow than a list of steps.

Local maintenance on 2026-10-20: Make the Readline end-marker expansion explicit before a literal bracket; display/control bytes remain identical, Bash syntax and error-level ShellCheck pass. This local repair leaves the upstream reviewed-through position unchanged.

## Maintenance

Invoke `/maintain-skills` for the combined maintenance guide and catalog. Its source comparison includes both Pstack and Matt Pocock in one update review. Compare baseline, candidate, and local files; retain intentional adaptations rather than overwriting them. Imported history is immutable. Advance this reviewed-through position only when the relevant delta and shared inputs are resolved and required validation passes.

| Review date | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                               |
| ----------- | ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-10-15  | `49dd158d1076134a641b33efb035946536778336` | Imported the complete pinned skill and resources; adapted host execution, artifact ownership, and delivery boundaries for the combined library. Validate with the combined catalog and targeted workflow fixtures.                                                                                                                                                                                                     |
| 2026-10-21  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | No upstream delta. Compared SKILL.md, `template.sh`, and Codex metadata in both directions: every upstream helper, stage rule, and hand-off step survives; the 0600 create mode and symlink write-through hold in `envfile.py`; the confirm rule follows the library-wide authority adaptation. Recorded the step-4 completion criterion. `bash -n`, ShellCheck 0.11.0 at error level, and the helper unit tests pass. |
| 2026-10-21  | `5beb35b040e3de97e54fa9e386d7e42d15c295c2` | Dropped divergences now covered by the library-wide adaptations (#18).                                                                                                                                                                                                                                                                                                                                                 |
| 2026-12-05  | `72188b29f453b07d5759c56e303e1542cb1cea92` | Upstream `e4d08bb` (#1540) keeps the template running under `set -e` when `tput` lacks a capability, with an ANSI fallback for dim text. Adopted into `template.sh`; the local dotenv helper is untouched. Fidelity holds in both directions.                                                                                                                                                                          |
