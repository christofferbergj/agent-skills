# Status

When the user asks where the project stands, answer with one overview and change nothing else: no plan change, message, retry, or `project.md` write.

1. Run `scripts/project.py <folder> status` once. It prints the data below as JSON. It reads `project.md`, the thread of every live worker on this machine, and each open row's PRs and checks. It writes nothing, and names any read that fails on standard error with the CLI's reason.
2. Lay the overview out as text, by /reply-shape when it is active: the headline says where the project stands against its goal; a table holds one row per unit, grouped by state in the order printed, with its worker linked to its thread, its State when that says more than its group, its thread status, each PR with its title, state, draft, and checks, its Issue, and what it waits on; name each unread row; Decisions and Phases go in the fold. Write PR titles and cells as text, escaping each `<`, so raw HTML from a title can't fold or hide the reply.
3. End on the queue's top item as step 5 says. With an empty queue, end on step 5's one-line status. With the queue missing, as in a project from before the queue, or unread, say the queue is unknown and queue nothing.

**Complete when:** the reply shows every group, unit, PR, and unread row the run printed, ends on the queue's top item, step 5's empty-queue status, or the unknown-queue line, and the project folder is unchanged.

## The data

`project`, `goal` (its first line), `queue` (the items in `queue show`'s order, under any priority, or null with no Queue section) and `queue_unread` (why a Queue table didn't read), then `groups` in the order stuck, waiting, overdue, unknown, running, queued, done, dropped, replaced/absorbed, and other (a State outside the list), each `{state, units}`, then `unread_rows` (rows whose cells don't match the Workers header, by their first cell), `decisions`, and `phases`, as `project.md` writes them.

Each unit holds `worker`, `thread` (its link, or null), `state`, `prs`, `issue`, and `waits_on`, null when the cell is empty. `thread_status` is the thread's live status, or `unread` for a thread on another machine or a read that failed; a row in a final state gets no read. Each PR holds `ref` (`owner/repo#N`), `name` (`#N` in the checkout's repository, `owner/repo#N` in another), and `url`, which is null when the checkout's origin can't tell its repository, and such a PR gets no `gh` call. A live read adds `read`, and when it read, `title`, `state`, `draft`, and `checks`, a count per `gh` bucket, `{}` with none, or null when unread. A row in a final state shows its PRs' names and links only, since its State says how it ended. `--no-live` skips `t3` and `gh`.
