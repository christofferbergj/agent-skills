#!/usr/bin/env python3
"""Edits a coordinator project's project.md (references/project.md says what each
section holds), so the coordinator writes by hand only the Goal section and the close's
Result. Every edit leaves the rest of the file byte for byte and replaces the file atomically.

  project.py DIR init --project P --coordinator LINK --checkout PATH --goal G --proof P
  project.py DIR decide TEXT        add `- <date> · TEXT` under Decisions
  project.py DIR learn TEXT         add `- <date> · TEXT` under Learnings
  project.py DIR worker SLUG [--proof P] [--thread T] [--pr B] [--state S] [--waits W] [--last L] [--issue I]
                                    set a Workers row's columns, adding the row if it's new;
                                    --issue adds the Issue column to a table without it
  project.py DIR listen KEY VALUE   set `- KEY: VALUE` under Listening
  project.py DIR queue add KIND NAME --card C [--from F] [--batch B]
                                    queue an item that waits on the user (KIND: stuck,
                                    call, or do), asked by F, with C, its full card, in
                                    DIR/cards/<id>.md, then print its fingerprint and the
                                    queue; the items of one batch B, such as post, share
                                    a card
  project.py DIR queue card ID C    rewrite open item ID's card and print its fingerprint
  project.py DIR queue batch KEY ID...
                                    put open items in batch KEY, keeping their ids
  project.py DIR queue done ID[@FINGERPRINT]... --answer A
                                    take each item ID off the queue and remove its card,
                                    adding `F asked NAME → A` under Decisions, then print
                                    the queue; an ID given with the FINGERPRINT its card was
                                    shown with refuses, taking none off, once that changed
  project.py DIR queue show         print the strip a reply carries, then every item, in
                                    the priority's order, then the priority's note
  project.py DIR phase SLUG --result R (--goal G --proof P | --park REASON)
                                    end the running phase: save project.md to
                                    phases/<NN>-SLUG.md, add its line under Phases, reset
                                    the phase's sections, then start the next or park
  project.py DIR start --goal G --proof P
                                    start the next phase on a parked project
  project.py DIR tick [--send]      print what changed since the last tick that T3 doesn't
                                    report; --send messages it to the coordinator's thread
                                    and saves DIR/tick.json, while Heartbeat is `tick`
  project.py DIR priority set WORDS --match TERM [TERM...] [--until WHEN]
                                    write the user's priority, in their words, for every
                                    project beside DIR: items and queued units a TERM names
                                    go first, until WHEN (default a day); `priority clear`
                                    ends it, `priority show` prints it
  project.py DIR status [--html] [--no-live]
                                    print the project's overview as JSON (references/status.md),
                                    reading thread, PR, and check state live; --html prints
                                    a self-contained page instead; --no-live skips t3 and gh.
                                    Never writes DIR

TEXT, VALUE, C, or A `-` reads standard input. A row's Worker cell is SLUG, or SLUG followed by ` (`
and a label. State starts with one of STATES; detail may follow, as in
`done: #12 MERGED`. While ◉ Main holds a question for the user, or its thread can't be read,
`queue card`, `queue batch`, and `queue done` also print a line naming its thread and the keys of
the items they changed or took off. Exits 2 on a usage error and 1 on a file it can't edit."""
from __future__ import annotations

import argparse
import concurrent.futures
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import NamedTuple

from project_queue import (FINGERPRINT, PR_RANGE, PR_REF, PRIORITY_FILE, QUEUE_RANK, Item, Priority, ProjectError, _cells,
                           _end, _line, _pr_refs, _ranges, _row, _section, _unlabel, _write, ask_key, card_file,
                           card_text, card_note, fingerprint, main_thread, open_item, priority, priority_note, queue_add, queue_batch, queue_done, queue_show, queued, read_card,
                           set_priority, write_card)

STATES = ("queued", "overdue", "unknown", "running", "waiting", "stuck", "done", "dropped",
          "replaced by <worker>", "absorbed into <worker>")
STATE = re.compile(r"(queued|overdue|unknown|running|waiting|stuck|done|dropped)\b|(replaced by|absorbed into) \S")
COLUMNS = {"proof": "Proof", "thread": "Thread", "pr": "Branch or PR", "state": "State", "waits": "Waits on",
           "last": "Last side effect", "issue": "Issue"}  # Issue is optional: `worker --issue` adds it
SKELETON = """# ◆ {project}

Coordinator: {coordinator} · Checkout: {checkout}

## Goal

{goal}
Proof: {proof}
Follow-ups: none

## Queue

Next id: 1

| # | Kind | Name | From | Since |
|---|---|---|---|---|

## Decisions

## Workers

| Worker | Proof | Thread | Branch or PR | State | Waits on | Last side effect |
|---|---|---|---|---|---|---|

## Learnings

## Listening

- Heartbeat: none
- Startup: none
- Watches: none
"""


def _insert(lines: list[str], name: str, line: str) -> None:
    """Puts `line` after the section's last non-blank line, keeping a blank line before
    the next heading."""
    start, end = _section(lines, name)
    at = next(i for i in range(end - 1, start - 1, -1) if lines[i].strip()) + 1
    added = [line] if at > start + 1 else ["", line]
    if at < len(lines) and lines[at].startswith("## "):
        added.append("")
    lines[at:at] = added


def _bullet(text: str) -> str:
    """text as one list item: every line ending, CRLF and a lone CR too, as an indented
    line, so no line of it reads as a heading or a row of its own."""
    return "- " + text.replace("\r\n", "\n").replace("\r", "\n").strip().replace("\n", "\n  ")


def _dated(text: str) -> str:
    if not text.strip():
        raise ProjectError("empty text")
    return _bullet(f"{date.today().isoformat()} · {text.strip()}")


def decide(lines: list[str], text: str) -> None:
    _insert(lines, "Decisions", _dated(text))


def learn(lines: list[str], text: str) -> None:
    _insert(lines, "Learnings", _dated(text))


def worker(lines: list[str], slug: str, **columns: str | None) -> dict[str, str]:
    """Writes the row for slug, or a new one, and returns it as {column: cell}."""
    state = columns.get("state")
    if state is not None and not STATE.match(state):
        raise ProjectError(f"state {state!r} doesn't start with one of: {', '.join(STATES)}")
    if "|" in slug:  # a column value escapes it, but the lookup matches the Worker cell as written
        raise ProjectError(f"a worker name holds no |: {slug!r}")
    for value in [slug, *(v for v in columns.values() if v is not None)]:
        if "\n" in value or not value.strip():
            raise ProjectError(f"a cell is one non-empty line: {value!r}")
    start, end = _section(lines, "Workers")
    table = [i for i in range(start + 1, end) if lines[i].startswith("|")]
    if len(table) < 2:
        raise ProjectError("no Workers table")
    header = _cells(lines[table[0]])
    if columns.get("issue") is not None and COLUMNS["issue"] not in header:  # a table from before the column
        for i, ending in zip(table, [f" {COLUMNS['issue']} |", "---|", *["  |"] * (len(table) - 2)]):
            lines[i] = lines[i].rstrip() + ending
        header.append(COLUMNS["issue"])
    rows = [i for i in table[2:] if (first := _cells(lines[i])[0]) == slug or first.startswith(f"{slug} (")]
    if len(rows) > 1:
        raise ProjectError(f"{len(rows)} Workers rows match {slug!r}")
    if not rows and state is None:  # most likely a mistyped slug
        raise ProjectError(f"no Workers row matches {slug!r}: a new row needs --state")
    cells = _cells(lines[rows[0]]) if rows else [slug] + ["—"] * (len(header) - 1)
    if len(cells) != len(header):  # a hand edit dropped or split a cell: which one is a guess
        raise ProjectError(f"the {slug!r} row has {len(cells)} cells and the header {len(header)}: fix it by hand")
    for key, value in columns.items():
        if value is not None:
            if COLUMNS[key] not in header:
                raise ProjectError(f"the Workers table has no {COLUMNS[key]!r} column")
            cells[header.index(COLUMNS[key])] = value.strip().replace("|", "\\|")
    if rows:
        lines[rows[0]] = _row(cells)
    else:
        lines.insert(table[-1] + 1, _row(cells))
    return dict(zip(header, cells))


def listen(lines: list[str], key: str, value: str) -> None:
    start, end = _section(lines, "Listening")
    if not key.strip() or ":" in key or not value.strip() or "\n" in value.strip():
        raise ProjectError("listen takes a KEY without a colon and a one-line VALUE")
    line = _bullet(f"{key}: {value.strip()}")
    found = [i for i in range(start + 1, end) if lines[i].startswith(f"- {key}:")]
    if found:
        lines[found[0]] = line
    else:
        _insert(lines, "Listening", line)


