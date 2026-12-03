# fix-layout-shift: source and adaptations

## Source and credit

- Original author: Emil Kowalski.
- Canonical source: [emilkowalski/skill](https://github.com/emilkowalski/skill).
- Original skill and resources: [`skills/fix-layout-shift`](https://github.com/emilkowalski/skill/tree/f2a50de0df80919bea4a498af1c7d2b38bce5ebf/skills/fix-layout-shift), with `SKILL.md`, `CATALOG.md`, and a measuring script in `scripts`.
- Tracking policy: upstream `main`; review the listed skill directory and the license.
- Imported from commit: `f2a50de0df80919bea4a498af1c7d2b38bce5ebf`.
- Reviewed through commit: `f2a50de0df80919bea4a498af1c7d2b38bce5ebf`.
- Fidelity checked through: `f2a50de0df80919bea4a498af1c7d2b38bce5ebf`.
- Last upstream review: 2026-12-03.
- License: [MIT, copyright 2026 Emil Kowalski](LICENSE), retained from the [pinned upstream license](https://github.com/emilkowalski/skill/blob/f2a50de0df80919bea4a498af1c7d2b38bce5ebf/LICENSE). Retain the notice with derived material.

## Local adaptations to preserve

- The [library-wide adaptations](../../agents/maintain-skills/references/ADAPTATION.md#library-wide-adaptations) apply; this list holds only this skill's own divergences.
- **Fixes to upstream's defects in `scripts/shifts.cjs`, by the owner's decision on #165 (2026-12-03):** fix them here rather than report them upstream, and keep tracking upstream so its later changes still merge. Each fix names the code that holds it. Drop a fix once upstream fixes its cause.
  - **Shifts across navigations** (`recordShifts`, `observeShifts`' `send`, the document check in `cls`, the page tag in `writeReport`): upstream kept the shifts and the load-or-flow phase in `window`, so a flow step that loaded a new page lost every earlier shift and labelled the new page's shifts as load.
  - **Hostile page input** (`toShift`, `box`, `finite`): the page's own scripts can call the binding that replaced `window`, and the report is read by an agent.
  - **Failures shown as failures** (`watchLoads`, the `supportedEntryTypes` guard and document marker in `observeShifts`, `assertObserved` in `recordShifts`, `reason`, `row`, the `.catch` in `run`, and the `failed` cell in `writeReport`): upstream reported a page that answered 404, or that it couldn't observe, as `✓ 0 shifts, CLS 0`, and stopped the whole run when one measurement failed to set up. A form a flow submits that comes back with its validation errors (400 or 422) is still measured, since that page is what the flow tests.
  - **Runs replace only complete runs** (the staging folder in `run`, and `compare`'s check for it): upstream deleted the last run before starting, so a failed retry lost the baseline. Keeping the older run means a failed rerun of the after run would leave videos that predate the latest fixes, so `compare` refuses them. `run` also refuses configs that would publish the wrong pages: the label `compare`, nothing to measure, and a flow without `route` or `steps`, which upstream measured as another page.
  - **One video per target and width** (`artifactNames`): upstream named videos by slug alone, so `/` and `/home`, or a flow named after a route, overwrote each other's video, and a target listed twice recorded over itself.
  - **Comparisons** (`compare`, and the CLI dispatch at the end of the file): upstream paired videos by file name and skipped the unmatched ones, so a changed config compared the wrong pages or dropped pages silently, and old videos stayed among new ones. Each refusal says how to repair the run without recording the baseline on fixed code. Upstream's `compare` also threw outside the CLI's promise chain, so its errors printed as stack traces, and a missing ffmpeg read as `ffmpeg failed on <file>`.
  - **CLS** (`cls`, the raw `t` and `value` in `observeShifts`, and the rounding in `writeReport`): upstream rounded each shift to four places before summing and ended windows with `>`, where Google's web-vitals library compares with `< 1000` and `< 5000`.
  - **Signed-in sessions** (`login`): upstream fell back to `auth.json`, which `run` never loads, and wrote the session readable by other accounts.
  - **Header:** upstream left out `npx playwright-core install ffmpeg`, which recording needs, and the full ffmpeg `compare` needs, since Playwright's build can't encode H.264.
  - **Testability:** the script exports `artifactNames` and `cls`, and runs its CLI only when run directly.
- **Fixes to contradictions in `SKILL.md`, by the same decision:**
  - **Phase 2, setup and run:** upstream named only Playwright's ffmpeg, which can't build Phase 6's videos, and never said what to do when `run` fails.
  - **Phase 2, no browser:** upstream allowed work without a browser but kept completion criteria that need one: the videos, the flows, the after run, and the before/after CLS.
  - **Phase 3 criterion:** upstream never put the flows in the `before` run, so Phase 6 had no before video to compare them with.
  - **Phase 5 criterion:** upstream required a fix for every cause, while Part 3 of the output lists causes outside the code.
  - **Phase 6:** upstream sent every outline left in the after video back to Phase 4, including movement Hard Rule 3 allows, causes left for Part 3, and shifts the user didn't pick, so the loop couldn't end. Its criterion also failed on any new shift whose cause sits outside the code.
  - **Output format:** upstream gave every row a fix's `file:line` and closed with before/after CLS, which Part 3 rows and `audit only`, with no fixes and no after run, can't have.

`agents/openai.yaml`, this record, the retained license, and `scripts/shifts.test.ts`, `scripts/fake-playwright.cjs`, `scripts/package.json`, and `scripts/tsconfig.json` are locally maintained packaging.

## Maintenance

Compare future upstream changes against the reviewed-through revision for the listed directory and license. Record adopted, adapted, and excluded changes before advancing the baseline.

The local `scripts/shifts.cjs` is formatted with oxfmt and upstream's isn't, so a raw upstream diff won't apply to it. Format both upstream revisions the same way first, then apply their diff, from the repository root:

```sh
set -o pipefail
file=skills/fix-layout-shift/scripts/shifts.cjs
old=$(mktemp) new=$(mktemp)
git -C <upstream clone> show <reviewed>:$file | pnpm -s exec oxfmt --stdin-filepath=shifts.cjs >"$old" &&
  git -C <upstream clone> show <candidate>:$file | pnpm -s exec oxfmt --stdin-filepath=shifts.cjs >"$new" &&
  { diff -u "$old" "$new" >"$old.patch"; [ $? -eq 1 ]; } &&
  patch skills/engineering/fix-layout-shift/scripts/shifts.cjs <"$old.patch"
```

It stops before patching when either revision can't be read or the script didn't change. Merge any rejected hunk by hand around the fixes listed above, then run `node --test skills/engineering/fix-layout-shift/scripts/shifts.test.ts`.

## Review history

| Date       | Candidate revision                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| ---------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 2026-12-03 | `f2a50de0df80919bea4a498af1c7d2b38bce5ebf` | Imported `SKILL.md`, `CATALOG.md`, and `scripts/shifts.cjs` as `cbf2854` added them and `f2a50de` revised them, without the fixed greeting. No local skill records layout shifts and fixes them end to end: `break-ui` lists a slow image and digit jitter among its worst cases, and `mobile-native` covers viewport units. Left out `Untitled`, a one-line note that repeats Hard Rule 4 and that nothing links to. Emil's workflow pages, which /next-options' UI chains follow, list the skill only in their navigation, so the chains stay as they are. Review found defects in `shifts.cjs` and contradictions in `SKILL.md`; the owner chose to fix them here, and four review rounds, a /thermos pass, and a review of its fixes fixed the ones listed under local adaptations. Fidelity passes in both directions for the three imported files: apart from formatter output, the differences from upstream are the dropped greeting and those fixes. Repository checks and catalog validation pass. 44 tests pass, and breaking any of 44 checked fixes makes one fail. In Chromium on static test pages: a late banner's 64px shift was recorded, fixed, and shown in H.264 side-by-side videos built with Debian's ffmpeg 7.1.5; a flow that followed a link kept both pages' shifts; a flow that landed on a 404 failed, as did a form post answered with 500, while one answered with 422 was measured; an iframe's shifts and 404s didn't count; `/` and `/home` got separate videos; and `compare` refused a run missing `/` and an after run whose rerun failed, each with how to repair it. Left unfixed: a `run` and a `compare` started at once can race on the same folders, and one agent runs one command at a time. |
