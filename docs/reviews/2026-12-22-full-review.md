# Full review, 2026-12-22

Historical audit record. Counts and pending work describe this snapshot; current behavior lives in each `SKILL.md` and its `UPSTREAM.md`.

The owner asked for a thorough review of every skill: correct, current with its upstream, and true to Lauren Tan's Pstack where that fits, with the library's own adaptations and the Matt Pocock and Emil Kowalski material kept. It ran in audit mode from default-branch commit `a7e9a08`, after the same day's [scheduled audit](2026-12-22-audit.md), and covered all 129 skills instead of a quarter.

## Upstreams

All nine sources fetched, and none changed a tracked file since its last review. Pstack's newest commit is `aa9d1df` (2026-12-03), and `559923e` was cursor/plugins' live `main`. Every skill on Emil Kowalski's skills page is mapped or excluded. All 24 Pstack principles are present and discoverable. Two differences from upstream's inventory stay on purpose: `/no-prose` is excluded because `/audit-agent-documentation` does its job, and the Orchestrate playbook stays although `2f87c85` removed it upstream, because /coordinator points to it on hosts without T3 Code.

## Slices

The coordinator read the normalized upstream diffs for Pstack's skills and playbooks. Five read-only Claude workers (Opus 5.6, high) covered the library, and the coordinator checked each finding before fixing it.

| Slice | Skills                              | Repairs                                                                                                                                                                     |
| ----- | ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A, B  | Pstack core, helpers and principles | recall hid what an agent ran; the worktree audit held every worktree with an ignored file; a stale platform claim in swarm; statechart's Node 26 failure recorded           |
| C     | Matt Pocock's skills                | git-guardrails missed Git commands behind shell keywords and prefixes; implement-spec's writers missed `worker.md`; setup-matt-pocock-skills could edit an import-only file |
| D     | Emil Kowalski's and review skills   | the drawer recipe's selectors; Safari 26's `theme-color`; two motion reviews flagged fades that /remove-animations leaves on purpose                                        |
| E     | First-party skills                  | reply-shape counted the view toward its word budget; a stale line in pr's record                                                                                            |

## Left as upstream has it

- emil-design-eng and animate give different exit timings, and interrupt-ui and fix-layout-shift keep their upstream advice on `popLayout` and `dvh`. None sends an agent into a wrong step.
- /coordinator's worker brief leaves out `worker.md`, because that worker stops and reports a call it can't make, where `worker.md` tells an agent to decide.

## Carried and noted

- **everystate #249** stays carried: npm's latest is still 0.4.13.
- **statechart's upstream suite** has one test that fails on Node 26.15.1 and passes on Node 24, because Node 26 prints a source frame for `throw null`. Not reported upstream.

## Not checked

Safari's tint on a real iPhone, statechart's 18 live Lean tests, a live panel or Computer Use dispatch, an org-assistant scan (no profile on this machine), glab (not installed, docs only), and Codex's own skill index.

## Final review

A /review-loop read the change in three rounds: Codex GPT-6.3 Astra in each, joined in round 1 by a Codex correctness pass and Claude Opus 5.6 Standards, Spec and correctness critics.

- **Round 1** found 12 points, all fixed. Two were regressions from this run's own repairs: the new `git restore --staged` exemption let some working-tree restores through, and a worktree containing another worktree became a removal candidate.
- **Round 2** found two, both fixed: recall forgot to disclose a turn that a retry discarded, and counted omitted tool records past the end of the excerpt.
- **Round 3** found one wrong clause in this record, corrected here, and no behavior finding.

At the owner's request, /thermos then read `e7cdd540` with Claude Opus 5.6, one pass for correctness and one for maintainability. It found no must-fix. Its two should-fix findings and its nits led to these changes:

- Recall finds a turn's workspace in one function and cuts the excerpt in another. The mix of the two had caused both round 2 bugs. Old and new gave the same result on 12,000 random reads.
- Recall's contract says a tool record can quote files the agent opened in another repository.
- The worktree audit no longer lists ignored files on every row, which had grown its report on 30 worktrees from 16,337 to 56,352 characters. Final inspection lists them live.

Codex GPT-6.3 Astra then read those fixes at `a1cd0acb` and found three points. Two are fixed: the live listing came back empty where Git is set to hide untracked files, and a Codex tool search showed no tool names. The third was skipped: a turn waiting for its workspace is held in memory in full, but the largest in 400 real sessions was 1.45 MB, and a second limit there would bring back the logic behind the round 2 bugs.
