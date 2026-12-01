# Screenshots

Read this when Evidence holds screenshots or video. The [PR skill](../SKILL.md) says when they are due.

## Lay out

Show each view as a bold label, at most one sentence on what changed, and a `Before | After` table whose one row holds the two screenshots. Open the screenshots with one line naming their source, viewport, and baseline, such as "Mocked checkout at 1280px. Before is `main`, after is this branch." Show states the same way, with each state's name as its column heading, as in `Empty | Not looked up`: two screenshots to a row, or three for phone screenshots, with each later row's labels in the cell above it. Give each video reference its own paragraph outside any table, with a blank line on both sides, for example `![Billing switch after](./billing-after.mp4)`. The uploader rewrites that paragraph into a player. For a comparison, use distinct headings such as `### Billing switch before` and `### Billing switch after`. Play each clip through once to check the trigger and result are visible.

## Capture and name

The project's verification skill says how to capture the base branch. Name a pair `<view>-before.png` and `<view>-after.png`, a view that is new `<view>-after.png`, and a state the base branch never reaches `<view>--<state>.png`, such as `contact-step--empty.png`, all in kebab case.

## Publish

1. Keep the body and reviewed captures in one temporary directory outside the repository. List the expected captures before upload. Give each image unique, descriptive alt text, such as `![Checkout before](./checkout-before.png)`. Give each standalone video a unique level-three heading immediately above its reference, such as `### Checkout flow`. Keep these labels for the rendered check.
2. Use the authorized creator. With a text-only creator, open the draft with the proposed body, then use the edit route on its number. Before **every edit**, read the latest PR body edit-history ID, fetch the body with `gh pr view <number> --json body -q .body > "$dir/body.md"`. Then read the latest history ID again. An empty history from a successful read counts as its own starting state. If any read fails, retry before writing. If the IDs differ, discard the copy and repeat all three reads. Save the stable ID and body together, then edit that copy, keeping reviewer edits and hosted references. If older captures lack unique labels, add descriptive alt text or change an existing video caption to a unique level-three heading in this copy. Keep the same hosted URLs and include these labels in the check.
3. From the PR checkout, use `gh pr create` or `gh pr edit <number>` (GitHub CLI 2.99 or newer) with `--body-file "$dir/body.md"` and one `--attach "$dir/<capture>"` per missing upload. Build each path from the same absolute directory. A differently spelled path, including a symlink, can append the upload outside Evidence.
   If creation reports an error, resolve the PR by its head and base first. If it exists, continue on that PR. If creation stopped before opening one, create the draft once from the local body without attachment flags. Continue with the individual uploads below.

4. After each edit, check the PR body’s edit history for revisions between the version fetched and your write. Reapply intervening reviewer changes to the latest body, preserving newly hosted URLs, and repeat the history check after correcting it. After creation or editing, run the checker beside this skill with **all** expected labels, including earlier captures. For example:

   ```sh
   python3 ~/.agents/skills/pr/scripts/check-published.py OWNER/REPO/NUMBER \
     --image 'Checkout before' --image 'Checkout after' --video 'Checkout flow'
   ```

   It reads authenticated rendered Evidence through `gh api`. Inspect the placement of each result under its view and state. If anything is missing, fetch the body again. Move any already-hosted asset into place and try each remaining file separately, even if the previous edit exited successfully. A batch stops on its first upload error, so record a refusal only for a file whose own attempt failed or whose uploader is confirmed unavailable. Recheck the whole set.

5. If an upload is refused or the uploader is unavailable, fetch the body again and keep successful captures in place. Replace each failed reference with a description, preserving its cell or caption. For each missing capture, add a separate line naming the `gh pr create` or `gh pr edit` command with `--attach`, its observed failure or checked capability limit, and the affected capture. Publish the correction and recheck all successful labels against the final body. For example, `**Not attached:** gh pr edit --attach returned HTTP 403 for the empty-cart screenshot.` For an arbitrary diagnostic, use `**Not attached:** gh pr edit --attach. Result: <observed error>. Capture: <label and what it showed>.` Omit credentials and signed URLs. Report partial or unavailable evidence explicitly. When capture itself was impractical, use the skill's `**Not verified on <surface>:**` line instead.
