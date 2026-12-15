---
name: council
description: Trigger this if the user says 'council'.
---

# Council

Before auditing, address outstanding PR comments, fix known issues, and run
checks (skip fixes to code being replaced).

Run one read-only delegate per model maker in parallel (one strong model from
each maker the session can reach, at high reasoning effort, such as Claude
Opus and GPT Astra, or whichever models the user names).

In T3 Code, call `orchestrator_capabilities` without `search`, since a search
filters every provider's list. A named member runs on the provider that lists
it. Otherwise take every provider with `canRunChildTask: true`, and make its
first listed model its member: the top of its model list in T3 Code, which the
user can reorder there, decides over model names. Instances of one driver
count once. When the session's own instance lists a model, the member is its
first listed model and runs on that instance's `providerInstanceId`. Otherwise
the member is the first listed model of the first instance that lists one, and
it runs through /swarm's T3 route with no `providerInstanceId`, which places
it. A driver none of whose instances lists a model has no member; report it.
Seat one member per maker, the company a model's id names, such as `claude-`
for Anthropic or `gpt-` for OpenAI. When two providers' members share a maker,
keep the maker's own harness, such as Codex for OpenAI. Start every member in
parallel through /swarm's T3 route. Elsewhere, seat two members: the session's
model and the counterpart through /swarm's cross-vendor route.

On every route, pass each member's model and `high` effort. A Codex member
takes only its `serviceTier` from /swarm's `review-full` target in Claude Code,
or its `judgment-and-prose` target in Codex. If fewer than two makers are
reachable, or a member is unavailable, report it instead of substituting. A
member is unavailable when it still fails after its route's one retry, or when
its Codex target is `fallback`; take none of /swarm's other routes or models
for it.

For code reviews or `council N`, ask each delegate for a score out of 10. Tell
them to flag low-value or redundant tests and not deduct points for missing
permanent tests on narrow fixes or UI polish when proof is provided. Give each
code-review delegate the proof and report lines of /review-loop's reviewer
brief.

## Running rounds

- Verify each delegate's findings against the code as results arrive, as
  /review-loop's Verify and merge step does, but do not edit files until all
  delegates finish the round.
- Fix real bugs and run fresh rounds until every delegate hits `N/10` (or is
  satisfied), stopping sooner where /review-loop's step 5 stops.
- Fight scope creep: never add tests or helpers just to chase nits or higher
  scores. If the PR size starts to grow meaningfully from review changes, stop
  immediately and check with the user.

## Reporting

Report all results in the thread. If a PR is open, edit the PR description (do
not post a comment) to place this table right after the description's Evidence
section:

```markdown
## Council review

Rounds: 2

| Delegate    | Round 1 | Round 2 |
| ----------- | ------- | ------- |
| Claude Opus | 7/10    | 9/10    |
| GPT Astra   | 8/10    | 10/10   |
| Gemini Pro  | 7/10    | 9/10    |
```

Write `no score` if a delegate omits one; never invent a score.