def resolve(lines: list[str], folder: Path, answered: list[str], answer: str) -> list[Item]:
    """Takes each answered item, `<id>` or `<id>@<fingerprint>`, off the queue, recording
    `<from> asked <name> → <answer>` under Decisions, and returns them. Every fingerprint is
    checked first, so one given to an older card refuses the lot and nothing is recorded."""
    if not answer.strip():
        raise ProjectError("--answer takes the pick in words and the user's own")
    picks = []
    for token in answered:
        ident, mark, expect = token.partition("@")
        if not (ident.isascii() and ident.isdigit()) or (mark and not FINGERPRINT.match(expect)):
            raise ProjectError(f"queue done takes <id> or <id>@<fingerprint>, the 12 characters its card was "
                               f"shown with, not {token!r}")
        picks.append((int(ident), expect or None))
    for ident, expect in picks:
        if expect and (current := fingerprint(open_item(lines, ident), read_card(folder, ident))) != expect:
            raise ProjectError(f"item {ident} changed since fingerprint {expect}: it is now {current}, so the "
                               "answer is to an older card. Leave the item open")
    taken = [queue_done(lines, ident) for ident, _ in picks]
    for item in taken:
        decide(lines, f"{item.source} asked {item.name} → {answer.strip()}")
    return taken


def _queued_units(lines: list[str]) -> list[tuple[str, str, str]]:
    """Each queued Workers row as (slug, the cells that say what it is, what it waits on), oldest
    first; Waits on stays out of the second, so a unit waiting on the priority's work isn't it."""
    return [(row.get("Worker", "?").split(" (")[0],
             " ".join(value for key, value in row.items() if key != COLUMNS["waits"]), row.get(COLUMNS["waits"], ""))
            for row in _workers(lines)[0] if row.get(COLUMNS["state"], "").startswith("queued")]


def _held(root: Path) -> Priority | None:
    """The machine's priority from `root`, the folder that holds every project folder, or None
    with the reason on standard error when it can't be read, so a broken file never stops a queue."""
    try:
        return priority(root)
    except ProjectError as error:
        print(error, file=sys.stderr)
        return None


FINAL = re.compile(r"(done|dropped)\b|(replaced by|absorbed into) \S")  # the end states in STATE
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
PARKED = "Parked "  # a parked Goal's first line: `Parked <date>: <reason>`


def phase(lines: list[str], archive: str, result: str, *,
          goal: str | None = None, proof: str | None = None, park: str | None = None) -> list[str]:
    """Ends the running phase whose snapshot is at `archive` (`phases/<NN>-<slug>.md`): adds
    `- <date> · <NN-slug>: RESULT · ARCHIVE` under Phases, creating it after Goal; empties
    Decisions and Learnings; removes each Result section; drops Workers rows in a FINAL
    state; then writes Goal as GOAL and `Proof: PROOF`, or as `Parked <date>: PARK`, keeping
    its Delivery line and Follow-ups. Refuses a parked project, a rerun of the phase end
    just recorded, and anything but goal and proof, or park alone. Returns the Worker cells
    of the rows `_drop_final` kept unread."""
    if _parked(lines):
        raise ProjectError("the project is parked: start its next phase with start")
    if (goal is None or proof is None) == (park is None):
        raise ProjectError("a phase ends with a goal and a proof, or with park alone")
    slug = Path(archive).stem.split("-", 1)[1]
    if goal is not None and _rerun(lines, slug, goal, proof):
        raise ProjectError(f"phase {slug!r} already ended with this goal and proof, and nothing is recorded since: the project is in its next phase; to end a new phase like it, give it another slug")
    today = date.today().isoformat()
    body = [f"{PARKED}{today}: {_line('park', park)}"] if park is not None else _next(goal, proof)
    line = f"- {today} · {Path(archive).stem}: {_line('result', result)} · {archive}"
    while (heading := next((i for i, text in enumerate(lines)
                            if text == "## Result" or text.startswith("## Result (")), None)) is not None:
        del lines[heading:_end(lines, heading)]
    for name in ("Decisions", "Learnings"):
        if f"## {name}" in lines:
            start_at, end = _section(lines, name)
            lines[start_at + 1:end] = [""]
    unread = _drop_final(lines)
    _goal(lines, body)
    if "## Phases" in lines:
        _insert(lines, "Phases", line)
    else:
        at = _section(lines, "Goal")[1]
        lines[at:at] = ["## Phases", "", line, ""]
    return unread


def _rerun(lines: list[str], slug: str, goal: str, proof: str) -> bool:
    """The phase end just recorded: the newest Phases line ended `slug`, Goal already opens
    with `goal` and `proof`, and Decisions and Learnings are still as `phase` left them, empty.
    Content can't tell such a retry from a new phase with the same slug, goal, and proof and
    nothing recorded, so the refusal names the way out: another slug."""
    if "## Phases" not in lines:
        return False
    start_at, end = _section(lines, "Phases")
    entries = [text for text in lines[start_at + 1:end] if text.startswith("- ")]
    goal_at, goal_end = _section(lines, "Goal")
    current = [text.strip() for text in lines[goal_at + 1:goal_end] if text.strip()][:2]
    untouched = all(not any(text.strip() for text in lines[a + 1:b])
                    for a, b in (_section(lines, name) for name in ("Decisions", "Learnings")
                                 if f"## {name}" in lines))
    return (bool(entries) and re.search(rf" · \d+-{re.escape(slug)}: ", entries[-1]) is not None
            and current == _next(goal, proof) and untouched)


def start(lines: list[str], goal: str, proof: str) -> None:
    """Starts the next phase on a parked project: Goal becomes GOAL and `Proof: PROOF`,
    keeping its Delivery line and Follow-ups. Refuses a project whose phase is running."""
    if not _parked(lines):
        raise ProjectError("the project's phase is running: end it with phase")
    _goal(lines, _next(goal, proof))


def _next(goal: str, proof: str) -> list[str]:
    return [_line("goal", goal), f"Proof: {_line('proof', proof)}"]


def _parked(lines: list[str]) -> bool:
    """Goal opens with `phase`'s parked line, `Parked <date>: `, and has no `Proof:` above its
    Follow-ups, so a running goal that happens to start with the word stays running."""
    start_at, end = _section(lines, "Goal")
    body = lines[start_at + 1:end]
    body = body[:next((i for i, text in enumerate(body) if text.startswith("Follow-ups:")), len(body))]
    first = next((text for text in body if text.strip()), "")
    return (re.match(rf"{PARKED}\d{{4}}-\d\d-\d\d: ", first) is not None
            and not any(text.startswith("Proof:") for text in body))


def _goal(lines: list[str], body: list[str]) -> None:
    """Replaces Goal's body with `body`, any `Delivery:` line above its Follow-ups, since an
    open PR keeps its delivery's rules, and its Follow-ups: the `Follow-ups:` line and the
    lines after it up to Goal's next `###` subheading or its end, or `Follow-ups: none`."""
    start_at, end = _section(lines, "Goal")
    at = next((i for i in range(start_at + 1, end) if lines[i].startswith("Follow-ups:")), None)
    delivery = [text for text in lines[start_at + 1:end if at is None else at] if text.startswith("Delivery:")]
    follow_ups = ["Follow-ups: none"]
    if at is not None:
        stop = next((i for i in range(at + 1, end) if lines[i].startswith("### ")), end)
        while not lines[stop - 1].strip():
            stop -= 1
        follow_ups = lines[at:stop]
    lines[start_at + 1:end] = ["", *body, *delivery, *follow_ups, ""]


def _drop_final(lines: list[str]) -> list[str]:
    """Drops Workers rows whose State is FINAL. A row whose cells don't match the header
    stays, since its State is a guess, and its Worker cell is returned."""
    if "## Workers" not in lines:
        return []
    start_at, end = _section(lines, "Workers")
    table = [i for i in range(start_at + 1, end) if lines[i].startswith("|")]
    header = _cells(lines[table[0]]) if table else []
    if len(table) < 2 or COLUMNS["state"] not in header:
        return []
    state = header.index(COLUMNS["state"])
    unread = []
    for i in reversed(table[2:]):
        cells = _cells(lines[i])
        if len(cells) != len(header):
            unread.insert(0, cells[0] if cells else lines[i])
        elif FINAL.match(cells[state]):
            del lines[i]
    return unread


def _archive_name(folder: Path, snapshot: bytes, slug: str) -> str:
    """The archive path from `folder` for `snapshot`: `phases/<NN>-<slug>.md`, NN one past
    the highest there, from 01, or a file there that already holds these bytes, left by a
    run whose project.md write failed."""
    phases = folder / "phases"
    numbered = [(m, p) for p in phases.iterdir() if (m := re.match(r"(\d+)-(.+)\.md\Z", p.name))] \
        if phases.is_dir() else []
    for match, path in numbered:
        if match.group(2) == slug and path.read_bytes() == snapshot:
            return f"phases/{path.name}"
    return f"phases/{max((int(m.group(1)) for m, _ in numbered), default=0) + 1:02d}-{slug}.md"


