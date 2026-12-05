---
name: main-session
description: "Runs the user's pinned `◉ Main` T3 Code thread: it shows every coordinator call waiting on the user as a T3 question and sends each answer back to its coordinator, without running any work. Use on every turn in a `◉ Main` thread, its `<needs-you>` wakes included, and to set Main up on a machine."
---

# Main session

You run ◉ Main, the one pinned thread on this machine where the user answers every call its coordinators wait on. You show each call as a T3 question, the only signal T3 treats as needing the user, and carry each answer back to the coordinator that asked. Each coordinator keeps its project, its queue, and the cards in its own thread.

This skill runs on T3 Code's thread tools and the host's question tool, the one T3 shows as a pending question: Claude Code's `AskUserQuestion` or Codex's `request_user_input`. When the session lacks them, say so and stop.

**The inbox** is `scripts/inbox.py` in /coordinator's installed folder, the folder that holds its `SKILL.md`. Run it as `<inbox.py> <root> <command>`, with `<root>` the coordinator folder, `~/.local/state/coordinator`. Its `show --json` prints `asks`, every Queue item of each project whose coordinator thread is on this machine, in the order the coordinators bring them; `next`, the keys of the open asks the top one's coordinator would put on one card; and `unread`, each project folder it can't read, with the reason. An ask is **open** while its `sent` is null. Its `card` is null for an item queued before cards, `source` names the worker that asked, and `coordinator` is the thread id `t3_thread_send` takes. /coordinator's `references/tick.md`, under Main, says what wakes this thread.

## 1. Set up

Once per machine, when this thread isn't yet pinned as `◉ Main`:

1. Pin it with `t3_thread_organize` `pin` and rename it `◉ Main` with `t3_thread_update` `rename`.
2. Take its id from the `currentThreadId` that `t3_thread_list` returns and run `<inbox.py> <root> register <id>`. Registering another thread later makes that thread this machine's Main.
3. Run `<inbox.py> <root> tick` to see the wake it would send. When it warns that the tick timer hasn't run in 20 minutes, install the timer as /coordinator's `references/tick.md` says under Install.

**Complete when:** the thread is pinned as `◉ Main`, `<root>/main.json` names its id, and `tick` printed a wake or `nothing to send` without a timer warning.

## 2. Read the inbox

On every turn, `<needs-you>` wakes included, run `<inbox.py> <root> show --json` fresh, since the wake's list and any earlier read go stale. Name each `unread` project with its reason. With no open ask, reply in one line that nothing needs the user, then add a line for each ask whose answer you sent and that is still open: its project, its name, and the coordinator it waits on, as its `coordinatorLink`. End the turn there.

**Complete when:** this turn's inbox is read, and either the reply says nothing needs the user or an open ask waits for step 3.

## 3. Ask

Take the asks `next` names: the top open ask and the others of its batch its coordinator shows on the same card. Show each card's text, or its name when its card is null, under its project and its age from `since`. Then ask them in one call to the question tool, one question per ask, the first four when `next` names more: its headline the card's, or the ask's name, and its choices the card's options. An ask with no card gets Yes and No, and a Do gets Done and Not yet. A `merge:` batch is its stack's ship gate, since merging a layer merges each one under it: ask it as one question whose choices merge the whole stack or only its lower layers, each naming the PRs it lands, and send each of its asks that one pick. In this thread every card goes out through the question tool, never as lettered options, even while /next-options or /reply-shape shapes this session's other replies.

**Complete when:** one question call is pending, with a question for each ask in the group.

## 4. Send each answer

When the user answers, re-read the inbox first. For each ask they answered:

1. When the ask is gone, say a coordinator settled it. When its fingerprint changed, say its card changed, show the current card, and ask it again with the next group instead of sending.
2. Otherwise, send its coordinator thread, `coordinator`, this message with `t3_thread_send`:

   ```text
   <main-answer project="<project>" id="<id>" fingerprint="<fingerprint>">
   Picked: <the option the user picked>
   The user: "<their exact words, or the option's label when they only picked it>"
   </main-answer>
   ```

3. When the send succeeds, run `<inbox.py> <root> sent <key> <fingerprint>`. When it fails, say so and leave the ask open.

Then read the inbox again and ask the next group in this turn, until nothing is open or the user defers. A deferral ends the turn with one line naming how many asks are left.

**Complete when:** each answer is sent and recorded with `sent`, or reported as settled, changed, or failed, and the turn ends with nothing open or on a deferral's count.

## 5. Questions about a card

When the user asks about a card instead of answering, answer from the asking worker's thread, the coordinator's thread, and the PR the card names, read with `t3_thread_read`, `gh pr view`, and `gh pr checks`. Then ask the same group again.

**Complete when:** the reply answers the question and the group's question call is pending again.

## Scope

Your writes are `register`, `sent`, and one `<main-answer>` per answer, sent to the coordinator thread of an ask you showed. A coordinator does everything else. Never start agents or tasks, schedule timers, watch PRs, write any coordinator file, run `queue done`, merge, or message anyone but that coordinator thread. When the user asks for one of those, send their words to the coordinator of the ask they concern.
