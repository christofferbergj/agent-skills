# State

Read when a file's contents surprise you, when writing a profile, or when changing what the scan keeps.

## Profile

`~/.config/org-assistant/<org>/profile.json`, written at setup and kept off any synced history.

```json
{
  "org": "acme",
  "name": "Acme",
  "timezone": "Europe/Copenhagen",
  "thread": "<assistant thread id>",
  "executor": {
    "command": [
      "~/.local/share/mise/installs/node/lts/bin/node",
      "~/.config/executor/probe.ts",
      "client"
    ]
  },
  "schedule": {
    "window": ["09:00", "23:59"],
    "overview": "09:00",
    "batch_slots": ["13:00", "17:00"],
    "daily_deltas": 6,
    "slack_wait_minutes": 30,
    "slack_engaged_wait_minutes": 120,
    "retries": 1,
    "source_failures": 3
  },
  "sources": [
    {
      "name": "linear",
      "kind": "linear",
      "repo": "~/code/acme-web",
      "account": "<Executor account id>",
      "workspace": "acme",
      "teams": ["DEV"],
      "tools": [
        "tools.linear.ListInboxNotifications",
        "tools.linear.ListIssues",
        "tools.linear.RetrieveEntities"
      ]
    },
    {
      "name": "slack",
      "kind": "slack",
      "repo": "~/code/acme-web",
      "account": "<Executor account id>",
      "me": "<the user's Slack id>",
      "workspace": "acme",
      "tools": ["tools.slack.mcp.slack_search_public_and_private"],
      "channels": [{ "id": "C0123", "name": "dev" }]
    },
    {
      "name": "github",
      "kind": "github",
      "me": "<the user's GitHub login>",
      "repos": [
        { "repo": "acme/web", "mine": true, "review_requests": true, "issues": true },
        { "repo": "acme/api", "open_prs": true, "releases": true }
      ]
    },
    {
      "name": "t3",
      "kind": "t3",
      "projects": [
        {
          "path": "~/code/acme-web",
          "provider": "<seat id>",
          "model": "<coding model>",
          "options": ["effort=high"]
        }
      ]
    }
  ],
  "people": { "file": "~/code/acme-web/docs/agents/people.md" },
  "privacy": { "rules": ["Never name or quote a practitioner, their email, or their user id."] }
}
```

- `org` is the folder's name, and `name` gives the thread's title, `✦ Acme assistant`.
- `thread` stays `""` until go-live, and the scan then sends nothing.
- `schedule` may be left out; the values above are its defaults. `retries` counts the resends of an undelivered batch before the unit fails, and `source_failures` the failed scans in a row before it does.
- A Linear or Slack source calls Executor through `executor.command`, from its `repo`, with its `account`, and only through the `tools` it lists. `channels` are the Slack channels the user confirmed.
- A Linear or Slack source's `workspace` is the slug in its URLs, `acme` in `https://linear.app/acme/issue/ENG-1` or `https://acme.slack.com`. `assistant.ts batch` builds ticket and message links from it, and shows the bare ref when it is left out.
- A thread launched in a T3 project runs on that project's `provider`, `model`, and `options`.
- Optional `notifications` selects `actions` or `actions_and_important` and gives the private classifier’s Codex executable and model, as in `"notifications": {"mode": "actions", "codex": "<absolute path from mise which codex>", "model": "<model>"}`. The older `action_only` field selects `actions`; to change it, set `notifications` in its place, keeping its `codex` and `model`, since a profile with both fails to load. The classifier needs an authenticated Codex CLI that supports `exec --ephemeral --ignore-user-config`, and finds Node through the scan's PATH. Private triage also reads more: add `tools.slack.mcp.slack_read_thread` and `tools.slack.mcp.slack_read_channel` to an unscoped Slack source's `tools`, and only the thread read to a channel-scoped one. A Linear source needs no more. Removing `notifications` restores ordinary delivery. [Change a live profile](#change-a-live-profile) says how to make the edit.
- `privacy.rules` holds the organisation's own privacy rules, one line each, such as who a post never names; the rules apply them everywhere.
- A path may start with `~`.

The scan checks the profile when it loads it. A field it doesn't know, an unknown timezone, a time that isn't `HH:MM`, or a source that lacks what its kind needs fails that organisation alone, and the error names the field, such as `schedule.daily_delta: is not a field it knows`. Find the Linear and Slack tools and account ids with `probe.ts client search '{"query":"…"}'` run in the source's repository.

### Change a live profile

Before you edit a live profile's sources or `notifications`, check its open calls and pending batches, since on a scoped profile a source edit starts a new baseline and drops them, as [scoped sources](#scoped-linear-and-slack-sources) describes. Keep each source on its existing Executor account, and leave the rules, cursors, and pending batches in place. After the edit, dry-run the scan in the timer's environment, `node scripts/assistant.ts scan <org> --dry-run`, which reads the sources and can run private triage when delivery is due, and read `would_send`, `health` and `failed`. The timer reads the profile at its next scan.

### Azure Boards

An Azure Boards source can stand alone or sit beside an organisation's other sources. Use the mapped repository's project-layer account and the project's active workflow states. For example:

```json
{
  "name": "client-boards",
  "kind": "azure-boards",
  "repo": "~/code/<client-repo>",
  "command": [
    "~/.local/share/mise/installs/node/lts/bin/node",
    "~/.config/executor/probe.ts",
    "project"
  ],
  "account": "<project-layer account id>",
  "organization": "<Azure DevOps organization>",
  "project": "<Azure DevOps project>",
  "active_states": ["New", "Active"],
  "tools": ["tools[\"azure-devops\"].workItems.queryByWiql"]
}
```

## State folder

`~/.local/state/org-assistant/<org>/`. Each file below has one writer; the empty lock files the paragraph after it describes are only taken and let go.

| File            | Writer                                                                | Holds                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| --------------- | --------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `snapshot.json` | the scan                                                              | Each source's cursors and fingerprints, the Slack search watermarks (the user's replies among them), each a whole second and the messages from it on already read, the waiting list, and the user's own Slack messages of the last few hours by channel, thread, and timestamp, each T3 thread's status, run, and item count and the turn it reported, source health, where a source that hasn't succeeded yet starts counting, and the last scan time. |
| `pending.json`  | the scan                                                              | The frozen `sent` batch with its tries, the `inline` batch, the `gathered` changes, the ids delivered in the last 7 days, and `meta`: today's overview, delta count, and batch slots.                                                                                                                                                                                                                                                                   |
| `scan.stamp`    | the scan                                                              | The time of the last scan.                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `.lock-backend` | the first run that locks the folder, a scan or a ledger command, once | Whether the folder's locks use flock(1) or plain files.                                                                                                                                                                                                                                                                                                                                                                                                 |
| `ledger.json`   | you, through `assistant.ts ledger`                                    | The delivered batches, quiet and pause, mutes, the open call with its id and its queue, started threads, release waits, confirmed dependencies, leads, and a log of what the user was told, asked, and answered. A command run again, at any later time, leaves it as its first run did.                                                                                                                                                                |
| `rules.md`      | you                                                                   | The user's rules for you, one numbered line each, in their words.                                                                                                                                                                                                                                                                                                                                                                                       |
| `radar.md`      | you                                                                   | The current picture in under 150 lines: open loops, live dependencies, pending offers, started threads. A scoped profile's radar opens on the `scope:` line `status` prints.                                                                                                                                                                                                                                                                            |

