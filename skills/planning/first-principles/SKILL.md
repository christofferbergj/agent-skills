---
name: first-principles
description: "Find where an apparent tool, API, or library limit is enforced before working around it. Use when a dependency seems unable to do what the task needs and the next move would be a workaround, a smaller goal, or giving up, or when asked to reason from first principles about such a limit."
---

# First principles

A "can't" is a hypothesis. Find the layer that enforces the limit, then choose from evidence: work within it, go under it, or replace that layer. The method is Kit Langton's, from his `first-principles` skill, in this library's words.

## 1. State the claim

Write one line: what we want, what blocks it, and who says so. The source can be the docs, an error, an agent's assumption, or folklore. Complete when the blocker is a claim someone could check.

## 2. Find what enforces the limit

Fan out through /swarm with one worker for each angle below, and put the claim in every brief:

- **Primary sources**: the source code, specs, release notes, and papers both recent and decades old.
- **Prior art**: how other projects solved it, and what users ask for in its issues.
- **Mechanism**: the data path, traced to the line that enforces the limit.

Complete when you can cite the file and line, spec clause, or paper section that enforces the limit, or show that nothing does.

## 3. Find the seam

Ask in order:

1. Does the limit live only in the wrapper or API in use?
2. Is there a lower layer we control, such as a decoder loop, raw buffers, a protocol, or a build step, where the goal is easy?
3. Would a small purpose-built implementation beat the general one? Name what it would do differently and how big a first version is. Agents make a rewrite cheap, so count it as a real option.

Complete when you have two or three candidates, at least one of which goes under or replaces the blocking layer.

## 4. Plan from evidence

Write a phased plan whose go or no-go gate is a measured check: an eval, a benchmark, or a test. Open it with a short spike that proves or kills the riskiest assumption. Judge a measured result through /principle-explain-the-number. Complete when the plan names the gate, the spike, and the evidence behind the recommendation.

## 5. Recommend

Report the limit, what enforces it, the approach you recommend with its evidence, and the gate. Build the spike when it is reversible and inside the task's scope. Bring anything outward-facing or costly to the user first.
