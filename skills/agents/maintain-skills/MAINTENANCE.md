# Maintenance guide

Reference for the commands, runtime state, catalog, checks, and branches that /maintain-skills uses in this repository. `$STATE` is `~/.local/state/agent-skills/maintenance`, `$REPO` is the main checkout of this repository, `$RUN` is the run folder `begin` opens, and `$HELPER` is `skills/agents/maintain-skills/scripts/catalog.py`.

## Runtime state

Keep run evidence in `$STATE`, outside installed skills:

- `lock/` marks the run that owns the state. `begin` takes it, `release` frees it, and `begin` takes over a lock older than three hours.
- `sources/` holds one blobless clone per upstream repository, reused across runs.
- `worktrees/library/` and `worktrees/process/` hold the two maintenance worktrees, reused across runs.
- `runs/<UTC timestamp>-<mode>/`, such as `runs/2026-10-21T080000Z-upstream/`, holds the run's `begin.json`, `inventory.json`, `fetch.json`, compare reports, worker assignments and evidence, and `checkpoint.json`.
- `questions.json` lists questions waiting on the owner, each with its item, question, recommendation, date asked, and PR link.
- `next-actions.json` lists carried items, each with its `item`, `reason`, and `firstCarried` date.

A missing `questions.json` or `next-actions.json` means the list is empty.

## Scheduled runs

The T3 Code scheduled task "Maintain agent skills (daily, weekly audit)" lives in the `agent-skills` project on the Linux server `bergs-rise`. It fetches origin and follows [the scheduled prompt](references/scheduled-prompt.md) as it is on `origin/main`, so a merged change to that file reaches the next run without editing the task. It names no mode, so `begin` picks one, as its bullet below describes.

## Helper commands

### Begin and release

Run `begin` first, from the default branch's copy of the helper, since the worktrees are unsynced until it holds the lock:

```bash
git -C "$REPO" fetch --quiet origin
git -C "$REPO" show "origin/main:$HELPER" | python3 - begin --state "$STATE"
```

It exits 3 when another run holds the lock. Otherwise it prints, and saves as `$RUN/begin.json`:

- `run` and `mode`, with `modeReason`. Without `--mode`, it picks audit unless an audit's checkpoint finished with `coverageComplete` fewer than seven calendar days ago.
- `resume`: the newest valid checkpoint, skipping unreadable ones, which it lists in `skippedCheckpoints`.
- `commentsSince`: when that checkpoint's run started. Owner comments posted since then are new.
- `questions` and `nextActions` from runtime state. A carried item is `overdue` once an audit has finished since it was first carried. `legacyNextActions` names an older run's `next-actions.md` to convert when `next-actions.json` is missing.
- `leftovers`: uncommitted changes and unpushed commits an interrupted run left in each worktree. After a squash merge, the previous run's own commits also show here; they are already on the default branch. Syncing discards them; the checkpoint and `next-actions.json`, both settled only after delivery, still hold their work.

Free the lock after the last write to `$STATE`, the same way:

```bash
git -C "$REPO" show "origin/main:$HELPER" | python3 - release --state "$STATE" --run "$RUN"
```

### Inventory, fetch, and compare

Run the other commands from the root of the synced library worktree, so its fingerprints include the open library PR's edits. Changes on the process branch take effect after they merge.

`inventory` lists every local skill, its provenance records, and source groups. Each group key combines a repository and its tracking choice, such as `github.com/cursor/plugins@branch:main`. `fidelityBacklog` lists sourced skills whose record has no `Fidelity checked through` line. With `--resume`, `changedSince` lists the skills whose files changed since that checkpoint, `contextChanged` the governing inputs that changed, and `staleReviews` the skills whose last local review is more than four weeks old, oldest first.

```bash
python3 "$HELPER" --root . inventory --resume <checkpoint> --output "$RUN/inventory.json"
```

`fetch` clones or updates every source in `$STATE/sources/` and writes `candidates`, `checkouts`, and `errors`, each keyed by group. It exits non-zero when any source fails; compare a failed source with `--source` from its clone at the checkpoint's candidate, and report the failure.

```bash
python3 "$HELPER" --root . fetch --state "$STATE" --output "$RUN/fetch.json"
```

`compare` reports each group's changes since each skill's reviewed position. With `--fetch`, it compares every fetched group and writes one report per group, named from its key, such as `github.com-cursor-plugins-branch-main-compare.json`, plus a summary to stdout:

```bash
python3 "$HELPER" --root . compare --fetch "$RUN/fetch.json" --resume <checkpoint> --output-dir "$RUN"
```

