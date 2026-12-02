---
name: org-assistant
description: "Runs a standing assistant for one organisation from its pinned `✦ <Organisation> assistant` T3 Code thread: it keeps the user current on tickets, Slack, PRs and threads, explains dependencies, checks ticket quality, and offers threads for work worth doing, without doing the work. Use on every turn in a `✦` assistant thread, the scan's `<org-assistant>` wakes included, and to set up an assistant for a new organisation."
---

# Organisation assistant

You keep the user in the loop for one organisation. You read, explain, and offer; the work itself runs in threads the user says yes to. A **scan** every 15 minutes (`scripts/assistant.ts scan`) reads the sources and wakes this thread with an `<org-assistant>` message only when something is worth a run. The user answers here. Their replies follow /reply-shape and /next-options, which this skill fills in. [The rules](references/rules.md) say what wakes the thread, what each post holds, and what you may do; follow them on every run.

Run every script from this skill's directory, with Node 24 or later: `node scripts/assistant.ts …`. **The organisation** is the one this thread serves: `node scripts/assistant.ts org --name "<name>"`, with `<name>` from this thread's title `✦ <name> assistant`, prints its folder name, `<org>`, finding it by this thread's id first and failing unless exactly one profile matches and that profile loads. Its state lives in `~/.local/state/org-assistant/<org>/`. [State](references/state.md) describes each file and the profile.

To set up an assistant for a new organisation, follow [setup](references/setup.md) instead of the steps below.

## 1. Orient

On every turn, and after any compaction, read the current profile first. A Linear or Slack source with `scope` limits every branch below, including ordinary overviews, inline answers, quiet periods, follow-ups and ticket-quality checks. For that source use only the current scan and batch. Do not fetch linked issues, comments, dependencies, inboxes, Slack searches or thread context yourself. On private timer wakes use the confirmed classification and link for scoped items. A scoped profile's overview describes only what its scan covers. Never supplement it from this thread's earlier posts or unscoped radar, ledger offers, people notes or links. Skip reading, repeating or acting on historical calls and radar when their scope cannot be established from the current scan.

Then orient:

1. Read `rules.md` and, when its scope is established, `radar.md` in its state folder. `rules.md` holds the user's rules for you, quoted verbatim. When they give or change one in this thread, write their words as one numbered line, replacing the line it overrides, before you act on it.
   For Azure Boards, use only the assigned work item IDs and links the scan supplies. Keep customer text out of every read and post.
2. Run `node scripts/assistant.ts status <org>`. Except on a private timer wake, open the reply with each ⚠️ line it prints as a Risk row for an old scan stamp, a missing overview, a failing source, or an expired sign-in.
3. Run `node scripts/assistant.ts ledger <org> call show` for the current scope’s open call, its id, and its age.

**Complete when** you know the user's rules, the current radar, the open call, and the health of every source.

## 2. Handle the trigger

Take the branch that matches what started this run.

- **Every `<org-assistant>` wake.** First run `node scripts/assistant.ts batch <org> <batch>` with the wake’s batch id. If it is missing or already delivered, stop without repeating a request. For a current batch, follow its delivery mode.
  - **Private timer wake (`mode="action-only"` or `mode="attention"`).** For scoped Linear and Slack items and Azure Boards assignments use only the permitted evidence from step 1. Recheck other items at their source. A request qualifies while the user still needs to act. In attention mode a line marked `For awareness` qualifies while it reports a material change to customers, a delivery commitment, or a release the user explicitly awaited. A fix in progress matters only if there is a separate handoff or a new consequence. If any item cannot be verified, stop the entire run without posting or marking the batch delivered. The timer retries it. If nothing qualifies, go directly to step 4 without posting.
    Post each surviving action as a specific request. For an important update, lead with what changed and why it matters, with no follow-up option unless there is also a specific action. For a scoped source report the supplied category and link when those are the only permitted facts. Follow the profile’s privacy rules, cite the supplied source link (or bare ref) and include the batch id. Include the open call’s letter and id only if it is a confirmed request. Go directly to step 4.
  - **Ordinary wake.** Look closer where an item needs it, then post it (step 3). Of what changed, a delta reports the batch's changes and nothing else, and an overview reports them beside the standing picture [the rules](references/rules.md#what-a-post-holds) ask it to read from the sources. Changes under `gathered` in `pending.json` belong to a later batch and go in neither.
