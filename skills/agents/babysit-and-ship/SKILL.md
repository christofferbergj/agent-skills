---
name: babysit-and-ship
description: Takes a PR or stack through to merged, with Pstack's independent verifier before each merge. Use when the user asks to babysit a PR and merge it, to merge it once it's good to go and CI is green, or picks the babysit-and-ship option, and when the user asks for a code change, once it is written, to ship it by default.
---

# Babysit and ship

The user's go to mark the PR ready and merge it is a request to ship it, or **Ship by default** below. That go does not cover a PR whose /review-loop ended unverified: show the user its open findings or what no reviewer has read, and merge only once the loop ends Clean. The work runs through two playbooks of the installed /pstack-mode skill: read `~/.agents/skills/pstack-mode/playbooks/babysit.md` and `shipping.md` beside it (or in the `playbooks/` folder of /pstack-mode, if installed elsewhere), and follow them except where a step below says otherwise. In a coordinator thread, the coordinator's merge step owns this go instead.

## Ship by default

When the user asks you for a code change, that is also their go to ship the PRs you open for it, without offering any step. Run /review-loop until it ends Clean and open the draft PR. When the PR is past /review-loop's small-diff tier and holds code /thermos hasn't seen, run /thermos over it, fix its in-scope findings, and re-review them with /review-loop; those fixes count as seen. Then take the steps below. Hold a PR when one of these applies, or when you can't tell whether it does:

- **Earlier stop**: the user asked for less, such as a prototype or "don't ship", or for a step that stops sooner, such as an option that names only a draft PR.
- **Handed down**: the work came from a workflow, brief, or scheduled prompt that doesn't itself grant the merge.
- **Visible**: it redesigns something users see, or changes what a client sees and has yet to accept. A fix that restores the intended look is neither.
- **Exposure**: it changes a feature flag, a rollout, production data, or access.
- **Dependency**: it needs a change, such as a backend release, that isn't on production and that this request doesn't ship first.
- **Someone else's**: another person owns the PR or its branch.

For a held PR, still run the review, draft PR, and /thermos as far as the request allows, start none of the steps below, then offer the ship as `a` and name the hold. The user's go for that PR clears it.

## Steps

Work one frontier, the lowest unmerged PR, at a time through steps 1 to 4, then repeat them for the next frontier until every PR has merged.

1. **Mark the frontier ready.** Mark it ready for review, through the run's built-in PR tool or `gh pr ready <pr>`, so its full CI runs. This replaces both playbooks' rule that a draft stays a draft until its own merge, so pass Babysit's watcher no `--allow-draft`. Complete when `gh pr view <pr> --json isDraft` reads `false` for the frontier.
2. **Babysit.** Run Babysit in `drive` mode, whatever the PR's size, and start Shipping's independent verifier beside it. In T3 Code, use `watch_pull_request` for wakes. On the first pass and each wake, read `scripts/watch-pr/watch-pr --pr <pr> --status-only` once instead of polling. Follow Babysit's review steps for the threads and bot reports.

   Run `node ~/.agents/skills/next-options/scripts/pr-waiting-on.ts <pr>` (or from the `scripts/` folder of /next-options, if installed elsewhere) on the first pass, on each wake and before ending any turn with the frontier open. Count a required review an App owes as `running` until it answers the head in a review or comment, then redo the verdict. On `threads` or `failed`, handle the blockers through Babysit. On `running`, keep the watch and name the pending checks. When the only `person` reasons are a stale base or a conflict on a branch you own, follow step 5; on any other, step 6. Continue to Shipping only when the verdict is `ready` and Babysit's review steps are complete.

3. **Ship.** Run Shipping for the frontier. Have /review-loop read every fix and resolved conflict pushed since it last ended Clean, and merge only once it ends Clean again. Immediately before merging, repeat both reads in step 2 against the verified head. If either read fails, the head changes, or any blocker or untriaged report appears, return to step 2. Merge with `--match-head-commit <verified sha>` so only the verified head lands. Complete when it reads merged into trunk.
4. **Confirm it's live.** Where a merge deploys to production, wait for the deployment holding the merge commit to finish, then check the change there. Where it doesn't, say what still has to happen, and start no deploy. When the deployment fails or the change broke production, merge nothing more, lead the reply with it, and offer the revert as `a`. Complete when you have seen the change work in production, or the reply says why it isn't there.
5. **Fix the branch and loop back.** Fix a `FAIL` on the PR's own branch. For a stale base or a conflict, where Babysit would stop, merge trunk into the branch and push without force; when that push would dismiss an approval step 6 protects, get the user's go first. Then return to step 2 for that PR. When two fixes for the same verifier finding have failed, apply /principle-attack-the-premise before the next one.
6. **Stop where only the user can act.** Stop the watch or loop and bring the user each item with its link: a required human approval; a check that waits on a person, such as a Chromatic baseline; a bot finding Babysit's triage classes as `ask`; a conflict that only a product decision settles; a push to a branch someone else owns, or one that would dismiss a person's approval or a required one its App won't renew, where an App's review has `user.type` `Bot` in `gh api --paginate repos/<owner>/<repo>/pulls/<n>/reviews`; and a check that still fails after the root-cause fix. When the user answers, resume at step 2.

**Complete when** every PR reads merged into trunk, every watch or loop you started is stopped, and the reply says in one line what merged and what is live, adding Shipping's reply only for a stack or a problem.
