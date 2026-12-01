---
name: pr
description: "Use when writing a PR body."
metadata:
  credits:
    skill: show-me
    author: Dex Horthy
    organisation: Humanlayer
    url: "https://github.com/humanlayer/skills/blob/main/plugins/show-me/skills/show-me/SKILL.md"
---

Use this template for writing the PR body:

```markdown
## Summary

<the problem in one paragraph>

<one plain sentence, then the fastest way to try the change>

<diagram, diff-sketch, or tree>

## Evidence

**Reviewed:** <the final review's verdict line, reviewer counts, and head SHA>

<or: **Not reviewed:** <reason>>

<optional: one line naming the captures' source, viewport, and baseline>

**<view>**

| Before       | After        |
| ------------ | ------------ |
| <screenshot> | <screenshot> |

<or, when there is no real before:>

| <state>      | <state>      |
| ------------ | ------------ |
| <screenshot> | <screenshot> |

<for a change best seen in motion, give the action and what to watch>

### <view and action, before or after>

<standalone video reference>

<when the diff changes UI and has no visual capture:>

**Not verified on <surface>:** <reason>

- **Before:** <output/failing test run>
  **After:** <output/passing test run>

**Limits:** <what failed, couldn't run, or got worse, and what nobody has checked, or none>

## Merge Danger

**Door:** <one-way or two-way>

<optional: description>

**Blast Radius:** <one-word description>

<optional: potential ramifications of merge>

<details><summary>ELI5</summary>

<two or three plain sentences someone outside the project would follow>

</details>
```

## Sections

Skip all preambles and keep prose brief. Most readers stop early, so the order puts what matters first. Spend length only on what a reviewer needs and can't get from the diff, such as how a mechanism works or why this approach beats the obvious one, never on file lists, commit lists, a restatement of the diff, or sections that repeat each other. Snippets and captured output are evidence and don't count against it. Resolve the project's domain vocabulary through /domain-modeling and use its established language.

### Summary

Open with the user's goal and the problem in one paragraph: what was wrong or missing, for whom, how it showed up, the cause when it isn't obvious, and what changes, with real numbers when there are any.

Right after it, give the fastest way to try the change, ready to paste or click and introduced by one plain sentence. Leave it out only when there is nothing a reviewer can run.

- **Page or UI:** the preview deployment URL of the changed page itself, not the deployment root: take it from the deployment bot comment or the deployment status, then add the path.
- **Package or CLI:** one command that runs the PR build, such as a pkg.pr.new install comment turned into `npx https://pkg.pr.new/<package>@<pr> <command>`; install-then-run only when the package has no command to run.
- **API:** a snippet someone can paste.
- **No preview or PR build yet:** the local command, and say the link will follow.

Open each link once to check it serves the change. Then pick the smallest view that makes the key point clear.

- Show logic or an algorithm as pseudocode:

```text
on(save)
  if content is unchanged
    return cached result
  write new content
  return fresh result
```

- Show runtime control flow as a call tree:

```text
submitForm
  createSession
    persistPrompt
    launchAgent
  navigateToSession
```

- Show UI structure as a component tree, including state and module boundaries that matter:

```text
<SessionPage> (apps/example/src/routes/session.tsx)
  useSessionEvents()
  <SessionToolbar>
    <RunSkillButton> (packages/ui)
```

- Show file responsibility or a broad refactor as a shallow file tree:

```text
src/
├── commands/       # parses user actions
├── sessions/       # owns session state
└── transport/      # sends API requests
```

- Show component interaction, control flow, or data flow with Mermaid:

```mermaid
sequenceDiagram
    participant User
    participant UI
    participant Daemon
    User->>UI: choose command
    UI->>Daemon: send expanded prompt
    Daemon-->>UI: stream result
```

- Use `diff` when the point is what changes and the surrounding shape already exists. Match the diff shape to the topic.

For a component change:

```diff
 <SessionPage>
   useSessionEvents()
   <SessionToolbar>
+    <RunSkillButton />
   <SessionTimeline>
+    <SkillResultCard />
```

For a file-layout change:

```diff
 src/
 ├── commands/
+│   └── show-me.ts       # expands the slash command
 ├── sessions/
-└── transport.ts
+└── transport/
+    ├── client.ts
+    └── stream.ts
```

For a call-tree or call-stack change:

```diff
 submitForm
   createSession
     persistPrompt
+    expandSkillMention
     launchAgent
-  navigateToSession
+  navigateToSession
+    subscribeToEvents
```

For a state or control-flow change:

```diff
 on(save)
-  write content
+  if content is unchanged
+    return cached result
+  write new content
+  invalidate cache
```

- Show the whole block when most of it is new, when omitted context would hide ownership or order, or when the user needs a copyable target shape:

```ts
function expandSkill(command: string): string {
  const skillName = command.slice(1);
  return `use the ${skillName} skill`;
}
```

#### Guidance

Place each visual next to the short text it supports. Keep only the calls, files, props, states, and boundaries needed to answer the user's current question or the options to resolve the current discussion point.

You may use one of these, you may use several, it is unlikely you will use all of them. Use your judgement and don't overwhelm the user.

### Evidence

Concrete evidence that the change works: what the author saw, so the reviewer doesn't have to rebuild it. Prose that describes a change is a claim, not evidence. Show a before and after when both exist; otherwise show the states the change adds.

