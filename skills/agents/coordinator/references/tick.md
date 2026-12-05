# Tick

Read when SKILL.md step 4 sets Listening's Heartbeat to `tick`, when a `<coordinator-tick>` message arrives, or when installing the timer on a machine.

A timer on each machine runs `scripts/tick.sh` every 10 minutes. For every project folder under `~/.local/state/coordinator/` whose Listening Heartbeat is `tick`, it runs `scripts/project.py <folder> tick --send`. That reads `project.md`, checks each live row's thread with `t3 thread show` and its PRs with `gh pr view`, and sends the coordinator's thread a `<coordinator-tick>` message with `t3 thread send` only when there is news. When nothing changed, nothing is sent and no model runs. T3's scheduler can't run a script without starting a model turn, so the timer belongs to the operating system, not `schedule_task`.

## What counts as news

T3 already wakes the coordinator when a `delegate_task` child completes, when a worker asks a question, and on a watched PR's checks, comments, reviews, and conflicts. The tick covers the rest:

- **Stopped**: a row says `running`, `overdue`, or `unknown`, and its thread stopped and stayed stopped through a whole tick: a failed or interrupted run T3 didn't deliver, or a completion whose row nobody updated.
- **Asked**: the same, for a thread holding a pending question.
- **Stuck**: a thread with no new item for an hour while it runs, or for half an hour while it waits on a background task, which the line names: one that can't end, such as a loop that matches its own shell or a command a restart killed, never wakes it.
- **Elsewhere**: a live row whose link names another machine's environment, which `t3 thread show` can't read: an hourly reminder to read it.
- **PR**: a PR on an open row (`running`, `waiting`, `overdue`, `unknown`, or `stuck`) or under Watches merged, closed, reopened, or turned ready or draft since the tick last saw it. The first look at a PR only records it.
- **Watch left on**: a PR under Watches that's merged or closed, even at the first look, since its watch should go.
- **Unwatched worker PR**: an open PR a worker's thread lists, in a repo `project.md` names, that no row or Watches names, so its reviews wake no one. Add it to its worker's Branch or PR, and watch it once its owner reports it code-ready, as SKILL.md step 4 says. Sent each tick until a row or Watches names it.
- **Idle draft**: an open draft `gh`'s user opened, on an open row, at one head for 30 minutes, that no Waits on entry on any row names as `<PR> ← <blocker>`; the free-text Waits on of a row with one PR names that PR, unless it's empty or `none`. Name what it waits on, or queue the call that moves it. A push, or leaving draft, restarts its clock.
- **Blocker done**: an open PR whose `<PR> ← <blocker PR>` entry names a PR that merged or closed. Clear the entry, then send the PR's owner its next step, such as a rebase.
- **Owner**: a `#N` or `repo#N` the tick can't resolve, because the checkout is gone or has no GitHub origin. With an origin, `#N`, `repo#N`, a range `#20–#22`, and a URL each resolve to `owner/repo#N`, which needs no checkout, and each `#N` in a run written `acme/kit#186 · #189` takes the run's repo. Watches, rows, waits, the unwatched-PR finding, and `worker`'s open-PR refusals all read PRs this way.
- **Unreadable**: a row with a cell that starts with a live state but whose cells don't match the Workers header, or a live row with no thread link.

Each finding except a PR change repeats while it holds, hourly, or each tick for an unwatched worker PR, so fixing the row or Watches stops it. While the coordinator's own turn is under way, the tick still times its workers but sends nothing and leaves PRs for later, so that turn settles first; a finished turn that only waits on its workers gets the news. `tick.json` beside `project.md` holds what the tick last saw; a failed send leaves it unchanged, so the next tick sends again. A thread or PR it can't read is named on stderr, in the timer's log, with the time and the CLI's reason. A copy of a project whose coordinator thread is on another machine's environment is skipped: T3 here can't read that thread, and that machine's timer ticks it.

## Main

After the projects, `tick.sh` runs `scripts/inbox.py <coordinator folder> tick --send`, which wakes this machine's ◉ Main, the pinned thread /main-session runs, with a `<needs-you>` message. It does nothing until Main runs `inbox.py <coordinator folder> register <thread id>`, which writes `main.json` there. An **ask** is a Queue item of any project whose coordinator thread is on this machine; it stays open until Main sends its answer, or the user puts it off, at the item's current [fingerprint](project.md), so a revised card opens it again. A `merge:` stack's layers open together, so one revised after its answer went out brings the whole stack back. The message lists every open ask and goes out when one of them is an ask Main wasn't woken for, or once when Main's latest run failed, was interrupted, or was cancelled while asks stayed open, though not for the run that wake starts, so a Main whose every run fails, as on a usage limit, isn't woken each tick. Closing an ask wakes nothing, and with no ask open the tick doesn't read Main's thread. Nothing goes out while Main's turn is under way or holds a question, since Main reads the inbox again when the user answers. An ask the user put off wakes nothing until its card changes: Main records each with `inbox.py defer`, and each answer it sent with `inbox.py sent`. Only those two append to `main-picks.jsonl`, and the latest line for an ask's version wins. `main-wake.json` holds the asks Main was woken for, keeps an unreadable project's asks as they were, and changes only when a send succeeds or nothing was due, so a failed send is retried next tick. A project whose Coordinator line holds no thread link is unread, since no answer could reach it. `inbox.py <coordinator folder> tick` prints the message without sending it, with the same warning `project.py <folder> tick` gives while the timer hasn't run in 20 minutes, and `show` prints the inbox.

## Install

Once per machine, pointing the timer at the installed skill's `scripts/tick.sh`, so a skill refresh updates what it runs. Where the machine's services come from a config tool, such as mise's bootstrap, declare the timer there instead of writing the files by hand. Check that it runs with `scripts/project.py <folder> tick`, which warns while the timer hasn't run in 20 minutes. `tick.sh` exits quietly on a machine with no coordinator folder yet.

macOS, from the skill's folder:

```sh
python3 -c 'import plistlib, sys
sys.stdout.buffer.write(plistlib.dumps({"Label": "coordinator-tick",
  "ProgramArguments": ["/bin/sh", sys.argv[1] + "/scripts/tick.sh"], "StartInterval": 600,
  "RunAtLoad": True, "StandardErrorPath": sys.argv[2] + "/Library/Logs/coordinator-tick.log"}))' \
  "$(pwd -P)" "$HOME" > ~/Library/LaunchAgents/coordinator-tick.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/coordinator-tick.plist
```

Linux, with lingering on (`loginctl enable-linger`) so it runs without a login:

```sh
mkdir -p ~/.config/systemd/user
printf '[Service]\nType=oneshot\nExecStart=/bin/sh %s/scripts/tick.sh\n' "$(pwd -P)" \
  > ~/.config/systemd/user/coordinator-tick.service
printf '[Timer]\nOnBootSec=2min\nOnUnitActiveSec=10min\n\n[Install]\nWantedBy=timers.target\n' \
  > ~/.config/systemd/user/coordinator-tick.timer
systemctl --user daemon-reload && systemctl --user enable --now coordinator-tick.timer
```

Errors go to `~/Library/Logs/coordinator-tick.log` on macOS and to `journalctl --user -u coordinator-tick` on Linux.
