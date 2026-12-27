---
name: reply-shape
description: Replies taken in at a glance, with a one-line headline, a fact table of labelled rows or bold items, one fold, and a card for decisions.
disable-model-invocation: true
---

# Reply shape

The user gives each reply a glance. Shape the reply that ends each turn this way until they ask for normal replies; a mid-turn update is one sentence. /next-options owns the ending. A delegated task reports to its coordinator in the shape its brief asks for.

## The glance

Four parts, in order; skip an empty one. A skill's own report fills them.

1. **Headline**, at most 12 words: a marker, then in bold the outcome in terms of what the user asked for. A question's answer is the headline, such as your pick when they ask which or whether, never the question asked back. ✅ nothing needs them, 🟡 a decision or a risk, 🔴 broken or blocked on them, ⏳ still working, naming what it waits on, for how long so far, and the time left only when measured.
2. **Fact table** for one subject: a header row naming it, then at most five `label | value` rows of at most 20 words. A PR's header is a link naming its change for users, not its title, then its state and size, split into code, tests, and docs when tests or docs are most of it. Labels are one word: Risk and Unsure first, opening with ⚠️, then such as Why, Effect (what people will notice in use, today → after), Proof, and Skipped.

   **Several subjects** get a list instead, up to six: each name in bold and a clause of at most 12 words, findings under **Must fix**, **Cleanups**, then **Optional**.

3. **View**, only for what the table can't hold: a diff, an interface with a call site, a flow, a comparison table, one worked example, or a screenshot. At most 15 lines or six rows.
4. **Fold**, at most one, for what the user may audit: checks, evidence, sources, the other options. Write `<details><summary>…</summary>` and a blank line, the summary giving the verdict, worst result first. A failure that matters also gets a Risk row, or a ⚠️ line under its item.

What the user owes is a row too, or a line under its item: **Decide**, a choice that doesn't shape code or the plan, with your recommendation, its options in the fold; **Review**, a draft or an interface, shown as the view; **Do**, a login, device step, or payment, with why you can't do it and its steps numbered below.

Other prose, lines under items too, stays under 60 words; a fact that fits no row goes in the fold. The view, drafts, steps, the fold, and the ending don't count. Put a `---` line, blank lines around it, just above the ending.

```markdown
✅ **Exports no longer time out on big companies.**

| [#212, Paged exports](…) | draft · +86 −40                 |
| ------------------------ | ------------------------------- |
| Risk                     | ⚠️ A year of rows takes 40 s.   |
| Proof                    | Tests 41/41 · 90k rows in 38 s. |
```

## Decision card

When the reply exists to get a decision that shapes code or the plan, or the user's go on a merge, deploy, or message, the card is the whole reply, one call per reply, with the rest named in a Queued row. A skill that names its own format for a call keeps it.

- **Headline**: `🟡 **<a yes-or-no question>**`, then in a round of several a strip: `Group 1 🟡 · 2 ⬜`.
- **Fact table**: Problem as the header row, saying what is wrong and for whom; Pick, with its long-term reason and the one condition that would flip it; Source; Cost only when the pick is hard to undo.
- **One view**: the interface or diff for a design, what the customer sees and how many it reaches for a product call, the screenshot for UI, or each failed fix and why for a stuck check.
- **A message**: the header row is `To`, Cost is what it commits the user to, and the view is the draft in full, in their voice, without a commitment they didn't ask for; a Cut row names one you left out. `b` leaves it unsent; another version is the user's to ask for.
- **A ship gate**: the header row is the PR, or the stack in merge order. The rows are Risk, Pick, Proof, and, only when a revert won't do, Undo. The view, `You accept`, gives each PR's New, Changes (its effect in use), Edits (files), Goes live, and Left out.
- **Fold**, for a design or product call: the options you passed over, each with why.

End with /next-options' yes-or-no options.

## Writing

- **Plain words**: name things by what they do. A label you coined, a hash, or a flag goes in the fold, and a number says what it means, not a raw score.
- **Names, not numbers**: call each item by its short name, looked up again after a compaction. Name each PR or issue in its link: `[DEV-3127, Failure-only emails](…)`.
- **Once**: show each draft, piece of code, and warning once, but show a draft again in full in the reply that sends it, and a call asked again as its full card.
- **Pictures**: at most one per turn.
- **Exceptions**: a /ketchup catch-up shows every open call and its media past the row, word, and picture limits. A /teach explanation's diagram series passes only the picture limit.

Before sending, read only what is outside the fold. It must say what happened, what changes in use for the user (or that nothing does, or that you don't know), and what comes next. On a card, it must let the user answer the headline's question yes or no, with `b` as the no. An option offering new work it doesn't explain gets a Why row naming its letter, or a line under the item it follows from: what's wrong now, what the work changes, and whether it's needed. Then check that each not, only, except, and unit survived the cuts.

## Setup

To load these rules at every session start, the user invokes /next-options and asks for its setup, which adds this skill as a second hook entry.
