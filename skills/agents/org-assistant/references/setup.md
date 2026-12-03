# Set up an organisation

Read when the user asks for an assistant for an organisation that has no profile yet. Every step after the dry run changes something the user sees, so each waits for their go.

1. **Check the sources' writers.** Use the ID-only Azure Boards adapter for a client-written board. For sources that expose message or ticket text, allow only sources the organisation's own people can write until a tool-call hook enforces "a run the scan opened only reads". Check Gmail, Slack Connect channels (`slack_list_user_channels` with `shared: "slack_connect"`), and client-written trackers for that exposure. When one would expose external text, stop and tell the user the hook comes first.
2. **Write the profile** at `~/.config/org-assistant/<org>/profile.json`, as [state](state.md#profile) shows, with `"thread": ""`. Take the repositories, Linear teams, and people file from the organisation's repository `AGENTS.md` and docs, and the Executor account ids from `probe.ts client search` run in that repository. Take both workspace slugs for the links: Linear's from any issue URL, `https://linear.app/<slug>/issue/…`, and Slack's from the workspace's domain, `https://<slug>.slack.com`. List the user's Slack channels with `slack_list_user_channels` (`shared: "internal"`, `exclude_archived: true`) and propose the ones where their work is discussed; the user confirms the list.
   For a project-only profile, configure [scoped sources](state.md#scoped-linear-and-slack-sources) with confirmed team keys, project IDs and channel IDs. Use those boundaries during discovery and dry runs. Choose the profile layout as [the section below](#choose-which-thread-receives-a-projects-requests) says.
   For Andel Boards, run `probe.ts project search` from the Andel repository and configure the source-local command, account, project and active states as shown in [state](state.md#profile).
3. **Dry-run the scan**: `node scripts/assistant.ts scan <org> --dry-run --since 24h`. Read its batch: each source should report ok, and the changes should match what the user would expect from the last day. Show the batch as ids, kinds, and counts.
4. **Simulate the failures** the scan's tests cover, against a copy of the state folder (`ORG_ASSISTANT_STATE` set to a scratch folder): a missed scan, an expired sign-in, a failed wake, and a busy thread, and check that nothing is lost or sent twice.
5. **With the user's go**, start the thread in the organisation's T3 project with the title `✦ <name> assistant`, on the organisation's own seat with Sonnet 5.5 at medium effort, and pin it. Put its id in the profile's `thread`, and write `rules.md` from the user's rules.
6. **With the user's go**, run one real scan (`node scripts/assistant.ts scan <org>`), which records the baseline, then enable the timer as [scan](scan.md#timer) shows if it isn't running yet. Check the next weekday overview. With ordinary delivery it posts to the thread. With private delivery it posts qualifying requests or important updates and records a quiet check privately.
7. **Week one**: count the thread's runs each day (`runCount` from `t3 thread show <id> --json`) and set them beside T3's Limits for the seat, so the user can settle Sonnet or Opus.

**Complete when** the thread is pinned, the profile names it, the timer runs, and `pending.json` records the first weekday overview’s local date in `meta.overview_on`. For that overview, verify delivery or private completion:

- The scan dispatched a wake. After the scan settles the batch, its non-null `meta.overview_id` equals `meta.overview_delivered`. This includes a request the assistant closed without posting because the user had already acted.
- Private delivery found nothing to send. The first check can finish privately, or a later check can clear a dispatched overview after every request or update stops qualifying. Verify that the scan which checked that overview succeeded, reported `wake: null`, and left its non-null `meta.overview_id` outside the `sent` slot. A failed check or an overview still in `sent` remains pending.

## Choose which thread receives a project's requests

A profile owns its thread, pending deliveries, open calls and radar. For one agency-wide assistant, put the selected project sources in one profile, giving each source a unique name. For separate project assistants, put each project's sources in its own profile folder and bind each profile to its own thread; a separate audience always gets its own profile and thread, since a thread's earlier posts, radar, and other notes you maintain belong to the audience they were written for. The same project source uses the same repository, account and filters in either layout.

When moving a project between profiles, retire its old notification route before enabling the new one. Check the old profile for open calls and in-flight deliveries first. Keep its ledger with the thread that made those calls. Dry-run the destination profile and establish its baseline so current assignments do not all become new requests. Two active profiles covering the same work have independent delivery histories and can notify twice.

## Activate private notifications for FysioScout

After installing the updated skill, edit the existing `~/.config/org-assistant/fysioscout/profile.json`. Set this top-level field alongside `schedule` or `sources`. If the profile already has `action_only`, replace that field and keep its executable and model:

```json
"notifications": {
  "mode": "actions_and_important",
  "codex": "~/.local/share/mise/installs/npm-openai-codex/latest/node_modules/.bin/codex",
  "model": "gpt-6.2-sol"
}
```

Add only missing tools: `tools.slack.mcp.slack_read_thread` and `tools.slack.mcp.slack_read_channel` to the unscoped Slack source’s `tools`, and `tools.linear.list_comments` to the unscoped Linear source’s `tools`. A channel-scoped Slack source needs only the thread read for triage. A scoped Linear source needs no additional read. On a scoped profile a source-list edit starts a new baseline, so check its open calls and pending batches first. Keep both on their existing Executor accounts. Use an authenticated Codex CLI supporting `exec --ephemeral --ignore-user-config`. The classifier launcher inherits the scan’s Node executable directory on its PATH. Set `codex` to the absolute executable path reported by `mise which codex` if installed elsewhere.

Run `node scripts/assistant.ts scan fysioscout --dry-run` from the installed skill using the timer’s environment. It reads sources and can run private triage when delivery is due. Inspect `would_send`, `health` and `failed`. The timer reads the profile on its next scan. Keep the existing rules, cursors, and pending batches. Choose `actions` for personal requests alone. Existing `action_only` profiles select that mode. Removing the private notification configuration restores ordinary delivery.