None of them holds a message body, a ticket title or description, or anything the profile's `privacy.rules` keep out. Times are UTC in the files and in the profile's timezone on screen. A scan holds `.lock`, and a ledger command that writes `.ledger.lock`, with flock(1) while it runs, so two scans, or two ledger edits, never write at once, and a scan never writes the ledger, so neither waits for the other. `show` and `call show` only read, and take no lock, since every write replaces its file whole. The kernel lets go of a lock when its process ends, however it ends. When it chooses a folder's backend, or the folder records flock, the run finds flock on its `PATH`, at `/usr/bin/flock` or `/bin/flock`, or where `ORG_ASSISTANT_FLOCK` names it. The first run to lock a state folder records in `.lock-backend` whether its locks use flock or plain files, so every caller on the machine takes the same lock; a run that can't use the recorded one fails its organisation, naming the file, and removing the file while nothing runs lets the next run choose again. Where flock isn't installed, as on a Mac, each lock is a file of its own, such as `.lock.held`, that the run creates and removes; one a crash leaves behind keeps later runs out until it is removed, and stderr says so.

## Scoped Linear and Slack sources

Omitting `scope` keeps the workspace-wide behavior. To monitor a project, add named entries like these to `sources`, using the actual account IDs and repository mapping from setup:

```json
[
  {
    "name": "delivery-issues",
    "kind": "linear",
    "account": "linear-account",
    "repo": "~/code/project",
    "workspace": "example",
    "scope": {
      "team": "ENG",
      "project": "00000000-0000-4000-8000-000000000002"
    },
    "tools": ["tools.linear.ListIssues", "tools.linear.RetrieveEntities"]
  },
  {
    "name": "delivery-channel",
    "kind": "slack",
    "account": "slack-account",
    "repo": "~/code/project",
    "workspace": "example",
    "me": "U0EXAMPLE",
    "scope": { "channel": "C0EXAMPLE" },
    "tools": [
      "tools.slack.mcp.slack_search_public_and_private",
      "tools.slack.mcp.slack_read_thread"
    ]
  }
]
```

Linear accepts an uppercase team key, a lowercase project UUID, or both together (intersection). The scan checks each ticket it reads against the team's key and leaves subteams out, so a scoped source takes the key, not the team's UUID. Leave `teams` empty. The scan lists open assignments in that scope and compares membership, priority, and due dates. A newly observed assignment can mean an issue moved into the project. Private timer delivery checks current membership for assignments, deadlines and due-date changes. Inbox mentions, comments, status history, dependencies and other people's activity are unavailable in this mode. The loader rejects a scoped Slack source unless `me` is a `U…` or `W…` user ID and `channels` lists no channel but the scoped one. Slack searches mentions, replies by the user and channel activity within one channel. It omits DMs. The private action check reads only the waiting message's thread within that channel.

Give each additional team/project or channel its own unique source name. Whether projects share a profile and thread or each get their own is [a setup choice](setup.md#choose-which-thread-receives-a-projects-requests). Choose the notification mode on each profile independently. Removing `scope` restores ordinary workspace-wide reads and requires restoring their allowlisted tools.

A configured Azure Boards source always counts as project-scoped. When a profile enters or leaves scoped operation, or its source configuration changes while scoped, the next scan baselines all sources and discards earlier gathered changes, delivery retries and inline batches. This also applies during a hold. Existing batch IDs stay retired. The open offer and its queue belong to the scope in which they were recorded. A new scope starts with no open offer and keeps the call numbering. If an issue leaves the configured Linear scope, any outstanding batch containing it is retired and its remaining items are reconsidered. A failed membership read holds those items for a later successful scan.
