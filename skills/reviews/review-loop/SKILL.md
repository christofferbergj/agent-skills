---
name: review-loop
description: "Use for a cross-model second opinion on a diff, branch, PR, or plan; to review, fix, and re-review until clean; and as the final review of implementation workflows."
---

# Review loop

Review a change with both models, verify what they report, fix it, and re-review until nothing actionable remains. The **counterpart** is the other vendor's model: Codex when Claude runs this skill, Claude Opus when Codex does. It catches the blind spots of the model that wrote the change. This skill coordinates: it verifies, merges, reports, and fixes, and adds no findings of its own.

/code-review owns the Standards and Spec rubric, /thermo-nuclear-review the correctness and security audit, /swarm dispatch and the counterpart route, and /principles selects the principles reviewers apply. Read [the reviewer brief](references/reviewer-brief.md) before dispatching a round.

## Authority

Inside an implementation workflow, such as /implement, /implement-spec, or a Pstack playbook, the loop applies its **fix** findings and re-reviews without asking between rounds. A standalone review request reports round 1 and waits; the user's go then runs the whole loop. Public comments, merges, and PR state changes keep their own authorizations.

## 1. Pin the target

Resolve one target: a PR, branch, commit range, or file set the user names; a plan or spec; the current branch against its stack parent or its merge-base with the default branch; or the working changes: staged, unstaged, and untracked files that aren't gitignored or build output. Read the intent from the spec and tickets, the PR description, or the accepted request, and the author's verification proof for the brief from the PR description's Evidence or the runs that proved the change in this session. List the repository's standards documents, and invoke /principles in review mode for the applicable owners.

For a code target, build the packet from this skill's directory with `node scripts/packet.ts --repo <repo>`, adding `--base <ref>`, `--since <ref>`, `--head <ref>`, or `--working` as the target needs, `--only <path>` for each file or folder of a file set the user names, and `--keep <path>` for a left-out file that the change's intent names or that was edited by hand (`--help` explains each; Bun also runs it). It prints the packet as one JSON line; read the whole line, since each run creates a new packet directory. The packet pins immutable revisions, snapshots working changes into a commit without touching the index or stash, and lists lockfiles, binaries, and generated or vendored files while leaving them out of the diff. A bad ref or an empty diff stops here. Record the packet's `size` as the loop's **baseline** and its `tier` for round 1.

**Complete when:** the target, intent, verification proof or its absence, standards documents, selected principles, and either the packet's base, head, baseline, and tier or the plan's path are known.

## 2. Review

Round 1 is a full review by both models. A plan target gets only the counterpart's review, since the same-model passes assess code. So does a packet whose `tier` is `small`, unless the user asks for the full round: step 1 runs alone, and the report labels the round **small-diff tier** with the packet's `tierReason`.

1. Dispatch the counterpart first, asynchronously and on /swarm's `review-full` target, through its counterpart route (the Cross-vendor critics section of its execution contract), with the brief filled in.
2. When Codex is the counterpart and the diff changes code that runs, not only prose, docs, or skill text, dispatch the **Codex correctness** pass beside it: its own asynchronous task with the full review's model, effort, and speed and the brief's Codex correctness line, under its own `clientRequestId` in T3 Code, or its own prompt and output files through the CLI. It runs beside passes the round already waits for. Retry it once on its route when /swarm's execution contract allows a retry, and take no other route, since the same-model correctness critic already covers that ground; skip it when /swarm resolves the counterpart to `fallback`.
3. Meanwhile, run both same-model passes in parallel on the packet's revisions, passing the resolved intent and standards. Skip a pass when equivalent evidence already covers this head and scope. A same-model /thermo-nuclear-review pass on an earlier head of this change, such as the correctness reviewer of a /thermos run the user named, covers the correctness critic when every commit since only fixes that review's findings and a counterpart pass runs this round, since the counterpart reviews the fixed lines.
   - Invoke /code-review, with its Standards and Spec axes run by same-model critics.
   - Dispatch a same-model correctness and security critic through /swarm with /thermo-nuclear-review's rubric and the brief's Verification proof line, Prove each finding paragraph, and report lines.

4. Collect the counterpart's reports. Every reviewer belongs to the round, so wait for each one before reporting.