Open it with the review status: `**Reviewed:**` with the final review's verdict line, reviewer counts, and head SHA, such as /review-loop's Clean line, or `**Not reviewed:**` with the reason. When the diff changes UI source and Evidence has no screenshot or video, add `**Not attached:**` when GitHub refused captures you took, or `**Not verified on <surface>:**`, naming the view or route and why it went unchecked. A refactor of UI source counts, even when nobody should see a difference. Before publishing, run `node ~/.agents/skills/pr/scripts/check-evidence.ts --body <file>` from the PR branch's checkout after committing, or the same script beside this skill where it is installed elsewhere, adding `--base <ref>` for a stacked PR; it names what Evidence still lacks.

Pick the evidence that fits the change, one item for each row it touches and for each behaviour a reviewer would check separately, so two unrelated fixes get two pairs; a screenshot proves a layout and nothing about speed. Source code, configs, and styled diffs are not evidence, since the reviewer already has the diff. Don't restate checks CI runs and shows green, such as lint, typecheck, or tests; state the checks you ran because the repository has no CI for them, and manual checks on a real device, project, or browser. Put output longer than about 20 lines in a `<details>` block under a one-line verdict:

| Change                     | Evidence                                                                                                                                                                              |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| UI                         | Apply the capture rule below to each visible behavior. Include a phone width when layout is involved.                                                                                 |
| CLI, script, or build      | The real output of the same command on the base and on this branch, exit code included, copied as it ran. Give both sides the same fixtures or fakes, not a live account.             |
| Bug fix                    | The same input on both sides with each result, and the regression test, named in pseudocode, failing on the base. When it can't run there, such as code the base lacks, say so.       |
| Performance                | What was measured and how (machine, runs, inputs), the numbers on both sides, and their spread across runs.                                                                           |
| AI or agent behaviour      | The same real prompts on both sides, how the answers were graded, time and cost per answer, and where the grading is unreliable. Show the tool calls or traces, not only the answers. |
| Agent instructions or docs | A run that follows the new text and shows the behaviour it changes, or a line saying none ran.                                                                                        |
| New API or feature         | The code a caller writes to use it.                                                                                                                                                   |
| Anything else              | A small table, a diagram, or a page comparing both versions.                                                                                                                          |

Keep it honest:

- After is this branch. Before is the base branch, production, or the last deploy, captured from its own checkout or deploy; never revert or stash this branch to make one.
- Look at every capture before uploading it, and check it shows what changed. An upload can't be deleted, even after its reference leaves the body.
- Embed the evidence; never only describe it, as in "screenshots are attached". Use only output you captured, never a placeholder to fill in later. A code or `diff` block holds real output only, so write a bare summary such as "31 passed" as a sentence.
- Change one variable per proof. When an unrelated failure on the base hides the behavior, isolate it with a fixture, a narrower command, or a disposable worktree, and say so.
- Capture demo or sanitised data only: no real users, tokens, emails, or private messages; when you redact a token or ID, say where.
- End Evidence with `**Limits:**`: what failed, couldn't run, or got worse, and any part of the test plan nobody has done, or `none`. Never drop a limit to keep the body short.
- For a security fix in a public repository, describe the impact at a high level and keep reproductions, payloads, and exploit steps out of the body until the fix is released, following the project's security policy.

Before drafting a UI PR, identify what the reviewer should try and what they should see for each changed behavior. Use existing browser captures or capture the example when practical. Choose the medium per behavior:

- Use matched screenshots for a state the reviewer can judge in one frame, such as a toolbar gap or an empty search result. When the labels alone leave either point unclear, caption the pair with how to reach the state and what to inspect.
- Include a short video when the change happens over time, even if the PR already has screenshots. Start just before the triggering action and keep recording until the result settles. Caption it with the action and what to watch, for example, “Switch from annual to monthly billing and watch whether the currency label moves as the price changes.”
- For a PR that changes both kinds of behavior, publish the representative stills and clips together. Measurements can quantify a shift beside its clip.

Match the viewport, data, starting state and action on the base and branch when both can show the behavior. For a new view or flow, label the new states or show one walkthrough. When opening a PR with reviewed captures, publish them with the description. If the required creator accepts text only, open one draft there and attach the captures to that draft. Follow [the screenshots reference](references/screenshots.md) to check rendered Evidence before handoff and preserve it on later edits.

### Merge Danger

Describe whether it's a one-way or two-way door. You can walk back through two-way doors, but not one-way doors. A PR that is cheap to roll back is lower risk. Changes that involve destructive actions or hard-to-reverse decisions are one-way doors.

The blast radius is the potential impact or scope of the changes introduced by this PR. Consider all possibilities. Examples are layout shift, breakages for consumers, mobile responsiveness, etc.

### ELI5

Close with a folded `ELI5` of two or three plain sentences someone outside the project would follow, such as a reader skimming the changelog. If you can't write them, the change probably isn't clear yet.

Complete when:

- the description matches the final diff;
- a reviewer can try the change from the line after the opening paragraph, or there is nothing to run;
- every claim has evidence next to it or says why there is none;
- no check CI already shows green is restated, and every unverified part is stated;
- every paragraph explains something the diff doesn't;
- nothing in it is invented: no number, result, or run you didn't see;
- the proposed body passes the local `check-evidence.ts` preflight;
- each visible change over time has a playable example or a limit explaining why it could not be shown;
- after an authorized publication or body edit, each expected capture appears in rendered Evidence, or the handoff names the missing capture and observed upload limitation;
- it identifies merge risk; and
- its ELI5 uses no term a reader outside the project would need explained.

Use the invoking repository's contribution format when it overrides this default; the check then doesn't apply. This skill writes descriptions; publication follows the user's action grant.