The summary gives each group its `checkout`, `candidate`, per-status counts in `skills`, and `toReview`, which lists each skill whose status isn't `unchanged` with its `local` name, its `directory` in this repository, `status`, `since`, `upstream` paths, and `files` or a blocked `reason`. Read a skill's upstream change with `git -C <checkout> diff <since> <candidate> -- <upstream paths>`. The report file holds every skill, as a `skills` list.

To compare one group again, pass `--source <group-key> --upstream <checkout> --candidate <sha> --output <file>`, taking the checkout and candidate from `fetch.json`.

Each skill gets `unchanged`, `changed`, `removed`, or `blocked`, with the changed files and `since`, the revision it was compared from. With `--resume`, a skill whose files are unchanged since a checkpoint that reviewed it is compared from that checkpoint's candidate and marked `carriedForward`, so decided and held changes do not return. For each catalog source, `suites` lists added, removed, possibly moved, and excluded upstream skills, and `sharedInputs` lists changed shared files since `sharedReviewedThrough` or the resumed checkpoint. A source without a catalog entry, such as OpenClaw, compares only the paths its record lists; it has no added-skill detection, because its record tracks those files alone. A `blocked` skill keeps its position; missing history never resets one.

### Fidelity diff

For [the fidelity check](references/ADAPTATION.md#fidelity-check), format upstream's copy before comparing, because a plain diff buries the divergences in table padding and emphasis markers. Extract it at the local path beside a copy of `.prettierignore`, so files this repository leaves unformatted stay as upstream wrote them. From the library worktree, with the group's `checkout` and `candidate`, the skill's upstream directory as `UP`, and its local one as `LOCAL`, relative to the worktree because the formatter would rewrite the skill itself at an absolute path:

```bash
mkdir -p "$RUN/upstream/$LOCAL"
cp .prettierignore "$RUN/upstream/"
git -C "$CHECKOUT" archive "${CANDIDATE}:$UP" | tar -x -C "$RUN/upstream/$LOCAL"
(cd "$RUN/upstream" && "$OLDPWD/node_modules/.bin/oxfmt" "$LOCAL")
diff -rU0 -x UPSTREAM.md -x agents -x LICENSE "$RUN/upstream/$LOCAL" "$LOCAL"
```

Every hunk and `Only in` line left is a divergence that a library-wide adaptation or the skill's record must explain. Then, for each non-license upstream file that the record maps to a local file, and that is outside `UP` or has another name here, compare the two separately. Pass a file, never a directory: `git show` on a directory prints only its file names. Leave out the `oxfmt` step for a file type it doesn't support:

```bash
git -C "$CHECKOUT" show "${CANDIDATE}:<file>" | node_modules/.bin/oxfmt --stdin-filepath <local file> | diff -U0 - <local file>
```

### Checkpoint and prune

`checkpoint` records coverage without touching source records. Save it only after delivery is verified, or at the end of a quiet run, so an interrupted run's work stays open:

```bash
python3 "$HELPER" --root . checkpoint \
  --candidates "$RUN/fetch.json" --compare "$RUN"/*-compare.json \
  --source-reviews "$RUN/source-reviews.json" --completed <names> \
  --elapsed-minutes <minutes> --resume <checkpoint> --output "$RUN/checkpoint.json"
```

- `--candidates` takes `fetch.json` as written. A failed group keeps the checkpoint's candidate and stays pending, whatever the compare reports say.
- `--compare` counts every unchanged skill, and every empty inventory and shared-input report, as reviewed. A quiet run needs only `--candidates`, `--compare`, `--resume`, `--elapsed-minutes`, and `--output`.
- `--source-reviews` adds the groups' decided changes, including held ones:

  ```json
  {
    "github.com/cursor/plugins@branch:main": {
      "candidate": "<40-character-sha>",
      "inventoryReviewed": true,
      "sharedInputsReviewed": true,
      "skills": ["pstack-help"]
    }
  }
  ```

- `--completed` names the skills whose local review finished this run, each as its own argument (in zsh, expand a list with `${=names}`); `--resume` carries earlier reviews of unchanged skills forward.
- A change to a governing input lapses every earlier local review. After reviewing that change, add `--context-reviewed`, with `--context-affected <names>` for the skills it affects; every other review stands.
- `--elapsed-minutes` is the decimal minutes since `begin`.
- Add `--integration-validated` only after the affected checks pass. When no skill or governing input changed since a validated checkpoint, the resumed validation carries over on its own.

Set every acknowledgement from collected evidence; the helper checks coverage and fingerprints but cannot confirm that a review happened. `validate` checks names, metadata, links, listings, and provenance across the library, and `pnpm check` runs it:

```bash
python3 "$HELPER" --root . validate
```

After saving the checkpoint, keep the 14 newest runs:

```bash
python3 "$HELPER" prune --state "$STATE" --keep 14
```

## Catalog

`catalog.json` holds a policy for each tracked suite: Matt Pocock, Pstack (its mapping is in `skills/agents/pstack-mode/suite.json`), Thermos, and Emil Kowalski. Each policy maps upstream skills to local ones. A mapping whose local name differs from upstream's gives the reason in `renamed`, by [the adaptation contract's names rule](references/ADAPTATION.md#library-wide-adaptations). Each policy also sets:

- `excludedNames` and `excludedPaths`: upstream skills and paths left out, each with a reason; `excludedPathComponents`: directory names, such as personal folders, left out wherever they appear. Exclusions apply to new imports and shared inputs, never to an existing local skill.
- `sharedRoot`, or else `sharedPaths`: suite-wide inputs such as READMEs, guides, and agent wrappers. When both are set, only `sharedRoot` is compared.
- `sharedReviewedThrough`: the revision through which those shared inputs are decided. Advance it with the same rule as a skill's reviewed-through position.
- `renamedTo`: the name the host now serves a moved repository under, as `owner/name`. `repository` and the skills' records keep the name the source was imported under while the host redirects it; when a fetch of that name fails, change `repository` and every record's source links to the new name in one change.

`owners` names the shared-owner roles. `contextPaths` and `contextOwners` name the governing inputs whose change lapses earlier local reviews.

## Checks

Run `pnpm check` from the worktree root; `scripts/check.sh` lists the gates and suites it runs. On a busy machine it outlasts a foreground command's time limit, so run it in the background. It skips Statechart's upstream suite, so when a change touches Statechart's scripts, run that suite as its `UPSTREAM.md` says. Use [Thermos's guide](../../reviews/thermos/MAINTENANCE.md) for Thermos behavior changes.

