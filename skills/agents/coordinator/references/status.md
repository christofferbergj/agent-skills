# Status

When the user asks where the project stands, show one read-only overview.

1. With `html_preview` and `html_render` available, run `scripts/project.py <folder> status --html` once. It prints a complete page. Read the queue in its hidden `status-data` element for the reply's ending. Pass the page exactly as printed as `html` to both tools, using the preview's `contentHeight` for the render height within its accepted range. Under the page, give only the ending. If either tool is unavailable, the page was truncated, or rendering fails, use the [text overview](#text-overview).
2. End on the queue's top item as step 5 says. With an empty queue, use step 5's one-line status. With the queue missing, as in an older project, or unread, say it is unknown.

**Complete when:** the reply shows this project's page or its text overview, ends on the top item or the empty or unknown queue, and leaves the plan, workers, and project folder untouched.

## Text overview

Plain `scripts/project.py <folder> status` prints the full JSON. When an unsuccessful render's embedded data contains the full overview, reuse it. Otherwise read the JSON. Lay it out by /reply-shape when active. State the project and its goal, show the queue, then a row per unit in the printed group order, each unread row, and folded Decisions and Phases. Link the thread and each resolved PR. Include the unit's State detail, live thread status, PR titles, states and check counts, Issue, and what it waits on. Escape `<` in text from the project or GitHub.

## What the overview reads

The queue follows `queue show`'s order, including the user's priority. A missing Queue is unknown and an unreadable Queue names the reason. Workers appear under stuck, waiting, overdue, unknown, running, queued, done, dropped, replaced/absorbed, then other. Rows that don't fit the Workers header appear under Unread rows.

Status reads each local thread and resolved PR once in parallel. The thread's T3 title labels its link, with the worker's name as fallback. A final row shows its PRs' titles and state. Only unfinished rows show live thread status and PR checks. A thread on another machine or a failed read shows as unread, with a CLI failure's reason on stderr. `--no-live` skips T3 and GitHub and still reads the checkout's origin from git.

A fully qualified PR reference or URL identifies its repository. In a project whose Workers PR cells or linked threads identify multiple repositories, a bare number stays unresolved, except one in a run such as `acme/kit#186 · #189`, which takes the run's repository. A short repository name known only under another owner or under several owners stays unresolved too. PRs linked in T3 to a worker's thread join its card and resolve same-number references whose repository was guessed. An unresolved PR shows “repo unknown” and makes no GitHub request.

## What the page shows

The page marks the top queue item and groups units in folding sections. Active and unrecognized states start open. Decisions and Phases start folded. The page shows the ten latest decisions, counting earlier ones. To fit the inline tool input, it can omit finished units' PRs, finished units, decisions, then other PRs, and shorten long State and Waits on cells. Counts mark omissions and an ellipsis marks shortened cells. Plain `status` retains all details.

`scripts/status.html` draws escaped JSON from the hidden element as text nodes. The overview loads nothing from the network and opens T3 thread links through T3's hosted HTTPS URLs.
