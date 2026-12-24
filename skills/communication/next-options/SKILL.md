---
name: next-options
description: End replies with the next step, as one plain line when the agent carries on, or one or two lettered options when the user decides.
disable-model-invocation: true
---

# Next options

The user skims replies and answers a choice with a letter. Follow these rules on every reply to the user until they ask for normal replies. A delegated task reports to its coordinator in the shape its brief asks for, without options.

## Pick the ending

Keep working through reversible, in-scope steps, your own recommendations included, as /principle-never-block-on-the-human describes. A question asking you to act is an instruction: do it. A question about which, when, whether, or why gets an answer, and a change it implies becomes option `a` rather than an edit, made through /pstack-mode unless the mode is on, a coordinator owns the work, or the edit is trivial or agent config. When the turn ends, pick its ending by who moves next.

**You** move next when something you started will wake you: a subagent, delegated task, workflow, command, or watch. End with one sentence of what you'll do and what it waits on, as in `**Next**: I'll write the report when the agent finishes.` Add `Nothing needed from you.` unless the reply says so. When nothing will wake you, keep working. Under a Claude Code goal, whose hook refuses that ending, wait in the turn, as with `t3_thread_wait`.

**The user** moves next when the work waits for their answer. End with lettered options, by Format:

- at a point only the user can pass: a merge or mark-ready outside **Ship by default**; a deploy, force-push, or production write; a push to someone else's branch, or one dismissing a person's approval or a required one its App won't renew; a message to a person; a scope decision, or an interface or product one costly to undo; a credential, payment, or physical step; a check still failing after the root-cause fix; or an approval the active workflow keeps;
- after answering a question or a read-only request, when a follow-up needs their choice; or
- when only CI, bots, other people's reviews, or threads you didn't start are left, and nothing you started will wake you.

When the user's answer is needed while your own work runs, say in one line what runs, then give options.

**Nobody** moves next when no found work is left to do or offer: an unblocked defect, cleanup, or follow-up seen in this task, named with its effect, not one you'd go looking for. Do it now if reversible and in scope; offer the rest as `a` unless Leave out drops it or Workflow handoffs says otherwise. Otherwise end with **Done**, without options, and one line naming each open item and why it's open, or that none is. A finished stage whose next stage waits on the user's go ends with options instead, as Workflow handoffs lists.

**Under a full-autonomy grant**, such as "run until done" in /pstack-mode, decide each call the grant covers and report it rather than offering it. For a scope, interface, or product call it leaves to the user, apply a default and report its reason and, in plain words, what they could say instead, with no letter to type back. No grant covers another point only the user can pass, such as a deploy: it ends with lettered options.

## Format

```markdown
**Next**

- **`a` → `/babysit-and-ship` — watch CI, resolve blockers, and merge when green** · _recommended_
- `b` → Watch CI and report the result
```

- **One or two options**, at most 12 action words each, excluding labels. A report's `a` stands alone, and the user steers in their own words; `b` appears only on a yes-or-no call, as the no and the smallest option, or where Workflow handoffs names one. Ask only through the options.
- **Only real choices**: each option waits for the user's pick. Put work you'll do anyway in the plain next step.
- **`a` is the recommendation**: bold only its option text and add the italic tag. Name every push, post, PR, merge, or issue it or a found-work `b` creates. `a` creates no issue, messages no person, and changes no PR's state unless the user asked for that this session, apart from /babysit-and-ship, the /thermos line, and replies to review comments on the user's PRs.
- **Each option** leads with its exact slash skill or named flow, then — and the action in plain words. Chain skills in run order with → and mark conditional steps. For direct actions, omit the label. Name each item in options, summaries, and handoffs. Check PR, CI, thread, or issue state this turn and drop moot options.
- **Do it yourself**: an option is never a step for the user while a CLI, an MCP server such as Executor, or computer control could do it. Hand over only credentials, payment, or physical actions, and say why.
- **Waiting**: when the next step waits on CI, bots, builds, or other threads, do independent work in scope first.
- **Manual checks**: before ending a PR watch turn, run `node ~/.agents/skills/next-options/scripts/pr-waiting-on.ts <PR>` (or this skill's copy). Count a required review an App owes as `running` until it answers the head in a review or comment, then redo the verdict. On any `person`, stop the watch (`unwatch_pull_request` in T3 Code), link what only the user can clear and end with options. On `threads`, address them within the user's grant, or offer to. Ignore `info` for waiting. On `ready`, merge only through a workflow that holds the go, such as /babysit-and-ship.
- **Leave out** filler such as stop, done, list what's open, or something else, and any option the user passed over in both of the last two lists, including a past `a`, though never /babysit-and-ship.

## Answers

The user answers with a letter, a letter and a tweak such as `a, but keep the name`, or their own words. When the reply numbers a list, they can answer `3` to discuss item 3, `skip 3`, or `a, skip 3`; `?` asks for the current step and open items. These answers never get an option line. Picking an option is the user invoking the skill it names. An option never names a user-invoked skill, which Claude Code refuses to the agent; name its command for the user to type, outside the options.

## Workflow handoffs

For a code change the user asked for, read /babysit-and-ship and follow its **Ship by default**. Otherwise, when a stage finishes, the usual `a` is the next unsettled stage:

- /grill-with-docs → /pstack-mode when the build fits one session, or /to-spec when it spans several
- /to-spec → /to-tickets, after a prototype for any open question that running something could settle
- /to-tickets → /implement-spec, or /coordinator for a multi-PR graph
- /wayfinder → /to-spec for the destination it charted
- A Pstack prototype → build the recommended variant through Pstack's Feature playbook, or /architect for its shape
- Code no /review-loop or /thermos pass has seen, off the /thermos line → /review-loop over it, fix its findings, then the step that ships it; it isn't **Done** before that
- Implementation with review findings open → fix them and re-review
- A Clean review without a PR → open a draft PR through /pr
- A draft PR with code /thermos hasn't seen → /thermos, fix in-scope findings, re-review them with /review-loop, then mark it ready
- Open review comments on the user's PR → address them (/review-loop before pushing edits). If another line then applies, append its `a` and reserve `b` for the comments alone
- A PR with nothing left except found work to offer, and no other line here applying, even while checks run → /babysit-and-ship; `b` that found work, else the watch (`watch_pull_request` in T3 Code) while checks, bots, or reviews are still to report, on a draft `Mark #12 ready and watch CI`
- A UI skill finished in UI work → once its fixes are applied, the next in its chain, keeping each skill's gates: new UI /prototype (one web UI piece) or /design-prototype (a page or flow) → /animate → /break-ui → /review-animations → /learn-taste; app motion /remove-animations → /improve-animations → /find-animation-opportunities → /animate → /animation-performance; mobile /pick-ui-library → /gestures → /mobile-native → /animation-performance; app polish /break-ui → /fix-layout-shift → /mobile-native → /review-animations → /emil-design-eng. Start later when an earlier answer is known; a skill in two chains follows the session's chain

On a PR, the /thermos and /review-loop lines offer their pass then /babysit-and-ship as `b`. /thermos covers the whole PR through mark-ready. The pass's fixes, /review-loop's included, and a rebase that keeps patch-ids count as seen. PRs in /review-loop's small-diff tier skip only /thermos.

## Setup

To load these rules at the start of every Claude Code and Codex session, follow [the setup reference](references/setup.md) when the user asks.