For every full or delta dispatch, pass `--review-loop` to /swarm's target resolver. Use Gemini 4 Neon at high effort only for confirmed exhaustion, following the usage-limit rule in /swarm. If another error persists after normal same-provider recovery, record the missing counterpart. Never count a quota error as a review. Once exhaustion is confirmed, skip pending retries and extra passes on that account. Reuse that decision for this loop until the reported reset, or for this round if no reset is known, unless /swarm limits it to one dispatch. When the route ends on the target's Gemini **alternate**, the alternate takes each pass these steps give the counterpart in that round, apart from the Codex correctness pass, and the report labels the round **Gemini alternate**, with the reason. Resolve the target again each round, honoring any decision that still holds. When neither returned, continue with the other passes and record it missing; label the round **single model**, with the reason. A small-diff tier the counterpart itself did not review runs the full round instead, beside the alternate when it ran. A failed Codex correctness pass is a recorded gap, and the round goes on without it.

After recovery and any small-diff escalation, if no round 1 review returned and no equivalent review evidence covers the target, go straight to **Ends unverified** in step 5. Give no verdict or rating. Lead with `🔴 **Ended unverified.** Round 1: no review returned for <plan path or revision range>.`

**Complete when:** every reviewer returned a terminal report or a recorded failure for the same revisions.

## 3. Verify and merge

Reviewers make false claims, so a finding stands on its proof. Rerun the command each finding gives, or the one an unproven finding names, after reading it, with any writes in a fresh `mktemp -d`. For a finding on a documented rule, a requirement, or doc, prompt, or plan text, read the lines it quotes or cites at the head. Keep a finding when the output or the lines show what it claims, whether a failure, a simpler option, or an improvement. Drop the rest with a one-line reason, including a finding with no proof and a behavior finding that offers only quoted lines. Then check that the proposed fix fits the repository's conventions and the selected principles, since a true finding can carry a wrong fix. A convention finding whose only fix needs a cast or a lint suppression is a follow-up; apply a cheaper fix as usual. Agreement between reviewers raises attention, not certainty.

Group verified findings by root cause and number them; numbers continue across rounds. /code-review's own report stays separate by axis, and this grouping is the loop's report across all reviewers. Record who raised each (counterpart, Gemini alternate, Codex correctness, Standards, Spec, Correctness, a PR commenter a pass quoted, or several), its severity on the brief's scale, mapping a pass's own priorities onto it, and any severity disagreement as it stands. Give each a call:

- **fix**: in this change.
- **follow-up**: outside this change's scope; it goes in the PR description's open items.
- **skip**: with a few-word reason.

A finding the change did not cause, newly reach, or worsen, such as one a reviewer labeled Pre-existing, is context, not a finding. One that nobody can reach yet, behind an off flag or an input the real configuration cannot produce, is Cleanup at most and needs no shim.

For code, the round's **rating** is the Code pass's, the counterpart's or its alternate's, moved to the band of the worst kept finding when a finding it rests on was dropped or its severity changed. A rating never changes a verdict or a severity.

**Complete when:** every finding is kept on its rerun output or quoted lines, or dropped with a reason, and each kept one has a group, a number, a severity, and a call; and for code, the round has a rating, or neither the counterpart nor its alternate returned one.

## 4. Report

Lead with the round, the verdict, and reviewer counts, such as `🔴 **Blocked.** Round 1: a retry can charge twice. Codex 2 · Claude 3 · both raised 1.` The verdict is **Blocked** with any Blocker, **Needs cleanup** with only Cleanups, and **Clean** when nothing needs fixing. Then list each finding on one line, worst first: number, severity, what breaks in plain words, `path:line`, who raised it, and the call. Fold the checks, the packet's size and the rating, such as `+120 −30 in 4 files · rated 5/10: a retry can charge twice`, one evidence line per finding naming the rerun command and its output or the lines read, and each dropped finding with its reason into a details block. A finding that needs the user, such as a design, scope, or product decision, also gets a short card: what breaks, for whom, and the smallest diff.

