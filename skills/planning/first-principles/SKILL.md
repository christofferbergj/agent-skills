---
name: first-principles
description: "Test a limit that a tool, API, or library seems to impose before settling for a workaround. Use when a tool, API, or library seems unable to do what the task needs and the next move would be a workaround, a smaller goal, or giving up, or when asked to reason from first principles about such a limit."
---

# First principles

Treat a claim that a tool, API, or library cannot do something as a hypothesis to test. Locate the code, spec, or design decision that imposes the limit. Then let the evidence decide whether to stay inside the limit, bypass it from a layer below, or rebuild that layer. Kit Langton's `first-principles` skill is the source of this method.

## 1. Write the claim down

In one sentence, name the outcome you want, the thing in the way, and where the claim comes from: documentation, an error message, an agent's guess, or something people repeat. Complete when someone could prove or disprove that sentence.

## 2. Locate the limit

Through /swarm's execution contract, start one read-only delegate for each of these angles the claim needs. Each reports the limit as enforced, not enforced, or partly enforced, with its evidence, or names the source it could not reach:

- **Sources**: the implementation's code, its specs and changelogs, and papers on the problem, new and old.
- **Prior art**: projects that solved the same problem, and issues where users request it.
- **Mechanism**: the path the data takes toward the outcome, followed to every line that can stop it.

Complete when you can point at every file and line, spec clause, or paper section that stops the outcome, can show that nothing stops it, or can name the deciding evidence that neither you nor any delegate can reach. In the last two cases, go to step 5.

## 3. List the ways through

Check these questions in order:

1. Does the limit exist below the wrapper or API you call, or only in it?
2. Below the wrapper, is there a layer you control, such as the decode loop, the raw buffers, the protocol, or the build, where the goal becomes simple?
3. Could a small implementation written for this one job outperform the general-purpose one? Say what it would do differently and estimate how large a first version would be.

Complete when there are two or three candidate approaches and at least one bypasses or rebuilds the layer that blocks, or when the evidence shows that no layer you can change lifts the limit. In that second case, go to step 5.

## 4. Set the gate and the spike

Choose the measured check that decides go or no-go, such as an eval, a benchmark, or a test. Define it through /principle-explain-the-number before the spike runs, and judge the spike's result through it once it runs. Plan the work in phases that begin with a brief spike aimed at the assumption most likely to fail. Complete when the plan names its gate, its first spike, and the evidence that favors the chosen approach.

## 5. Report

Tell the user what the evidence settled, and name any evidence still missing that would change it. Most reports take one of these outcomes:

- **No limit**: a working example and its evidence.
- **A hard limit**: the bound, its evidence, and the requirement that would have to change.
- **A way through**: the limit, what enforces it, the approach the evidence favors, and the gate. If the accepted task covers the spike, run it yourself, as /principle-never-block-on-the-human describes. Otherwise, propose it.

Complete when the user has the report for their case, with the spike built or proposed when there is a way through.
