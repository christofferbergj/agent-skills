# Status

When the user asks where the project stands, show one overview and change nothing else: no plan change, message, retry, or `project.md` write.

1. Run `scripts/project.py <folder> status --html` once. It prints the data below as JSON, plus `html_path`, the absolute path of the page it wrote to the temp folder. It reads `project.md`, the thread of every live worker on this machine, and each open row's PRs and checks. It never writes the project folder, and names any read that fails on standard error with the CLI's reason. Read the data yourself: its `queue` gives the item the reply ends on.
2. Preview the page with `html_preview` at `html_path`, then show it with `html_render`, passing `html_path`, a title, and its `contentHeight` as `height`. A thread that can't pass a path passes the file's contents as `html` to both. The page is the turn's one picture, and the reply under it carries step 3's ending without restating the page. When the page can't be written or rendered, show the [text overview](#fallback-the-text-overview) instead.
3. End on the queue's top item as step 5 says. With an empty queue, end on step 5's one-line status. With the queue missing, as in a project from before the queue, or unread, say the queue is unknown and queue nothing.

**Complete when:** the reply shows the page from this run, or the text overview with every group, unit, PR, and unread row the run printed; it ends on the queue's top item, step 5's empty-queue status, or the unknown-queue line; and the project folder is unchanged.

## Fallback: the text overview

When `status --html` exits 1 because it couldn't write the page, run `status` once without `--html`, which prints the same data with no page. When `html_render` or `html_preview` is missing or fails, use the data step 1 printed.

Lay the overview out as text, by /reply-shape when it is active: the headline says where the project stands against its goal; a table holds one row per unit, grouped by state in the order printed, with its worker linked to its thread, its State when that says more than its group, its thread status, each PR with its title, state, draft, and checks, its Issue, and what it waits on; name each unread row; Decisions and Phases go in the fold. Write PR titles and cells as text, escaping each `<`, so raw HTML from a title can't fold or hide the reply.

## The data

`project`, `goal` (its first line), `queue` (the items in `queue show`'s order, under any priority, or null with no Queue section) and `queue_unread` (why a Queue table didn't read), then `groups` in the order stuck, waiting, overdue, unknown, running, queued, done, dropped, replaced/absorbed, and other (a State outside the list), each `{state, units}`, then `unread_rows` (rows whose cells don't match the Workers header, by their first cell), `decisions`, and `phases`, as `project.md` writes them. `--html` adds `html_path`.

Each unit holds `worker`, `thread` (its link, or null), `state`, `prs`, `issue`, and `waits_on`, null when the cell is empty. `thread_status` is the thread's live status, or `unread` for a thread on another machine or a read that failed; a row in a final state gets no read. Each PR holds `ref` (`owner/repo#N`), `name` (`#N` in the checkout's repository, `owner/repo#N` in another), and `url`, which is null when the checkout's origin can't tell its repository, and such a PR gets no `gh` call. A live read adds `read`, and when it read, `title`, `state`, `draft`, and `checks`, a count per `gh` bucket, `{}` with none, or null when unread. A row in a final state shows its PRs' names and links only, since its State says how it ended. `--no-live` skips `t3` and `gh`.

## The page

The page draws the data: a header with the project and its goal; **Needs you**, the queue in order with its top item marked, or a note that the queue is unknown; a card per unit under its state group, with its thread link, thread status, PRs with their state and check counts, Issue, and what it waits on; the unread rows; and Decisions and Phases folded.

`scripts/status.html` is its one template. `--html` replaces the `null` in the template's `status-data` JSON block with the data's UTF-8 JSON in base64, as a JSON string, so no text from `project.md` or a PR title can end the block, even when the page is passed as `html`. The page's `draw(data)` sets every text through `textContent` and links only `https:`, `http:`, and `t3-thread:` URLs. It loads nothing from the network and styles itself with T3's theme variables, so it follows the thread's theme. The run writes it as `<project>.html` in `coordinator-status-<uid>` under the temp folder, a folder only this user can open, replacing the file whole each run.