## Branches and pull requests

Library changes go on the `skill-maintenance` branch. Changes to this skill's own process files, everything in `skills/agents/maintain-skills/` except `catalog.json`, go on `skill-maintenance-process`. A shared-owner change edits `catalog.json`'s `owners`, `docs/architecture.md`, and the adaptation contract's shared owners together on `skill-maintenance`, because a test keeps them equal. Each branch has at most one open draft PR.

Sync each worktree after `begin`, creating it with `git worktree add` when missing; create the process worktree at the first process edit. After fetching, record `git -C "$WORKTREE" rev-parse --verify --quiet "origin/$BRANCH"` as the branch's lease, empty when it has no remote branch:

- **Open PR, or pushed without one:** start from the branch's pushed head, which includes any owner commits, rebased onto the default branch. A branch is pushed without a PR when its remote head is the head of no PR (`gh pr list --head "$BRANCH" --state all --json headRefOid`), as an interrupted delivery leaves it. When the rebase stops on a conflict, abort it and ask the owner; that branch's work waits.

  ```bash
  git -C "$WORKTREE" fetch --quiet origin
  git -C "$WORKTREE" checkout --quiet --force -B "$BRANCH" "origin/$BRANCH"
  git -C "$WORKTREE" clean -fdq
  git -C "$WORKTREE" rebase --quiet origin/main
  ```

- **Merged, or no remote branch:** detach at the default branch, and create the branch from it at the first edit with `git -C "$WORKTREE" checkout --quiet -B "$BRANCH"`, since the last run's local branch may still exist.

  ```bash
  git -C "$WORKTREE" fetch --quiet origin
  git -C "$WORKTREE" checkout --quiet --force --detach origin/main
  git -C "$WORKTREE" clean -fdq
  ```

- **Closed without merging:** read its comments and record each stated decision. Add its other proposals to `questions.json`.

Push only against the recorded lease, so an owner commit pushed during the run stops the push instead of being overwritten: `git -C "$WORKTREE" push --force-with-lease="$BRANCH:$LEASE" origin "HEAD:$BRANCH"`. When the push is refused, sync again and redo the delivery.

Follow /pr for descriptions, list the open questions in each PR description, and link each PR to the run's thread when the host supports it. PR descriptions carry a run's evidence; add a dated `docs/reviews/` record only for an audit run or a change to how the library is maintained.

When a PR edits a skill that a /usage-review change touched while /usage-review still leaves that change alone, name the change's contract in the description, so the owner can time the merge, since an edit in that window mixes into the change's follow-up. /usage-review's `SKILL.md` says how long it waits. Its `shipped.json` exists only on the machine that runs it, so find its changes on GitHub instead: they ship as PRs from `usage-review/<date>` branches, and `gh pr list --state merged --search 'head:usage-review/' --json number,mergedAt,files,body` gives each one's merge time, the skills it changed, and its body. Name the contract by the `rule` id the body gives, or by the PR when it gives none.
