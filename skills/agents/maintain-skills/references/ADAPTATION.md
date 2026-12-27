# Adaptation contract

This library tracks each upstream source that a skill's `UPSTREAM.md` records, which the repository's `docs/architecture.md` lists, and adapts them lightly so they work together in Codex and Claude Code. Upstream authors keep improving these skills; the library stays close enough to their text to keep receiving those improvements, and diverges only where this setup needs it. A source the library takes ideas from, rather than text, is tracked differently, as a source of [principle-derived skills](#principle-derived-skills).

## Library-wide adaptations

These apply to every sourced skill of the named source. A skill's `UPSTREAM.md` lists only that skill's own divergences.

Every source:

- **Hosts:** Codex and Claude Code. Translate host-specific execution, such as Cursor plugin registration, named Cursor agents, and fixed host model mappings, into each host's native tools. /swarm owns delegation, isolated writers, and cross-vendor review.
- **Names:** a sourced skill keeps its upstream name, with no source prefix. Rename it only when the name collides with another skill the user installs, from this library or elsewhere, or with a skill in a tracked source's repository; when it names its author or one host rather than what the skill does; or so a suite's entrypoints share the suite's name, as `pstack-mode`, `pstack-help`, and `pstack-setup` do. Record the reason in the mapping's `renamed` field in the catalog or `suite.json`, or in `UPSTREAM.md` for an unmapped skill; the catalog check rejects a mapped rename without one. Upstream references to a renamed skill use its local name, such as `/tdd` in Pstack's text becoming `/pstack-tdd`.
- **Packaging:** install with the Skills CLI from this repository, and package each sourced skill by the repository's `AGENTS.md`; its `agents/openai.yaml` is locally owned. A skill /next-options offers is model-invoked by that file's invocation rule, even where upstream marks it user-invoked.
- **Coordination:** one coordinator writes canonical artifacts while delegates return proposals, and each effort keeps one accepted spec and ticket graph. Scale effort and parallelism to the task's scope and budget, and keep each workflow's outcomes and evidence.
- **Review:** a workflow's final review of its own implementation runs through /review-loop, which keeps /code-review's axes and adds /thermo-nuclear-review's correctness audit, the counterpart model's review, and the fix rounds. A review the user names runs as well, and /review-loop still gives the final verdict.
- **Authority:** honor the invoking repository's conventions and the user's existing authorization. Pull requests default to drafts, and learning-driven edits to source skills are prepared for review.
- **Licenses:** keep each upstream notice with the material it covers.
- **Steps:** a sourced step may end with a completion criterion, per this repository's skill rules.
- **Project artifacts:** a sourced skill that reads or changes project vocabulary, domain docs, or ADRs resolves them through /domain-modeling first.
- **Formatting:** differences the repository formatter makes, such as table padding and list or emphasis markers, are not divergences.

Pstack and Thermos:

- Pstack’s core ideas and bundled defaults for models, efforts, panels, budgets, and roles stay as upstream sets them, translated through upstream's own Claude Code mapping, by the owner's rule on #113. A Pstack divergence stays only when (1) T3 Code and its hosts, (2) Matt Pocock's or Emil Kowalski's skills where they apply, or (3) a library-wide adaptation needs it, or (4) when the text fails on these hosts or is factually wrong; records cite these as reasons 1 to 4. Anything else, such as a wording preference, an added or softened rule, or an optional completion criterion that the Steps adaptation allows but no host needs, returns to upstream's text.
- When a change touches model setup, role resolution or dispatch, check both bundled defaults and personal overrides. Use a disposable `PSTACK_CONFIG` to exercise the affected host, roles and panel seats with explicit choices. Follow a returned target into the caller: check the effective provider, model, effort and service tier after any quota fallback and the user's task-effort instructions. Cover both review scopes or both desktop roles when either pair changes. Keep personal values in host configuration and report machine drift to its owner.
- Pstack's /pstack-help routes to the user-facing entrypoints, and /principles discovers and applies the principles.
- **Council consult:** Pstack mode takes a fork that no run can settle to one advice round of /council, by the owner's decision of 2026-11-26 (ADR 0001). The mode's Non-negotiables hold the conditions.
- Each Pstack skill works on its own. Only the user activates the mode (ADR 0007), in their own thread or, through /coordinator's worker brief, in each worker it starts; other workflows the user starts, such as /implement-spec, run their units through its playbooks.
- Pstack helpers and principles are model-invoked, where upstream marks most of them user-invoked, so playbooks, routers, and other skills can load them. Helper descriptions scope triggering to Pstack tasks, and put that scope before a list of triggers that share it, so it covers each one; principle descriptions keep upstream's triggers, because /principles selects principles by description in both suites. Entrypoints and skills with outward effects keep upstream's user-invoked mode: /pstack-help, /automate-me, /bro, both formal-verification skills, /maintain-verification-skill, and /make-bot-ui. So do skills that hand back rewritten text instead of doing the task, /sharpen by the owner's answer on #127 and /reframe, because a model-invoked reply of only that text would stop the task that loaded it.
- Upstream's per-role model table becomes /swarm's model roles, which its `scripts/target.py` resolves by each role's label in kebab case. In Claude Code each role takes upstream's default model and effort through upstream's Claude Code mapping, which names `opus` or `fable` and drops fast mode. Upstream's budget labels, `large`, `medium`, and `small`, move those efforts by its steps; a retired `unlimited` counts as `large`. No role or counterpart runs above `xhigh`, by the owner's answer on #113, so `target.py` lowers a configured `max` or `ultra` to `xhigh` on every target. Codex roles keep Codex's own model. Roles upstream retires are removed from `target.py`.
- The default panels keep upstream's three seats, Fable and Opus at `high` and Gemini 4 Neon at `xhigh`, each moved by the budget, by the owner's answers on #124. Gemini runs through T3 Code's Antigravity provider on both hosts and falls back to Codex at its effort, natively in Codex and through the counterpart in Claude Code; Fable and Opus run natively in Claude Code and through the Claude counterpart in Codex. Arena's cross-judge takes upstream's pool, Opus at `high` then Gemini 4 Neon at `xhigh` moved by the budget, from another vendor than the parent's: Gemini under Claude Code, with the Codex counterpart as fallback, and Opus, then Gemini, under Codex.
- Thermos's own `MAINTENANCE.md` owns its review contracts.

Matt Pocock:

- Upstream stages such as `in-progress` stay recorded in the catalog.
- Matt's interview, planning, implementation, testing, and review owners invoke /principles in the current phase and before completion, so Pstack's principles improve Matt's workflow without Pstack mode.

Emil Kowalski:

- Upstream's "Initial Response" section is dropped from every skill, by the owner's answer on #185. It answers an invocation that carries no request with a fixed greeting, and /reply-shape and /next-options own how replies are laid out and end.
- A reference to an excluded upstream skill names its local counterpart where one exists, and otherwise stays as written, as `animate-expo` does. The catalog holds each exclusion with its reason.

## Shared owners

One skill owns each shared discipline. Other skills invoke the owner rather than restating its rules, and a change to an owner is checked against its consumers in both suites.

- /writing-for-agents owns agent-instruction writing and skill mechanics.
- /domain-modeling owns project vocabulary, domain relationships, and qualifying ADRs, including existing legacy context and domain files.
- /codebase-design owns architectural vocabulary and seam reasoning.
- /tdd owns behavior-test discipline: red-green mechanics and test seams. /principle-test-behavior-not-implementation owns the test-quality criteria, and Pstack's bug-fix adapter adds before-and-after evidence.
- /code-review owns Standards and Spec review; Pstack's adversarial lenses add coverage of the same artifact.
- /pr owns PR description shape; Pstack owns its delivery playbook and evidence mechanics.
- /reply-shape owns the layout of replies to the user; a skill's own report format is laid out within it.
- /next-options owns how replies end.
- /swarm owns native host execution, isolation, bounded cross-vendor review, its T3 Code route, and disclosed fallback.
- /review-loop owns cross-model review rounds, finding verification, and the fix-and-re-review loop.
- /thermo-nuclear-review owns the correctness and security audit that /thermos and /review-loop run.
- /principles selects the principles for each phase in both suites, keeping each principle's rules in that principle.
- /maintain-skills owns library upkeep and coverage accounting.

## Deciding an upstream change

Adopt by default. Taking upstream's improvements is the reason these skills are sourced.

- **Adopt** a change as written when it already fits the library-wide adaptations.
- **Adapt** a change by applying the library-wide adaptations, such as a renamed skill's local name, host translation, and owner delegation, or by keeping a recorded divergence whose reason still holds. Keep the change's intent. When it improves a discipline a shared owner holds, carry the improvement into the owner so both suites receive it, and keep the consumer delegating.
- **Exclude** a change only when it is specific to the author's own environment or product, or has evidence that it makes the skill worse. Record the reason; the reviewed-through position then covers it.
- **Hold** a change that needs a new service, wider authority, or a scope change, and ask the owner a question.
- **Upstream reverses a local divergence:** keep the divergence only when its reason outweighs upstream's stated reason, and record the comparison either way.
- **Converge:** when upstream now handles what a divergence was for, or a library-wide adaptation covers it, drop the divergence and take upstream's text.

Import each new upstream skill that does a job no local skill does, under its upstream name by the names rule above, unless the catalog excludes it or it needs owner approval. Judge the job by when the skill runs, what it is pointed at, and what it produces, not by its subject: a guide that loads while work is built and a review invoked afterwards do different jobs even when they share rules. When a local skill already does the same job, take nothing from it, not even a merge into that skill: exclude it, and propose uninstalling any installed copy. Hold a skill that does a new job but may not be worth maintaining, and ask the owner. Import a new Emil Kowalski skill only when these tests show it is useful to the owner. Exclude one built for a stack the owner's projects don't use. A skill on Emil Kowalski's skills page that the tracked repository lacks waits on a later upstream revision. Package an imported skill by the Add row of the change set in the repository's `CONTRIBUTING.md`. When upstream removes a skill without a successor, propose its retirement and a catalog exclusion with the removal commit as evidence, unless a local skill depends on it; then hold it and name the dependency. When upstream merges a skill into another, adopt the merge: move the skill's recorded divergences to the file that now holds their text, then remove the skill by the Remove row of that change set, giving the merge commit as the exclusion's reason. Name it in the successor's `UPSTREAM.md` without a link to its old directory, because `compare` tracks a link on the `Original skill` line and blocks the successor once the directory is gone.

The same test decides whether to adopt a skill the user installed from an untracked source. One that does a new job but needs no local change can stay installed from its upstream instead. One whose job a local skill already does needs only the uninstall proposal and no exclusion record, because no maintenance run reads an untracked source.

## Principle-derived skills

Some first-party skills take another author's ideas rather than text. Their `UPSTREAM.md` names the source in its tracking policy and lists the adopted principles and the deliberate departures under its local adaptations. For these skills:

- Decide each upstream change to the tracked files by whether it improves the behavior the skill takes from the source. Adopt an improvement in this library's own words and through its shared owners, or exclude it with a reason.
- The minimal-divergence rule does not apply; the wording is first-party and reviewed with /writing-for-agents.
- The fidelity check compares ideas in both directions: every adopted principle still exists upstream or is kept on purpose with a reason, and every recorded departure still holds.

## Minimal divergence

Every local edit to upstream text is a divergence to record and carry forward. Edit sourced text only to apply a library-wide adaptation, or where it fails on these hosts or is factually wrong. Keep upstream's wording otherwise, and put style improvements into first-party skills. Record each divergence in the skill's `UPSTREAM.md` with its reason, and drop it once upstream fixes the cause.

## Fidelity check

After editing a sourced skill, compare it with the candidate upstream text in both directions:

- Every upstream rule survives, or the record lists its divergence, whether dropped, softened, reversed, or a changed invocation mode, with the reason.
- Every recorded divergence is still present and still needed, for a reason that holds at the current head, such as a consumer it names turning up in the consumer search in `CONTRIBUTING.md`. Remove the ones that are not, and make every other description of the skill, such as its /pstack-help row and README rows, match the divergences that stay.

When both directions pass, set the record's `Fidelity checked through` line to the candidate revision.

## Recording decisions

Record each decision where the next run reads it. Skill decisions go in the skill's `UPSTREAM.md` decision log. An excluded upstream skill or path goes in the catalog's `excludedNames` or `excludedPaths` with its reason; for a source without a catalog policy, it goes in the review history of that source's local skills. Owner answers from PR comments or chat are recorded the same way.

Anything that waits on the owner is a question: a held change, an upstream bug report to file, or a choice the contract leaves open. Ask it with your recommendation in runtime state and in each open maintenance PR's description. A held change counts as reviewed and waits there until the owner answers.