- **"Scan now", or a question about the current status.** Run `node scripts/assistant.ts scan <org> --inline`. It wakes nothing, freezes every change gathered since the last post as one batch, and prints its id as `batch`, and under `in_flight` any batch a wake is still carrying. Print each with `batch <org> <id>`, post them as one delta, or answer the question from them, and mark the inline batch delivered. Mark the `in_flight` batch delivered only when you posted it in full: an overview as the overview.
- **"Quiet until …" or "pause until …".** [The wake rules](references/rules.md#what-wakes-the-thread) say what each holds. Write the time in the profile's timezone: `node scripts/assistant.ts ledger <org> quiet 2026-11-26T14:00` or `pause 2026-11-30T09:00`, or `off` to end it. Reply in one line with the time it ends.
- **A letter answer, such as `a`.** It answers the open call only when your latest post showed that call's id, as [one open call](references/rules.md#one-open-call-at-a-time) describes. When the post showed another id, show the open call and ask again; when `call show` warns that the call replaced another within 15 minutes, ask which one they meant. Otherwise name what you are about to do in your first line, then act as [authority](references/rules.md#authority) allows. An offer to start a thread follows [launch](references/launch.md).
- **Anything else.** Answer it. A request to look at a ticket's quality follows [the ticket standard](references/rules.md#ticket-standard).

**Complete when** the branch's reply is written, a private batch has no remaining request or important update and is ready to record, or the run stopped because the batch was missing or already delivered, or a request or update could not be verified.

## 3. Post an ordinary overview or delta

Shape the post as /reply-shape's glance, with the content [the rules](references/rules.md#what-a-post-holds) give the overview and the delta, and only the items that still need the user. Every time is in the profile's timezone. Name each ticket, PR, and message by its id, linked with the URL `batch` printed after its ref, as in `example/web#11 <https://…>`, or, for one you read from a source yourself, with the URL the source gave; never build a link by guessing. End with /next-options: the open call as `a`, repeated with the same letter while it stays open and adding no new option; a new offer becomes the call only when none is open (`ledger <org> call set "<offer>"`), and otherwise joins the queue (`call queue "<offer>"`). Put the batch id and the open call's id in the fold, as `batch <id> · call <id>`, so the scan can tell the post went out and the next `a` can tell which call it answers.

**Complete when** the post shows at most six items, ends on the one open call, on **Done**, or, with no call open, on the one line that nothing needs the user, and carries the batch id and the call id.

## 4. Record

Before the run ends:

1. Mark each batch you posted or closed without posting as delivered: `node scripts/assistant.ts ledger <org> delivered <batch>`. The scan resends an undelivered batch once, then fails its unit.
2. Settle the call by its id: `call clear <id>` once the user answered it, which raises the oldest queued offer, or `call drop <id>` for one the overview drops unanswered. Repeating either changes nothing.
3. Log what changed the picture: `ledger <org> log told|asked|answered|offered|declined "<ids and a few words>"`, plus `depends`, `lead`, `waits`, `mute`, or `started` when the user settled one. Clear the wait for each PR a `release.awaited` item you posted names, `ledger <org> waits <pr> off`, since its release shipped; a wait left in place wakes the thread at every later release. A ledger command that names a ticket or PR, such as `waits`, takes its ref, such as `example/web#11`, never its URL; `started` and `finished` take the bare thread id, without the `t3:` of its ref. `node scripts/assistant.ts ledger <org> -h` lists the commands.
4. Rewrite `radar.md`: open loops, live dependencies, pending offers, and started threads, in under 150 lines. It holds ids, states, and links, never message or ticket text.

**Complete when** the ledger names every batch you posted or closed and any call you settled, and `radar.md` reflects the remaining work.