When the loop ends (step 5), the lead names the end in place of the verdict, on the same line as the last round's verdict and the reviewer counts, so a skill that quotes the verdict line carries the end: `✅ **Ended Clean.** Round 2 read Clean. Codex 0 · Claude 0.`, `✅ **Ended Clean.** Round 3 read Needs cleanup, and its local fixes passed their checks unread. Codex 2.`, or `🔴 **Ended unverified.** Closing round read Blocked: 2 findings open at a1b2c3d. Codex 2.` A delta round no reviewer returned has no verdict or rating: its lead reads `Round 2: no review returned` and names what it left unread, and as the closing round, `🔴 **Ended unverified.** Closing round: no review returned for a1b2c3d..e4f5a6b.`

End by offering the next step: fixing and re-reviewing while findings remain and the loop has not ended. Once the loop ends Clean, prove the change works at its final head through /principle-prove-it-works unless that already ran there, then open the draft PR through /pr when delivery is within the grant, or offer it otherwise.

**Complete when:** the report alone shows what each reviewer found, what held up, and what happens next.

## 5. Fix and re-review

1. Apply each **fix** at every place its class names, on the branch that owns it, and run the focused checks, or edit the plan. When commits are authorized, commit each fix on its own.
2. **Cut first.** For code, rebuild the packet with `--since <round-1 base>`, the target's head option, and round 1's `--only` and `--keep`, and compare its size with the baseline. When it grew, read the growth and cut or narrow any added code that no fixed finding needs, such as a helper, option, guard, or test for a case the intent doesn't reach. Treat each cut as a fix from here on: apply, check, and commit it the same way, pass it to the next round, then measure again. Growth a fixed finding needs stays.
3. Run the next round on the delta with only the counterpart, on the `review-delta` target, as a new task, passing the previous findings and their fixes and every settled finding (dropped, skipped, or follow-up) with its reason. For code, rebuild the packet the same way with `--since <last reviewed head>`. The same-model passes and the Codex correctness pass run in round 1 only; the counterpart's delta review covers their ground on the fixed lines and is the refresh /code-review's completion rule asks for. For a plan, send the revised plan. Skip it when every fix was a local Cleanup or Optional item and its focused checks pass.
4. Report only what is new or still open, with the size among the checks in the details block, as `diff +120 −30 → +150 −30`, and the delta round's rating. When a round is skipped, move the last rating to the band of the worst finding still open.

Stop and report when the loop ends or waits on the user. Through round 3, each outstanding user decision pauses the loop, a proposed follow-up or skip for a Blocker included: record the user's answer as settling it, then resume the same round, with any edit the answer brings as a fix under items 1 to 3. Without the user's go the loop runs three rounds at most, then at most one **closing round**, and ends one of two ways:

- **Ends Clean**: a round reads Clean, or no finding still waits on a fix or the user and item 3 skips the next round, since no fix is then left for a reviewer to read.
- **Ends unverified**: round 1 left the target unread (step 2), or the closing round did not end the loop Clean. Write no further fix, whatever the calling workflow says about fixing findings, and hand the user each open finding or the commit range, or plan edits, no reviewer has read. In an autonomous run, put them at the top of the PR description, report the branch as unverified, and continue up to its merge, which waits for the user: no merge grant given earlier covers an unverified branch. Only the user's answer moves the loop on. For an unread round 1 target, retry the full first round on their go. For a closing round, their answer settles each open finding as at a pause. Any edit it brings, and any range no reviewer has read, gets one more round on their go, read as a closing round; with neither, or when the edits cancel out and the head matches a tree a reviewer read, the loop ends Clean, since no fix is left for a reviewer to read.

Items 1 to 3 follow round 3 as they follow any round, and a round item 3 then calls for is the closing round. Read its verdict before any edit. When it has no Blocker, no finding that needs the user, and every fix is one item 3 would skip, apply them, and the loop ends Clean once their focused checks pass. In every other case, a closing round no reviewer returned among them, the loop ends unverified.

A delta round no reviewer returned counts toward the three but reads nothing: the fixes sent to it stay unread, the next round's packet still starts from the last head a reviewer read, and item 3 does not skip the next round. When a round repeats a class of finding an earlier round fixed, invoke /principle-attack-the-premise. Delete the packet directories when the loop ends.

**Complete when:** the loop ended Clean, ended unverified with the open findings or what no reviewer has read reported, or is paused at a finding that needs the user with its card reported; and every line of growth past the baseline belongs to a fixed finding or was cut, every applied fix is committed when commits are authorized, and the packet directories are gone once the loop has ended.