def _archive(folder: Path, snapshot: bytes, archive: str) -> None:
    """Writes `snapshot` to `archive` under `folder`, never overwriting, and no wider than
    project.md; an archive already there, which `_archive_name` found holds these bytes,
    only narrows."""
    path, mode = folder / archive, (folder / "project.md").stat().st_mode
    if path.exists():
        os.chmod(path, path.stat().st_mode & mode)
        return
    path.parent.mkdir(exist_ok=True)
    handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=".phase.")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(snapshot)
        os.chmod(tmp, mode)  # no wider than its source
        os.link(tmp, path)  # fails if the name exists, where os.replace would overwrite it
    finally:
        os.unlink(tmp)


# The tick: the machine's timer runs `tick --send` every 10 minutes (references/tick.md), so
# the coordinator's model wakes only for news T3 doesn't deliver. A heartbeat that woke it
# hourly took no action on 91% of its turns.
ACTIVE = {"preparing", "queued", "starting", "running", "waiting"}  # T3's run statuses still under way
THREAD_ROW = re.compile(r"(running|overdue|unknown)\b")  # a row whose thread should be running
PR_ROW = re.compile(r"(running|overdue|unknown|waiting|stuck)\b")  # a row whose PR is still open work
LINK = re.compile(r"t3-thread://v2/(?P<environment>[^/>\s)]+)/(?P<thread>[^>\s)]+)")  # bare, in <…>, or a Markdown link's (…)
REMOTE = re.compile(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$")
# Seconds with no new thread item before a worker counts as stalled, by its thread's status. A
# waiting worker's background work wakes it when it ends: of 938 such waits upstream measured
# (2026-11-03 to 12-03), 9 ran 30 min or more, and three stalls ran 40 to 60.
STALL = {"running": 3600, "waiting": 1800}
REPEAT = 3600  # a finding still true this long after it was sent is sent again
TIMER_STAMP = ".tick"  # touched in the coordinator folder by scripts/tick.sh on each run
STALE_TIMER = "the tick timer hasn't run in 20 minutes: install it as references/tick.md says"
IDLE_DRAFT = 1800  # seconds a draft may sit at one head before it needs a named wait
TIME = r"(?:\d{4}-\d\d-\d\d(?:[ T]\d{1,2}:\d\d(?::\d\d)?)?|\d{1,2}:\d\d(?::\d\d)?)Z?(?:\s*UTC)?"
TIME_NOTE = re.compile(rf"(?:[·—–,]\s*)?(?:\(\s*since\b[^()]*\)|\(\s*{TIME}\s*\)|(?:since\s+)?{TIME})", re.I)  # when a wait started
PR_PAGE = re.compile(r"(github\.com/[\w.-]+/[\w.-]+/pull/\d+)[/?#][^\s;]*")  # a PR URL's subpage, such as /files


def _run(args: list[str], cwd: Path | None = None, stdin: str | None = None) -> tuple[int, str]:
    try:
        done = subprocess.run(args, cwd=cwd, input=stdin, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        return 127, str(error)
    return done.returncode, done.stdout if done.returncode == 0 else done.stderr


def _warn(text: str) -> None:
    """A line for the timer's log, which has no times of its own, stamped in UTC."""
    print(f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} {text}", file=sys.stderr)


def _reason(out: str) -> str:
    """The last line of a CLI's error output, for the timer's log."""
    return (out.strip().splitlines() or [""])[-1][:200]


def show_thread(thread: str, caller: str = "tick") -> dict | None:
    """The thread's state from `t3 thread show`, or None when it can't be read, with the
    CLI's reason in the log under `caller`."""
    code, out = _run(["t3", "thread", "show", thread, "--json", "--messages", "0", "--log-level", "error"])
    if code != 0:
        _warn(f"{caller}: `t3 thread show {thread}` exited {code}: {_reason(out)}")
        return None
    # A t3 CLI older than the server can still log a multi-line warning to stdout ahead of
    # the JSON, so parse from the first line that opens an object holding the thread.
    for start in re.finditer(r"^\{", out, re.M):
        try:
            state = json.JSONDecoder().raw_decode(out, start.start())[0]["thread"]
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(state, dict) and isinstance(state.get("status"), str):  # what every wake reads
            return state
    _warn(f"{caller}: `t3 thread show {thread}` printed no thread with a status")
    return None


class Pull(NamedTuple):
    state: str  # "OPEN", "MERGED", or "CLOSED"
    draft: bool
    head: str  # the head commit's SHA
    author: str  # the login that opened it
    reviewers: tuple[str, ...] = ()  # the logins and teams asked to review it


def view_pr(ref: str) -> Pull | None:
    """The state, draft flag, head, author, and requested reviewers of `owner/repo#N`; None
    when unread."""
    repo, number = ref.split("#")
    code, out = _run(["gh", "pr", "view", number, "-R", repo, "--json", "state,isDraft,headRefOid,author,reviewRequests"])
    if code:
        _warn(f"tick: `gh pr view {number} -R {repo}` exited {code}: {_reason(out)}")
    try:
        pr = json.loads(out) if code == 0 else None
        return Pull(pr["state"], pr["isDraft"], pr["headRefOid"], pr["author"]["login"],
                    tuple(who.get("login") or who.get("name") or "" for who in pr["reviewRequests"])) if pr else None
    except (ValueError, KeyError, TypeError):
        return None


def gh_user() -> str:
    """The login gh runs as, or "" when unread."""
    code, out = _run(["gh", "api", "user", "-q", ".login"])
    if code:
        _warn(f"tick: `gh api user` exited {code}: {_reason(out)}")
    return out.strip() if code == 0 else ""


def this_environment() -> str:
    """This machine's T3 environment id, or "" when unknown."""
    path = Path(os.environ.get("T3CODE_HOME") or "~/.t3").expanduser() / "userdata" / "environment-id"
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def elsewhere(link: re.Match | None, here: str) -> bool:
    """Whether a thread link names another machine's environment, which T3 here can't read or
    message; a link or an environment that's unknown counts as this machine's."""
    return bool(link and here and link["environment"] != here)


def timer_stale(root: Path) -> bool:
    """Whether scripts/tick.sh hasn't stamped `root`, the coordinator folder, in 20 minutes."""
    stamp = root / TIMER_STAMP
    return not stamp.exists() or time.time() - stamp.stat().st_mtime > 1200


def send_thread(thread: str, text: str) -> None:
    """Queues `text` as the thread's next turn with `t3 thread send`."""
    code, out = _run(["t3", "thread", "send", thread, "-"], stdin=text)
    if code:
        raise ProjectError(f"t3 thread send failed: {out.strip()[:300]}")


def _pr(ref: str) -> dict | None:
    """{title, state, isDraft} of `owner/repo#N` for status; None when unread. view_pr reads
    the head, author, and reviewers too, which status doesn't show."""
    repo, number = ref.split("#")
    code, out = _run(["gh", "pr", "view", number, "-R", repo, "--json", "title,state,isDraft"])
    if code:
        _warn(f"status: `gh pr view {number} -R {repo}` exited {code}: {_reason(out)}")
    try:
        pr = json.loads(out) if code == 0 else None
        return {key: pr[key] for key in ("title", "state", "isDraft")} if pr else None
    except (ValueError, KeyError, TypeError):
        return None


def _checks(ref: str) -> dict[str, int] | None:
    """The count of `owner/repo#N`'s checks per gh bucket (pass, fail, pending, skipping,
    cancel), {} when it has none, None when unread. With --json, gh exits 0 while checks are
    pending, and 1 with `no checks reported` when there are none."""
    repo, number = ref.split("#")
    code, out = _run(["gh", "pr", "checks", number, "-R", repo, "--json", "bucket"])
    if code and "no checks reported" in out:
        return {}
    try:
        counts: dict[str, int] = {}
        for check in json.loads(out) if code == 0 else None:
            counts[check["bucket"]] = counts.get(check["bucket"], 0) + 1
        return counts
    except (ValueError, KeyError, TypeError):
        _warn(f"status: `gh pr checks {number} -R {repo}` exited {code}: {_reason(out)}")
        return None


def _header(lines: list[str], field: str) -> str:
    """A `Field: value` from the line under the title, up to the next ` · `."""
    line = next((text for text in lines if text.startswith("Coordinator:")), "")
    match = re.search(rf"(?:^| · ){field}: (.*?)(?= · |$)", line)
    return match.group(1).strip() if match else ""


def _workers(lines: list[str]) -> tuple[list[dict[str, str]], list[str]]:
    """The Workers rows as {column: cell}, and the rows whose cells don't match the header."""
    start, end = _section(lines, "Workers")
    table = [i for i in range(start + 1, end) if lines[i].startswith("|")]
    if len(table) < 2:
        return [], []
    header, rows, odd = _cells(lines[table[0]]), [], []
    for i in table[2:]:
        cells = _cells(lines[i])
        if len(cells) == len(header):
            rows.append(dict(zip(header, cells)))
        else:
            odd.append(lines[i])
    return rows, odd


def _listened(lines: list[str], key: str) -> str:
    start, end = _section(lines, "Listening")
    return next((lines[i][len(f"- {key}:"):].strip() for i in range(start + 1, end)
                 if lines[i].startswith(f"- {key}:")), "")


def _checkout(lines: list[str]) -> Path | None:
    """The Checkout field's directory: the path as written, or, when that isn't a directory,
    without a trailing note such as ` (on `main`)`, so a path holding a parenthesis still
    reads. None when it's empty."""
    value = _header(lines, "Checkout")
    if not value:
        return None
    path = Path(value).expanduser()
    return path if path.is_dir() else Path(re.sub(r" \([^()]*\)$", "", value)).expanduser()


class Wait(NamedTuple):
    pull: str  # the PR that waits, "owner/repo#N"
    blocker_pull: str | None  # "owner/repo#N" when the blocker is one PR written alone


def _waits(cell: str, origin: str, repos: set[str]) -> list[Wait]:
    """The Waits on entries, split at `;`, that name their PR as `<PR> ← <blocker>`, such as
    `#21 ← acme/tools#138` or `#20 ← sandbox tests`, each PR read as _shown reads it. A
    side that holds more than PRs, such as `web #20`, names no PR; any other entry, such as a
    call, a slot, or a worker, is free text and isn't returned. A PR the origin can't
    resolve keeps the `?` form _shown gives it."""
    def alone(text: str) -> set[str] | None:  # its PRs, when it holds nothing else
        refs = _shown(text, repos, origin)
        # A range written out as _ranges bounds it; one too wide keeps its dash, so its side is prose.
        rest = PR_REF.sub("", PR_RANGE.sub(lambda match: _ranges(match[0]), text))
        rest = rest.replace("https://", "").replace("http://", "")
        return refs if refs and not rest.strip(" ·,") else None

    found = []
    for entry in PR_PAGE.sub(r"\1", _unlabel(cell)).split(";"):  # a link's label may hold a `;` or a `←`
        # An autolink or a code span names the PR inside it, on either side.
        pull, arrow, blocker = (re.sub(r"[<>`]", "", part).strip() for part in entry.partition("←"))
        blocker = TIME_NOTE.sub("", blocker).strip(" ·—–-")
        if arrow and blocker.lower() not in ("", "none"):
            named = alone(blocker)
            found += [Wait(ref, next(iter(named)) if named and len(named) == 1 else None)
                      for ref in sorted(alone(pull) or ())]
    return found


# A wait on a review or approval, matched broadly, since the PR's requested reviewers already say
# whether one was asked for. Not one: a word joined into a name (review-list, bot-review-label.yml),
# a self-check such as /review-loop and the reviews it runs, an okay to mark it ready, a push that
# would dismiss an approval, the user's own call, or an approved reply. Upstream checked it
# against 139 real waits: it finds every review wait, and on a draft with no reviewer requested it
# also refuses 17 that aren't one, such as a user's call written with their name, which `the user: …`
# rewrites.
REVIEW_WAIT = re.compile(r"(?<![\w.-])(?:re-?)?(?:review(?:ers?|s|ed|ing)?|approv(?:al|als|e|ed|es|ing)?)(?![\w.-])",
                         re.I)
SELF_CHECKS = re.compile(r"(?:review[- ]loop|codex(?:'s)? review|verify[- ]work|code[- ]review|thermo-?nuclear[- ]review"
                         r"|counterpart(?:'s)? review)(?:'s)?(?: review(?:er)?s?| \w+)?"
                         r"|\b(?:okay|ok|go|approv\w*) to (?:mark|make) (?:it|\S+) ready\b|\bdismiss\w*[^;]*?approvals?\b"
                         r"|\bthe user\b[^;]*|\buser call\b[^;]*|\bapproved (?!by\b)\w+", re.I)


def open_work(lines: list[str], slug: str, row: dict[str, str]) -> None:
    """Refuses a `worker` write whose row hides an open PR: `done` while the row's PR is open,
    since the tick reads a PR only on an open row and a phase end drops done rows, and a
    Waits on naming a review of a draft no reviewer is requested on, which nobody is asked
    to give. A wait written `<PR> ← <blocker>` holds for its PR, free text for each of the
    row's PRs. A PR gh can't read passes, and so does one gh's user didn't open, such as a
    teammate's a review row lists. On Dec 1, 2026 an upstream coordinator wrote a row done
    with a wait on a maintainer's review of its draft, and the draft sat 2.5 hours with no
    reviewer asked, until the user asked why it was still a draft."""
    origin = _origin(_checkout(lines))
    repos = _repos(lines, origin)
    refs = _shown(row.get(COLUMNS["pr"], ""), repos, origin)
    reviewed: set[str] = set()
    for entry in _unlabel(row.get(COLUMNS["waits"], "")).split(";"):
        named = {wait.pull for wait in _waits(entry, origin, repos)}  # an entry that names no PR is free text
        text = entry.partition("←")[2] if named else entry
        if REVIEW_WAIT.search(PR_REF.sub("", SELF_CHECKS.sub("", text))):  # a PR names no review
            reviewed |= named or refs
    done, me = row.get(COLUMNS["state"], "").startswith("done"), None
    for ref in sorted(ref for ref in (refs if done else set()) | reviewed if not ref.startswith("?")):
        pull = view_pr(ref)
        me = gh_user() if pull and me is None else me  # read once, as the tick does
        if pull and pull.author.lower() != (me or "").lower():  # a review row's teammate PR isn't the coordinator's
            continue
        if done and ref in refs and pull and pull.state == "OPEN":
            raise ProjectError(f"{ref} is still open, so {slug!r} isn't done: the tick reads a PR only on an open "
                               "row, and a phase end drops done rows. Set --state waiting, with --waits naming who "
                               "acts next, such as the user's merge go or a requested reviewer")
        if ref in reviewed and pull and pull.state == "OPEN" and pull.draft and not pull.reviewers:
            raise ProjectError(f"{ref} is a draft with no reviewer requested, so nobody is asked for that review: "
                               "queue the call to request a reviewer or to mark it ready, and write the wait once "
                               "it's made; or write what comes first, such as /review-loop or the user's go")


def _origin(checkout: Path | None) -> str:
    """`owner/repo` of the checkout's GitHub origin, or ""."""
    code, out = _run(["git", "-C", str(checkout), "remote", "get-url", "origin"]) if checkout else (1, "")
    match = REMOTE.search(out) if code == 0 else None
    return match.group(1).removesuffix(".git") if match else ""


def _when(stamp: str | None) -> float | None:
    """Seconds since the epoch for T3's ISO time, or None."""
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() if stamp else None
    except ValueError:
        return None


def _task(tasks: list[dict]) -> str:
    """The first pending background task that holds its thread `waiting`, as T3 decides: an
    awaited one, a subagent, or a background task. Named by its description's first line, or
    its kind."""
    task = next((task for task in tasks if task.get("awaited") or task.get("kind") in ("subagent", "background_task")),
                tasks[0])
    return ((task.get("description") or "").strip().splitlines() or [task.get("kind", "?")])[0][:80]


def tick(lines: list[str], state: dict, now: float, show=show_thread, view=view_pr,
         hold: bool = True, user=gh_user) -> tuple[list[tuple[str, str]], dict] | None:
    """What changed since the last tick that T3 doesn't tell the coordinator, as (key, line)
    pairs due to send, and the state to save once they're sent; None when the coordinator's
    thread can't be read or is archived. While its turn is under way, threads are still read,
    so a stop or a stall is timed from when it happened, but nothing is due and PRs wait, so
    its own turn settles first; a finished turn that only waits on its workers holds nothing.
    hold=False, for a dry run, checks as if it were idle. A read that fails is named on
    stderr, which the timer logs. A row's thread is news when it stopped, or has a question,
    through two ticks while its row says running, since a completion T3 delivers gets its row
    fixed by then; when it runs or waits with no new item for its status's STALL since its
    `updatedAt`; or when it's on another machine, which `t3 thread show` can't read. Each of
    these repeats every REPEAT until its row changes. A PR on an open row or under Watches
    is news once when it merges, closes, reopens, or turns ready or draft against what the
    tick last saw, and a merged or closed PR still under Watches repeats like a row: T3's watch sends
    checks, comments, reviews, and conflicts, not those. So does an open draft the gh user
    opened, on an open row, at one head for IDLE_DRAFT that no `<PR> ← <blocker>` entry on
    any row names, nor the free-text Waits on of a row with one PR, and an open PR whose named
    blocker PR merged or closed, judged on fresh reads only; and, each tick until a row or
    Watches names it, an open PR a worker's thread lists, in a repo project.md names."""
    state = _lowered(state)
    coordinator = LINK.search(_header(lines, "Coordinator"))
    lead = coordinator and show(coordinator.group(2))
    if not lead or lead.get("archived"):
        _warn(f"tick: can't read the coordinator's thread, or it's archived: {_header(lines, 'Coordinator')}")
        return None
    # `waiting` is a finished turn whose background work, such as its workers, holds the thread.
    busy = hold and lead.get("status") in ACTIVE - {"waiting"}
    origin = _origin(_checkout(lines))
    seen, threads, prs, found = state.get("threads", {}), {}, {}, []
    repos = _repos(lines, origin)
    watched = _shown(_listened(lines, "Watches"), repos, origin)
    refs, unwaited, waits, named = set(watched), set(), [], set()
    listed: dict[str, str] = {}  # each PR a worker's thread lists, as owner/repo#N, and the worker
    shown = set(watched)  # each PR Watches or any row names, for the unwatched-PR finding
    rows, odd = _workers(lines)
    for line in odd:
        if any(PR_ROW.match(cell) for cell in _cells(line)):  # a cell that opens with a state
            first = (_cells(line) or ["?"])[0]
            found.append((f"odd:{first}", f"{first}: its row's cells don't match the Workers header, so the tick "
                                          "can't read it"))
    for row in rows:
        slug, row_state = row.get("Worker", "?"), row.get(COLUMNS["state"], "")
        mine = _shown(row.get(COLUMNS["pr"], ""), repos, origin)
        shown |= mine
        if PR_ROW.match(row_state):
            row_waits = _waits(row.get(COLUMNS["waits"], ""), origin, repos)
            unresolved = {ref for wait in row_waits for ref in wait if ref and ref.startswith("?")}  # flagged as the row's are
            refs, waits, unwaited = refs | mine | unresolved, waits + row_waits, unwaited | mine
            named |= {wait.pull for wait in row_waits}
            if len(mine) == 1 and row.get(COLUMNS["waits"], "").strip(" —–-").lower() not in ("", "none"):
                named |= mine  # a row with one PR: its free-text wait is that PR's
        link = LINK.search(row.get(COLUMNS["thread"], ""))
        if PR_ROW.match(row_state) and not THREAD_ROW.match(row_state) and link and link.group(1) == coordinator.group(1):
            listed.update(dict.fromkeys(_linked_refs(show(link.group(2))), slug))  # a waiting or stuck row's thread
        if not THREAD_ROW.match(row_state):
            continue
        if not link:
            found.append((f"unlinked:{slug}", f"{slug}: its row says {row_state} but has no thread link to check"))
            continue
        place, thread = link.groups()
        if place != coordinator.group(1):
            found.append((f"remote:{thread}", f"{slug}: its thread is on another machine, so read its status with "
                                              f"`t3_thread_read` and environmentId {place}"))
            continue
        now_seen = show(thread)
        if now_seen is None:
            _warn(f"tick: can't read thread {thread}")
            if thread in seen:
                threads[thread] = seen[thread]  # keep its last look, so a stall stays timed
            found.append((f"unread:{thread}", f"{slug}: `t3 thread show` can't read its thread"))
            continue
        listed.update(dict.fromkeys(_linked_refs(now_seen), slug))
        before = seen.get(thread, {})
        status, runs, items = now_seen.get("status"), now_seen.get("runCount"), now_seen.get("itemCount")
        asked = now_seen.get("pendingRequestCount") or 0
        tasks = now_seen.get("pendingBackgroundTasks") or []
        # The item count dates activity; updatedAt, which metadata such as a title also moves,
        # dates only a new count or the first look.
        since = before["since"] if before.get("items") == items and "since" in before else (
            _when(now_seen.get("updatedAt")) or now)
        threads[thread] = {"status": status, "runs": runs, "items": items, "asked": asked, "since": since}
        held = before.get("status") == status and before.get("runs") == runs  # the same for a whole tick
        if status not in ACTIVE and held:
            found.append((f"ended:{thread}:{runs}", f"{slug}: its thread stopped ({status}) while its row says {row_state}"))
        elif asked and held and before.get("asked") == asked:
            found.append((f"asked:{thread}:{asked}", f"{slug}: its thread waits on {asked} question(s) its row doesn't show"))
        elif status in STALL and now - since >= STALL[status]:
            found.append((f"stalled:{thread}:{items}", f"{slug}: no new thread item in {int((now - since) // 60)} min"
                          + (f" while it waits on `{_task(tasks)}`: if that can't end, send it what to stop and "
                             "its next step" if status == "waiting" and tasks else "")))
    unwaited = {ref for ref in unwaited if ref not in named}  # a wait on any row names its PR
    for ref in sorted(ref for ref in refs if ref.startswith("?")):
        refs.discard(ref)
        found.append((f"owner:{ref}", f"{ref.lstrip('?/')}: the tick can't tell its repo from the checkout's origin, so "
                                      "write it as owner/repo#N"))
    if busy:
        return [], {**state, "threads": threads}
    events, drafts, clocks, fresh, unread = [], {}, state.get("drafts", {}), {}, set()
    me = None
    for ref in sorted(refs):
        known = state.get("prs", {}).get(ref)
        pull = view(ref)
        prs[ref] = [pull.state, pull.draft] if pull else known  # tick.json keeps [state, draft], so a push isn't news
        fresh[ref] = pull.state if pull else None
        if not pull:
            _warn(f"tick: can't read PR {ref}")
            unread |= {key for key in state.get("sent", {}) if key.startswith(f"idle:{ref}:")}
            if ref in clocks:
                drafts[ref] = clocks[ref]  # keep its clock, but judge nothing on a stale look
        elif pull.state == "OPEN" and pull.draft:
            clock = clocks.get(ref)
            drafts[ref] = clock if clock and clock["head"] == pull.head else {"head": pull.head, "since": now}
            idle = now - drafts[ref]["since"]
            if ref in unwaited and idle >= IDLE_DRAFT:
                me = user() if me is None else me  # read once a run, and only when a draft is due
                if pull.author.lower() == me.lower():  # a review row's teammate draft isn't the coordinator's
                    found.append((f"idle:{ref}:{pull.head}", f"{ref}: a draft at {pull.head[:7]} for {int(idle // 60)} "
                                  f"min that no Waits on entry names: write `{ref} ← <what it waits on>` in its row, "
                                  "such as the user's merge go, or queue the call that moves it"))
        if ref in watched and prs[ref] and prs[ref][0] != "OPEN":  # a watch left on a finished PR
            found.append((f"watch:{ref}", f"{ref}: {prs[ref][0].lower()}, and still under Watches"))
        elif known and prs[ref] != known:
            change = ({"OPEN": "reopened"}.get(prs[ref][0], prs[ref][0].lower()) if prs[ref][0] != known[0]
                      else "turned draft" if prs[ref][1] else "marked ready")
            events.append((f"pr:{ref}", f"{ref}: {change}"))

    def state_of(ref: str) -> str | None:  # a PR only a wait or a thread names is read for it, not saved
        if ref not in fresh:
            pull = view(ref)
            fresh[ref] = pull.state if pull else None
        return fresh[ref]

    for wait in dict.fromkeys(waits):  # two rows may name one wait
        if not wait.blocker_pull or "?" in wait.pull + wait.blocker_pull:
            continue
        key, waiting, blocker = f"blocker:{wait.pull}:{wait.blocker_pull}", state_of(wait.pull), state_of(wait.blocker_pull)
        if waiting in (None, "OPEN") and None in (waiting, blocker):  # unknown, so it keeps its repeat clock
            unread.add(key)
        elif waiting == "OPEN" and blocker in ("MERGED", "CLOSED"):
            found.append((key, f"{wait.pull} waits on {wait.blocker_pull}, which {blocker.lower()}"))
    # A worker's PR that no row or Watches names: nobody watches it, so its reviews wake no one.
    # Sent each tick, not hourly, until a row or Watches names it; T3's own state can be stale.
    for ref, slug in sorted(listed.items()):
        if ref.split("#")[0] in repos and ref not in shown and state_of(ref) == "OPEN":
            events.append((f"unwatched:{ref}", f"{slug}: its thread lists {ref}, which is open and on no row or "
                                               "Watches: add it to the row's Branch or PR, and watch it once its "
                                               "owner reports it code-ready"))
    sent = {key: at for key, at in state.get("sent", {}).items() if key in {k for k, _ in found} | unread}
    repeats = [(key, line) for key, line in found if now - sent.get(key, 0) >= REPEAT]
    sent.update({key: now for key, _ in repeats})
    due = repeats + events
    kept = {**state.get("prs", {}), **{k: v for k, v in prs.items() if v}}  # a PR that leaves and returns isn't new
    return due, {"threads": threads, "prs": kept, "drafts": drafts, "sent": sent}


# status's state groups, in the order the user reads them: what needs a look, then work under
# way, then work that ended; `other` holds a State a hand edit left outside STATES.
STATUS_ORDER = ["stuck", "waiting", "overdue", "unknown", "running", "queued", "done", "dropped",
                "replaced/absorbed", "other"]
EMPTY = ("", "—", "-")  # a cell that holds nothing


def status_data(lines: list[str], *, live: bool = True, held: Priority | None = None) -> dict:
    """The project's overview as JSON-ready data, read-only. Text stays as project.md holds it.
    Groups come in STATUS_ORDER, each Workers row a unit with its worker, thread link, State,
    PRs, Issue, and Waits on. Live reads add the thread title, status, and linked PRs
    and the PR details from `t3` and `gh`. With live=False
    they're absent and neither runs; the checkout's origin is still read from git, since `#N`
    resolves against it."""
    goal = _body(lines, "Goal")
    data: dict = {"project": lines[0].removeprefix("# ◆").strip() if lines else None,
                  "goal": goal[0] if goal else None, "queue": None, "queue_unread": None,
                  "groups": [], "unread_rows": [], "decisions": _body(lines, "Decisions"),
                  "phases": _body(lines, "Phases")}
    try:
        items = queued(lines, held)  # queue show's order
        data["queue"] = None if items is None else [
            {key: value for key, value in asdict(item).items() if key != "band"} for item in items]
    except ProjectError as error:
        data["queue_unread"] = str(error)
    if "## Workers" in lines:
        origin = _origin(_checkout(lines)).lower()  # GitHub matches repos ignoring case, as _repos keeps them
        repos = _repos(lines, origin)
        rows, odd = _workers(lines)
        links = [LINK.search(row.get(COLUMNS["thread"], "")) for row in rows]
        seen = _status_threads(links) if live else {}
        linked = {url: _linked_refs(thread) for url, thread in seen.items()}
        repos.update(ref.split("#")[0] for refs in linked.values() for ref in refs)
        groups: dict[str, list[dict]] = {}
        for row, link in zip(rows, links):
            url = link.group(0) if link else None
            unit = _unit(row, url, origin, repos, linked.get(url, set()))
            thread = seen.get(url) or {}
            if thread.get("title"):
                unit["thread_title"] = thread["title"]
            if live and url and not FINAL.match(unit["state"]):
                unit["thread_status"] = thread.get("status") or "unread"
            match = STATE.match(unit["state"])
            group = (match.group(1) or "replaced/absorbed") if match else "other"
            groups.setdefault(group, []).append(unit)
        units = [unit for group in groups.values() for unit in group]
        if origin and all(pr["ref"].split("#")[0] in ("?", origin) for unit in units for pr in unit["prs"]):
            for unit in units:
                refs = {origin + pr["ref"][1:] if pr["ref"].startswith("?#") else pr["ref"] for pr in unit["prs"]}
                unit["prs"] = _sorted_prs(refs, origin)
        if live:
            _read_prs(units)
        data["groups"] = [{"state": name, "units": groups[name]}
                          for name in sorted(groups, key=STATUS_ORDER.index)]
        data["unread_rows"] = [(_cells(line) or ["?"])[0] for line in odd]
    return data


STATUS_PAGE = Path(__file__).with_name("status.html")
STATUS_DATA = '<script type="application/json" id="status-data">null</script>'  # draw(data)'s feed
PAGE_DECISIONS = 10  # the newest Decisions lines the page shows; the rest stay in project.md
PAGE_CELL = 80  # characters of a card's State or Waits on the page keeps once it sheds long text
PAGE_BUDGET = 25000  # characters a page stays under when it can, below Claude Code's 30,000-character Bash output


def status_html(data: dict) -> str:
    """status.html with status_data's data in it, so the page draws it with no network, and
    small enough for a thread to pass whole to html_render as `html`: comments, indents,
    and blank lines go, only the PAGE_DECISIONS newest decisions stay, and past
    PAGE_BUDGET the page sheds finished units' PRs, finished units, decisions, open
    units' PRs, then each card's long State and Waits on.
    The data is plain JSON in a hidden element, HTML-escaped with each backslash as
    `&#92;`: no project.md text can end the element, and no `\\uXXXX` is left for
    html_render's `html` input to turn back into a character. The page sets every text
    through textContent."""
    page = STATUS_PAGE.read_text()
    if page.count(STATUS_DATA) != 1:
        raise ValueError(f"{STATUS_PAGE} must hold the status-data block exactly once")
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    page = "\n".join(kept for kept in (line.strip() for line in page.split("\n"))
                     if kept and not kept.startswith("//")) + "\n"
    entries: list[str] = []  # a decision and its indented continuation lines, as decide writes it
    for line in data["decisions"]:
        if line.startswith("- ") or not entries:
            entries.append(line)
        else:
            entries[-1] += "\n" + line
    shown = {**data, "decisions": entries[-PAGE_DECISIONS:],
             "decisions_earlier": max(0, len(entries) - PAGE_DECISIONS),
             "groups": [{**group, "units": [_lean(unit) for unit in group["units"]]} for group in data["groups"]]}
    # Past the budget, the page sheds what matters least, saying what it left out: finished
    # units' PRs, then finished units, then decisions, then open units' PRs, then long cells.
    for shed in (_shed_finished_prs, _shed_finished_units, _shed_decisions, _shed_open_prs, _shed_long_text):
        baked = _baked(page, shown)
        if len(baked) <= PAGE_BUDGET:
            return baked
        shed(shown)
    baked = _baked(page, shown)
    if len(baked) > PAGE_BUDGET:
        print(f"status: the page is {len(baked):,} characters, over {PAGE_BUDGET:,} even with finished units "
              "and decisions, and every card's PRs, left out", file=sys.stderr)
    return baked


def _shed_finished_prs(shown: dict) -> None:
    for group in shown["groups"]:
        for unit in group["units"]:
            if FINAL.match(unit["state"]) and unit["prs"]:
                unit["prs"], unit["prs_left_out"] = [], len(unit["prs"])


def _shed_finished_units(shown: dict) -> None:
    for group in shown["groups"]:
        if group["units"] and all(FINAL.match(unit["state"]) for unit in group["units"]):
            group["units"], group["left_out"] = [], len(group["units"])


def _shed_open_prs(shown: dict) -> None:
    for group in shown["groups"]:
        for unit in group["units"]:
            if unit["prs"]:
                unit["prs"], unit["prs_left_out"] = [], len(unit["prs"])


def _shed_long_text(shown: dict) -> None:
    """Shortens each card's State and Waits on to PAGE_CELL characters, the full text
    staying in project.md."""
    for group in shown["groups"]:
        for unit in group["units"]:
            for key in ("state", "waits_on"):
                if unit.get(key) and len(unit[key]) > PAGE_CELL:
                    unit[key] = unit[key][:PAGE_CELL - 1].rstrip() + "…"


def _shed_decisions(shown: dict) -> None:
    shown["decisions_earlier"] += len(shown["decisions"])
    shown["decisions"] = []


def _lean(unit: dict) -> dict:
    """A unit as the page draws it: no empty Issue or Waits on, and no PR `ref`."""
    lean = {key: value for key, value in unit.items() if value is not None or key not in ("issue", "waits_on")}
    lean["prs"] = [{key: value for key, value in pr.items() if key != "ref"} for pr in unit["prs"]]
    return lean


def _baked(page: str, data: dict) -> str:
    text = html.escape(json.dumps(data, ensure_ascii=False, separators=(",", ":")), quote=False).replace("\\", "&#92;")
    return page.replace(STATUS_DATA, f'<div id="status-data" hidden>{text}</div>')


def _body(lines: list[str], name: str) -> list[str]:
    """The non-blank lines of `## name`, or [] when it has none or isn't there."""
    if f"## {name}" not in lines:
        return []
    start, end = _section(lines, name)
    return [text for text in lines[start + 1:end] if text.strip()]


REPO_URL = re.compile(r"github\.com/([\w.-]+/[\w.-]*[\w-])")  # a repo's GitHub link, minus a trailing `.` or `.git`


def _repos(lines: list[str], origin: str) -> set[str]:
    """Each repo project.md names in full, as an `owner/repo#N` ref or a GitHub link, and
    the checkout's origin, lowercased, as GitHub matches them."""
    text = "\n".join(_unlabel(line) for line in lines)
    named = {url_repo or repo for url_repo, _, repo, _, _ in PR_REF.findall(text) if url_repo or "/" in repo}
    named |= {repo.removesuffix(".git") for repo in REPO_URL.findall(text)}
    return {repo.lower() for repo in named | {origin} if "/" in repo}


# A run, owner/repo#183–#185 · #189–#191: the repo it opens with holds each `#N` after it. Its
# members are single PRs or ranges as PR_RANGE reads them, so `#12 - 15` isn't one.
MEMBER = rf"(?:{PR_RANGE.pattern}|#\d+)"
RUN = re.compile(rf"\b(?P<repo>[\w.-]+/[\w.-]+){MEMBER}(?P<tail>(?:\s*·\s*{MEMBER})+)")


def _status_refs(text: str, repos: set[str], origin: str, linked: set[str], bare: bool = False) -> set[str]:
    """Extract qualified PRs before resolving bare numbers. Only a known repo can be
    separated from its number by a space. Keep the same repo on every member of a range, and
    on each `#N` in a run written `acme/kit#186 · #189–#191`. A bare number left over has an
    unknown repo, and so does a short name known only under another owner or under several;
    with bare=True, as the tick reads them, they're the checkout's repo and its owner's."""
    owner = origin.split("/")[0] if origin else "?"
    by_name: dict[str, set[str]] = {}
    for repo in repos:
        by_name.setdefault(repo.split("/")[1], set()).add(repo)

    names = "|".join(re.escape(name) for name in sorted(by_name, key=len, reverse=True))
    repo = r"[\w.-]*\w(?:/[\w.-]+)?"
    prefix = rf"(?P<repo>{repo})" + (rf"|(?P<spaced>{names}) " if names else "")
    marker = rf"(?<![\w/.-])(?:{prefix})(?P<numbers>{MEMBER})\b"
    refs = set(linked)
    linked_numbers = {ref.split("#")[1] for ref in linked}

    def place(match: re.Match) -> str:
        name = (match["repo"] or match["spaced"]).lower()
        if "/" in name:
            resolved = name
        else:
            resolved = f"{owner}/{name}"
            if name in by_name and by_name[name] != {resolved} and not bare:
                resolved = f"?/{name}"
        numbers = _ranges(match["numbers"])
        for number in re.findall(r"\d+", numbers):
            if "/" in name or number not in linked_numbers:
                refs.add(f"{resolved}#{number}")
        return " "

    text = RUN.sub(lambda match: match[0][:len(match[0]) - len(match["tail"])] + re.sub(
        r"(?<![\w/])#(\d+)", lambda n: f" {match['repo']}#{n[1]}", _ranges(match["tail"])), _unlabel(text))
    remaining = re.sub(marker, place, text, flags=re.I)
    other: set[str] = set()
    _pr_refs(remaining, origin, other, bare=bare)
    refs.update(ref.lower() for ref in other if not ref.startswith("?#") or ref.split("#")[1] not in linked_numbers)
    return refs


def _unit(row: dict[str, str], url: str | None, origin: str, repos: set[str], linked: set[str]) -> dict:
    state = row.get(COLUMNS["state"], "")
    unit: dict = {"worker": row.get("Worker", "?"), "thread": url, "state": state}
    refs = _status_refs(row.get(COLUMNS["pr"], ""), repos, origin, linked)
    unit["prs"] = _sorted_prs(refs, origin)
    issue, waits = row.get(COLUMNS["issue"], ""), row.get(COLUMNS["waits"], "")
    unit["issue"], unit["waits_on"] = (issue if issue not in EMPTY else None), (waits if waits not in EMPTY else None)
    return unit


def _sorted_prs(refs: set[str], origin: str) -> list[dict]:
    return [_pr_data(ref, origin)
            for ref in sorted(refs, key=lambda ref: (ref.split("#")[0], int(ref.split("#")[1])))]


def _pr_data(ref: str, origin: str) -> dict:
    """A PR as {ref, name, url}: url None when its repo isn't known, and name `#N` in the
    checkout's repo, `owner/repo#N` in another."""
    if ref.startswith("?"):
        return {"ref": ref, "name": ref.lstrip("?/"), "url": None}
    repo, number = ref.split("#")
    return {"ref": ref, "name": f"#{number}" if repo == origin else ref,
            "url": f"https://github.com/{repo}/pull/{number}"}


def _status_threads(links: list[re.Match | None]) -> dict:
    here = this_environment()
    local = {link.group(0): link.group(2) for link in links if link and here and link.group(1) == here}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(local, pool.map(show_thread, local.values())))


def _linked_refs(thread: dict | None) -> set[str]:
    refs = set()
    for linked in (thread or {}).get("pullRequests") or []:
        ref = f"{linked.get('repository', '')}#{linked.get('number', '')}".lower()
        if re.fullmatch(r"[\w.-]+/[\w.-]+#\d+", ref):
            refs.add(ref)
    return refs


def _lowered(state: dict) -> dict:
    """tick.json with its PR refs lowercase, as _shown gives them, so a PR's last look, a
    draft's clock, and a reminder's time saved while refs kept the origin's case still count."""
    def key(saved: str) -> str:
        kind, _, rest = saved.partition(":")
        return f"{kind}:{rest.lower()}" if kind in ("idle", "watch", "blocker", "owner") else saved

    sent: dict[str, float] = {}
    for saved, at in state.get("sent", {}).items():
        sent[key(saved)] = max(at, sent.get(key(saved), at))
    return {**state, "prs": {ref.lower(): look for ref, look in state.get("prs", {}).items()},
            "drafts": {ref.lower(): clock for ref, clock in state.get("drafts", {}).items()}, "sent": sent}


def _shown(text: str, repos: set[str], origin: str) -> set[str]:
    """Each PR a Watches value, a row's PR cell, or a side of a wait names, lowercase, as status
    reads it but with a bare `#N` in the checkout's repo and a short name status leaves unknown
    in the checkout owner's; the tick, its unwatched-PR finding, and `worker`'s open-PR
    refusals all read PRs this way. `none` names none."""
    return set() if text.startswith("none") else _status_refs(text, repos, origin.lower(), set(), bare=True)


def _read_prs(units: list[dict]) -> None:
    """Read each resolved PR once. Only unfinished workers need check counts."""
    prs = {pr["ref"] for unit in units for pr in unit["prs"] if pr["url"]}
    checks = {pr["ref"] for unit in units if not FINAL.match(unit["state"]) for pr in unit["prs"] if pr["url"]}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        viewed = {ref: pool.submit(_pr, ref) for ref in prs}
        counted = {ref: pool.submit(_checks, ref) for ref in checks}
    for unit in units:
        for pr in unit["prs"]:
            if pr["ref"] not in viewed:
                continue
            seen_pr = viewed[pr["ref"]].result()
            pr["read"] = seen_pr is not None
            if seen_pr is not None:
                pr.update(title=seen_pr["title"], state=seen_pr["state"], draft=seen_pr["isDraft"])
                if not FINAL.match(unit["state"]):
                    pr["checks"] = counted[pr["ref"]].result()


def tick_message(lines: list[str], due: list[tuple[str, str]], path: Path) -> str:
    project = lines[0].removeprefix("# ◆").strip() if lines else "?"
    return "\n".join([f'<coordinator-tick project="{project}">', *(f"- {line}" for _, line in due),
                      "</coordinator-tick>",
                      f"Read {path} and handle each line with step 4 of the coordinator skill, loading it only "
                      "if it isn't in your context. Fix the line's row in project.md, or the tick repeats it."])


def _tick(folder: Path, lines: list[str], send: bool) -> int:
    """Runs tick: with --send only while Listening's Heartbeat is `tick`, saving the state
    only after the message went out, so a failed send is retried next tick."""
    if send and _listened(lines, "Heartbeat") != "tick":
        return 0
    # A copy of a project whose coordinator runs on another machine: T3 here can't read or
    # message its thread, and that machine's timer ticks it.
    lead, here = LINK.search(_header(lines, "Coordinator")), this_environment()
    if elsewhere(lead, here):
        if not send:
            print(f"its coordinator's thread is on environment {lead['environment']}, not this machine's {here}, "
                  "so that machine's timer ticks it")
        return 0
    store = folder / "tick.json"
    try:
        state = json.loads(store.read_text()) if store.exists() else {}
    except ValueError:
        state = {}
    if not send and timer_stale(folder.parent):
        print(STALE_TIMER)
    result = tick(lines, state, time.time(), hold=send)
    if result is None:
        return 1
    due, after = result
    if not send:
        print("\n".join(f"- {line}" for _, line in due) or "nothing new")
        return 0
    if due:
        send_thread(lead["thread"], tick_message(lines, due, folder / "project.md"))
    _write(store, json.dumps(after, indent=1) + "\n")
    return 0


def main_note(folder: Path, ids: list[int]) -> str | None:
    """The line telling the coordinator that ◉ Main may be asking the user about items `ids`, whose
    version this queue just changed or which it took off: while Main holds a question, or while its
    thread can't be read. A check it can't make only warns, since the queue change stands. The
    folder keeps the name the inbox found it by, even when it links elsewhere."""
    folder = Path(os.path.abspath(folder))
    try:
        main = main_thread(folder.parent) if ids else None
    except ProjectError as error:
        _warn(f"queue: {error}")
        return None
    if not main:
        return None
    thread, keys = show_thread(main, "queue"), " ".join(f"[{ask_key(folder.name, i)}]" for i in ids)
    if thread is None:
        return f"◉ Main's thread {main} can't be read, so it may be asking the user about {keys}"
    return f"◉ Main is asking the user a question in thread {main}, which may show {keys}" \
        if thread.get("pendingRequestCount") else None


def _queue(args: argparse.Namespace, path: Path, lines: list[str]) -> str:
    """One `queue` action's reply. A new card is written before its row, so a card that can't
    be written queues nothing; project.md after the reply is built, so a failure to build it
    leaves the file as it was; and a taken item's card after its answer is recorded."""
    folder, head, taken, changed = args.dir, [], [], []
    if args.action == "card":
        card = card_text(sys.stdin.read() if args.card == "-" else args.card)
        item = open_item(lines, args.ident)
        try:
            before = fingerprint(item, read_card(folder, item.id))
        except ProjectError:  # an unreadable card is what this rewrite replaces
            before = None
        write_card(folder, item.id, card)
        after = fingerprint(item, card)
        reply = f"card {item.id}: {item.kind} · {item.name} · fingerprint {after}"
        return "\n".join(filter(None, [reply, main_note(folder, [item.id] if after != before else [])]))
    if args.action == "add":
        card = card_text(sys.stdin.read() if args.card == "-" else args.card)
        added = queue_add(lines, args.kind, args.name, args.source, batch=args.batch)
        write_card(folder, added.id, card)
        head = [f"queued {added.id}: {added.kind} · {added.name} · fingerprint {fingerprint(added, card)}"]
    elif args.action == "batch":
        before = {item.id: item.batch for item in queued(lines) or []}
        batched = queue_batch(lines, args.key, args.idents)
        changed = [item for item in batched if item.batch != before.get(item.id)]
        head = [f"batched {item.id}: {item.batch} · {item.name}" for item in batched]
    elif args.action == "done":
        changed = taken = resolve(lines, folder, args.answered, sys.stdin.read() if args.answer == "-" else args.answer)
        head = [f"done {item.id}: {item.kind} · {item.name}" for item in taken]
    held = _held(folder.resolve().parent)
    items = queued(lines, held)
    notes = [held and priority_note(items or [], held, _queued_units(lines), lambda: _listened(lines, "Priority")),
             card_note(folder, items or [])]
    reply = "\n".join([*head, queue_show(items, taken), *filter(None, notes)])
    if head:
        _write(path, "\n".join(lines))
    for item in taken:  # the answer is recorded, so a card left behind only warns
        try:
            card_file(folder, item.id).unlink(missing_ok=True)
        except OSError as error:
            _warn(f"card {item.id} stays in {folder / 'cards'} ({error}), with no row to read it")
    return "\n".join(filter(None, [reply, main_note(folder, [item.id for item in changed])]))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="project.py", description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dir", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", allow_abbrev=False)
    for name in ("project", "coordinator", "checkout", "goal", "proof"):
        init.add_argument(f"--{name}", required=True)
    for name in ("decide", "learn"):
        commands.add_parser(name).add_argument("text")
    row = commands.add_parser("worker", allow_abbrev=False)
    row.add_argument("slug")
    for name in COLUMNS:
        row.add_argument(f"--{name}")
    listening = commands.add_parser("listen")
    listening.add_argument("key")
    listening.add_argument("value")
    ending = commands.add_parser("phase", allow_abbrev=False)
    ending.add_argument("slug")
    ending.add_argument("--result", required=True)
    ending.add_argument("--proof")
    next_or_park = ending.add_mutually_exclusive_group(required=True)
    next_or_park.add_argument("--goal")
    next_or_park.add_argument("--park")
    starting = commands.add_parser("start", allow_abbrev=False)
    starting.add_argument("--goal", required=True)
    starting.add_argument("--proof", required=True)
    commands.add_parser("tick", allow_abbrev=False).add_argument("--send", action="store_true")
    showing = commands.add_parser("status", allow_abbrev=False)
    showing.add_argument("--html", action="store_true")
    showing.add_argument("--no-live", action="store_true")
    queue = commands.add_parser("queue", allow_abbrev=False).add_subparsers(dest="action", required=True)
    adding = queue.add_parser("add", allow_abbrev=False)
    adding.add_argument("kind", choices=QUEUE_RANK)
    adding.add_argument("name")
    adding.add_argument("--from", dest="source", default="coordinator")
    adding.add_argument("--batch", default="")
    adding.add_argument("--card", required=True)
    carding = queue.add_parser("card", allow_abbrev=False)
    carding.add_argument("ident", type=int, metavar="id")
    carding.add_argument("card")
    resolving = queue.add_parser("done", allow_abbrev=False)
    resolving.add_argument("answered", nargs="+", metavar="ID[@FINGERPRINT]")
    resolving.add_argument("--answer", required=True)
    queue.add_parser("show", allow_abbrev=False)
    batching = queue.add_parser("batch", allow_abbrev=False)
    batching.add_argument("key")
    batching.add_argument("idents", type=int, nargs="+", metavar="id")
    ranking = commands.add_parser("priority", allow_abbrev=False).add_subparsers(dest="action", required=True)
    setting = ranking.add_parser("set", allow_abbrev=False)
    setting.add_argument("words")
    setting.add_argument("--match", action="extend", nargs="+", required=True)
    setting.add_argument("--until")
    ranking.add_parser("clear", allow_abbrev=False)
    ranking.add_parser("show", allow_abbrev=False)
    args = parser.parse_args(argv)
    if args.command == "phase" and (args.goal is None) != (args.proof is None):
        ending.error("--goal needs --proof, and --park takes neither")
    path = args.dir / "project.md"
    try:
        if args.command == "init":
            if path.exists():
                raise ProjectError(f"{path} exists")
            args.dir.mkdir(parents=True, exist_ok=True)
            _write(path, SKELETON.format(**{k: v for k, v in vars(args).items() if k not in ("dir", "command")}))
            print(path)
            return 0
        if not path.is_file():
            raise ProjectError(f"no {path}: run init first")
        if args.command == "priority":
            root = args.dir.resolve().parent
            if args.action == "set":
                held = set_priority(root, args.words, args.match, args.dir.resolve().name, args.until)
            elif args.action == "clear":
                (root / PRIORITY_FILE).unlink(missing_ok=True)
                held = None
            else:
                held = priority(root)
            print(held.line() if held else "no priority holds")
            return 0
        if args.command == "phase":
            snapshot = path.read_bytes()
            lines = snapshot.decode().replace("\r\n", "\n").replace("\r", "\n").split("\n")  # as read_text does
            if not SLUG.match(args.slug):
                raise ProjectError(f"slug {args.slug!r} isn't lowercase words joined by hyphens")
            archive = _archive_name(args.dir, snapshot, args.slug)
            unread = phase(lines, archive, args.result, goal=args.goal, proof=args.proof, park=args.park)
            _archive(args.dir, snapshot, archive)  # after every refusal
            _write(path, "\n".join(lines))
            if unread:
                print(f"kept {len(unread)} Workers rows whose cells don't match the header, so their"
                      f" State is unread: {', '.join(unread)}. Fix or delete each by hand.", file=sys.stderr)
            print(args.dir / archive)
            print(path)
            return 0
        lines = path.read_text().split("\n")
        if args.command == "tick":
            return _tick(args.dir, lines, args.send)
        if args.command == "status":
            data = status_data(lines, live=not args.no_live, held=_held(args.dir.resolve().parent))
            if args.html:
                print(status_html(data), end="")
            else:
                print(json.dumps(data, ensure_ascii=False, indent=2))
            return 0
        if args.command == "queue":
            print(_queue(args, path, lines))
            return 0
        if args.command in ("decide", "learn"):
            body = sys.stdin.read() if args.text == "-" else args.text
            (decide if args.command == "decide" else learn)(lines, body)
        elif args.command == "start":
            start(lines, args.goal, args.proof)
        elif args.command == "worker":
            columns = {key: getattr(args, key) for key in COLUMNS}
            row = worker(lines, args.slug, **columns)
            if any(columns[key] is not None for key in ("pr", "state", "waits")):  # a row stands until these change
                open_work(lines, args.slug, row)
        else:
            listen(lines, args.key, sys.stdin.read() if args.value == "-" else args.value)
        _write(path, "\n".join(lines))
    except ProjectError as error:
        print(error, file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
