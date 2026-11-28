#!/usr/bin/env python3
"""Edits a coordinator project's project.md (references/project.md says what each
section holds), so the coordinator writes by hand only the Goal section and the close's
Result. Every edit leaves the rest of the file byte for byte and replaces the file atomically.

  project.py DIR init --project P --coordinator LINK --checkout PATH --goal G --proof P
  project.py DIR decide TEXT        add `- <date> · TEXT` under Decisions
  project.py DIR learn TEXT         add `- <date> · TEXT` under Learnings
  project.py DIR worker SLUG [--proof P] [--thread T] [--pr B] [--state S] [--waits W] [--last L]
                                    set a Workers row's columns, adding the row if it's new
  project.py DIR listen KEY VALUE   set `- KEY: VALUE` under Listening
  project.py DIR queue add KIND NAME [--from F] [--batch B]
                                    queue an item that waits on the user (KIND: stuck,
                                    call, or do), asked by F, then print the queue; the
                                    items of one batch B, such as post, share a card
  project.py DIR queue batch KEY ID...
                                    put open items in batch KEY, keeping their ids
  project.py DIR queue done ID --answer A
                                    take item ID off the queue, adding `F asked NAME → A`
                                    under Decisions, then print the queue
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

TEXT, VALUE, or A `-` reads standard input. A row's Worker cell is SLUG, or SLUG followed by ` (`
and a label. State starts with one of STATES; detail may follow, as in
`done: #12 MERGED`. Exits 2 on a usage error and 1 on a file it can't edit."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

STATES = ("queued", "overdue", "unknown", "running", "waiting", "stuck", "done", "dropped",
          "replaced by <worker>", "absorbed into <worker>")
STATE = re.compile(r"(queued|overdue|unknown|running|waiting|stuck|done|dropped)\b|(replaced by|absorbed into) \S")
COLUMNS = {"proof": "Proof", "thread": "Thread", "pr": "Branch or PR", "state": "State", "waits": "Waits on",
           "last": "Last side effect"}
CELL = re.compile(r"(?<!\\)\|")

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


class ProjectError(Exception):
    pass


def _section(lines: list[str], name: str) -> tuple[int, int]:
    """The index of `## name` and the index where its section ends."""
    try:
        start = lines.index(f"## {name}")
    except ValueError:
        raise ProjectError(f"no `## {name}` section")
    return start, _end(lines, start)


def _end(lines: list[str], start: int) -> int:
    return next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))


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


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in CELL.split(row.strip())[1:-1]]


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _dated(text: str) -> str:
    if not text.strip():
        raise ProjectError("empty text")
    return _bullet(f"{date.today().isoformat()} · {text.strip()}")


def decide(lines: list[str], text: str) -> None:
    _insert(lines, "Decisions", _dated(text))


def learn(lines: list[str], text: str) -> None:
    _insert(lines, "Learnings", _dated(text))


def worker(lines: list[str], slug: str, **columns: str | None) -> None:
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


# The queue: every stuck run, call, and Do that waits on the user, one row each, so a wake or
# a compaction finds what the user still owes instead of rebuilding it from memory. A Batch
# column, written the first time `queue add --batch` or `queue batch` names one, marks calls
# one card can carry, such as `post` or `merge:<stack>`, since on Nov 27, 2026 five review
# posts for one teammate took six separate goes over 95 minutes.
QUEUE_HEADER = ["#", "Kind", "Name", "From", "Since"]
QUEUE_BATCHED = [*QUEUE_HEADER, "Batch"]
QUEUE_RANK = {"stuck": 0, "call": 1, "do": 2}  # step 5's order; oldest first within a kind
COUNTER = "Next id: "
BATCH = re.compile(r"[\w:.#-]{1,40}\Z")
AGED = timedelta(days=1)  # an item waiting this long under a priority goes first, so none starves


@dataclass(frozen=True)
class Item:
    id: int
    kind: str
    name: str
    source: str
    since: str
    batch: str = ""
    band: int = 0  # under a priority: 0 waited a day under it, 1 its own, 2 the rest; a card keeps to one

    def cells(self, width: int) -> list[str]:
        return [str(self.id), self.kind, self.name, self.source, self.since, self.batch][:width]


def _queue_cells(row: str) -> list[str]:
    return [cell.replace("\\|", "|") for cell in _cells(row)]


def _queue_row(cells: list[str]) -> str:
    return _row([cell.replace("|", "\\|") for cell in cells])


def _queue_bounds(lines: list[str]) -> tuple[int, int, list[int], int, int] | None:
    """The Queue heading, its end, its table rows, its `Next id:` line, and the table's width,
    or None when project.md predates the queue."""
    if "## Queue" not in lines:
        return None
    start, end = _section(lines, "Queue")
    table = [i for i in range(start + 1, end) if lines[i].startswith("|")]
    if len(table) < 2 or _queue_cells(lines[table[0]]) not in (QUEUE_HEADER, QUEUE_BATCHED):
        raise ProjectError(f"the Queue table's header isn't {_row(QUEUE_HEADER)} or {_row(QUEUE_BATCHED)}: "
                           "fix it by hand")
    counter = next((i for i in range(start + 1, end) if lines[i].startswith(COUNTER)), None)
    if counter is None:
        raise ProjectError(f"the Queue has no `{COUNTER}<n>` line: fix it by hand")
    return start, end, table, counter, len(_queue_cells(lines[table[0]]))


def _queue_item(row: str, width: int) -> Item:
    cells = _queue_cells(row)
    if len(cells) != width or not cells[0].isdigit() or cells[1] not in QUEUE_RANK:
        raise ProjectError(f"a Queue row it can't read: {row.strip()!r}: fix it by hand")
    return Item(int(cells[0]), *cells[1:5], cells[5] if width > len(QUEUE_HEADER) else "")


def _since(item: Item) -> datetime:
    try:
        return datetime.strptime(item.since, "%Y-%m-%d %H:%M")
    except ValueError:  # a hand-edited time: never aged
        return datetime.max


def queued(lines: list[str], ahead: Callable[[Item], bool] | None = None, now: datetime | None = None,
           held_since: datetime | None = None) -> list[Item] | None:
    """The open items in the order the user gets them, or None without a Queue. ahead, the
    priority's test, said at held_since, puts first each item that has waited AGED under it,
    longest-waiting first, then the items it matches, then the rest, those two in step 5's order."""
    bounds = _queue_bounds(lines)
    if bounds is None:
        return None
    items = sorted((_queue_item(lines[i], bounds[4]) for i in bounds[2][2:]),
                   key=lambda item: (QUEUE_RANK[item.kind], item.id))
    if ahead is None:
        return items
    old, said = (now or datetime.now()) - AGED, held_since or datetime.min
    waited = lambda item: max(_since(item), said)
    banded = [replace(item, band=0 if waited(item) <= old else 1 if ahead(item) else 2) for item in items]
    return sorted(banded, key=lambda item: (0, waited(item), _since(item), item.id) if item.band == 0 else (item.band,))


def _batch_column(lines: list[str]) -> None:
    """Widens a table from before the Batch column, each old row's cell empty, after reading
    every row, so a table it can't read stays as it is."""
    _, _, table, _, width = _queue_bounds(lines)
    for i in table[2:]:
        _queue_item(lines[i], width)
    if width == len(QUEUE_HEADER):
        lines[table[0]], lines[table[1]] = _row(QUEUE_BATCHED), "|" + "---|" * len(QUEUE_BATCHED)
        for i in table[2:]:
            lines[i] = lines[i].rstrip() + "  |"


def _batch_key(key: str) -> str:
    if not BATCH.match(key):
        raise ProjectError("--batch takes one word of up to 40 characters, such as post or merge:receipts")
    return key


def queue_add(lines: list[str], kind: str, name: str, source: str, now: datetime | None = None,
              batch: str = "") -> Item:
    """Adds an item with the next id, never reused, and returns it. A project from before the
    queue gets an empty Queue above Decisions first, and a batch widens the table first."""
    if kind not in QUEUE_RANK:
        raise ProjectError(f"kind {kind!r} isn't one of: {', '.join(QUEUE_RANK)}")
    name, source = _line("name", name), _line("from", source)
    if batch:
        _batch_key(batch)
    if _queue_bounds(lines) is None:
        at = lines.index("## Decisions") if "## Decisions" in lines else len(lines)
        lines[at:at] = ["## Queue", "", f"{COUNTER}1", "", _row(QUEUE_HEADER), "|" + "---|" * len(QUEUE_HEADER), ""]
    if batch:
        _batch_column(lines)
    _, _, table, counter, width = _queue_bounds(lines)
    stored = lines[counter][len(COUNTER):].strip()
    ident = max([int(stored) if stored.isdigit() else 1, *(_queue_item(lines[i], width).id + 1 for i in table[2:])])
    item = Item(ident, kind, name, source, (now or datetime.now()).strftime("%Y-%m-%d %H:%M"), batch)
    lines.insert(table[-1] + 1, _queue_row(item.cells(width)))
    lines[counter] = f"{COUNTER}{ident + 1}"
    return item


def queue_batch(lines: list[str], key: str, idents: list[int]) -> list[Item]:
    """Puts open items in batch key and returns them, each keeping its id, for a call queued
    before its batch was known."""
    _batch_key(key)
    if _queue_bounds(lines) is None:
        raise ProjectError("project.md has no Queue")
    _batch_column(lines)
    found = []
    for i in _queue_bounds(lines)[2][2:]:
        item = _queue_item(lines[i], len(QUEUE_BATCHED))
        if item.id in idents:
            found.append(replace(item, batch=key))
            lines[i] = _queue_row(found[-1].cells(len(QUEUE_BATCHED)))
    if missing := sorted(set(idents) - {item.id for item in found}):
        raise ProjectError(f"no open Queue item {', '.join(map(str, missing))}")
    return found


def queue_done(lines: list[str], ident: int, answer: str) -> Item:
    """Removes item `ident`, records `<from> asked <name> → <answer>` under Decisions, and
    returns it."""
    if not answer.strip():
        raise ProjectError("--answer takes the pick in words and the user's own")
    bounds = _queue_bounds(lines)
    if bounds is None:
        raise ProjectError("project.md has no Queue")
    for i in bounds[2][2:]:
        item = _queue_item(lines[i], bounds[4])
        if item.id == ident:
            del lines[i]
            decide(lines, f"{item.source} asked {item.name} → {answer.strip()}")
            return item
    raise ProjectError(f"no open Queue item {ident}")


def card(items: list[Item]) -> list[Item]:
    """The items the next card shows: the top one, and each other of its batch in its priority
    band, so a card never carries an item past one the priority puts first. A `merge:` batch
    goes whole, since merging a stack's layer merges each one under it."""
    top = items[0]
    whole = top.batch.startswith("merge:")
    return [top, *(item for item in items[1:]
                   if top.batch and item.batch == top.batch and (whole or item.band == top.band))]


def queue_show(items: list[Item] | None) -> str:
    """The strip a reply carries, `1 of <total> need you · <name> · <from>`, or for a card of
    several `<n> of <total> need you, on one card · <batch> · <id> <name>; ...`, then every item."""
    if items is None:
        return "No Queue yet: queue every call still open with `queue add`."
    if not items:
        return "Nothing waits on the user."
    shows = card(items)
    if len(shows) > 1:
        strip = (f"{len(shows)} of {len(items)} need you, on one card · {shows[0].batch} · "
                 + "; ".join(f"{item.id} {item.name}" for item in shows))
    else:
        strip = f"1 of {len(items)} need you · {items[0].name} · {items[0].source}"
    return "\n".join([strip, *(f"  {item.id} {item.kind} · {item.name} · {item.source} · since {item.since}"
                               + (f" · {item.batch}" if item.batch else "") for item in items)])


# The priority: the user says one once, in their words, and every coordinator on the machine
# orders its queue and queued units by it. On Nov 27, 2026 the user set one by hand, a
# teammate's PRs being "the most important right now", and every queue still ran oldest first.
PRIORITY_FILE = "priority.md"  # in the folder that holds every project folder
PRIORITY_LINE = re.compile(r"- (\d{4}-\d\d-\d\d \d\d:\d\d(?::\d\d(?:\.\d{6})?)?) · ([^·]+?) · until "
                           r"(\d{4}-\d\d-\d\d \d\d:\d\d) · match: (.+?) · \"(.*)\"\Z")
PRIORITY_HEAD = """# Priority

The user's priority, in their words, which every coordinator on this machine reads: what its
terms match goes first in each Queue and among each project's queued units, behind only what
has waited a day under it. `project.py <folder> priority set` writes it and `priority clear`
removes it.
"""
STAMP = "%Y-%m-%d %H:%M"
SAID = f"{STAMP}:%S.%f"  # to the microsecond, since it names the line a coordinator echoed
LASTS = timedelta(days=1)  # a priority with no --until holds for a day
SPAN_MAX = 1000  # PRs a priority's range may name, so a typo like #1–#99999 stays one range


@dataclass(frozen=True)
class Priority:
    said: str  # SAID
    heard_in: str  # the project whose coordinator heard it
    until: str  # STAMP
    terms: tuple[str, ...]
    words: str

    def matches(self, text: str) -> bool:
        """Whether a term is in text. A term that is only PRs, a range, a URL, `owner/repo#N`,
        or `repo#N`, matches each PR text names in its fullest form; an owner rules out only
        text naming another owner, so `alice/api#41` takes `api#41` but not `bob/api#41`.
        Any other term matches as written, also against each PR text names as `#N`."""
        named = _prs(text)
        if any(refs and any(_names(named, ref) for ref in refs) for refs in map(_only_prs, self.terms)):
            return True
        text = f"{text} {' '.join(named)}"
        return any(re.search(("(?<!\\w)" if term[0].isalnum() else "") + re.escape(term)
                             + ("(?!\\w)" if term[-1].isalnum() else ""), text, re.I)
                   for term in self.terms if not _only_prs(term))

    def line(self) -> str:
        return f"- {self.said} · {self.heard_in} · until {self.until} · match: {', '.join(self.terms)} · \"{self.words}\""


def _prs(text: str) -> list[str]:
    """Each PR text names, lowercase, as `#N`, and as `repo#N` and `owner/repo#N` when it names them."""
    found = []
    for url_repo, url_n, repo, n, local in PR_REF.findall(_ranges(text, SPAN_MAX)):
        number, named = url_n or n or local, (url_repo or repo).lower()
        found += [f"#{number}", *([f"{named.split('/')[-1]}#{number}"] if named else []),
                  *([f"{named}#{number}"] if "/" in named else [])]
    return found


def _names(named: list[str], ref: str) -> bool:
    """Whether named holds ref; an `owner/repo#N` ref also takes a `repo#N` named with no owner."""
    repo = ref.partition("/")[2]
    return ref in named or bool(repo) and repo in named and not any(n.endswith(f"/{repo}") for n in named)


def _only_prs(term: str) -> list[str]:
    """The PRs a term names when it is nothing else, each in its fullest form, else []."""
    if not re.fullmatch(r"(?:\S+#\d+|#\d+(?:\s*[–-]\s*#|–)\d+|https?://\S+/pull/\d+)", term.strip()):
        return []
    found = _prs(term)
    return [ref for ref in found if "/" in ref] or [ref for ref in found if not ref.startswith("#")] or found


def priority(root: Path, now: datetime | None = None) -> Priority | None:
    """The priority in root's PRIORITY_FILE while it holds, else None. Raises ProjectError on
    a file it can't read."""
    path = root / PRIORITY_FILE
    try:
        text = path.read_text()
    except FileNotFoundError:  # none, or another coordinator just cleared it
        return None
    except (OSError, UnicodeDecodeError) as error:  # a directory, a disk fault, a hand edit
        raise ProjectError(f"{path} can't be read ({error}): fix it or remove it by hand") from error
    found = [PRIORITY_LINE.match(line) for line in text.splitlines() if line.startswith("- ")]
    if len(found) != 1 or not found[0]:
        raise ProjectError(f"{path} holds no one priority line it can read: run `priority set` or `priority clear`")
    terms = tuple(term.strip() for term in found[0][4].split(","))
    if not all(terms):
        raise ProjectError(f"{path} holds an empty match term: run `priority set` or `priority clear`")
    held = Priority(*found[0].groups()[:3], terms, found[0][5])
    try:
        until, _ = datetime.strptime(held.until, STAMP), _said(held)
    except ValueError as error:
        raise ProjectError(f"{path} holds a date that isn't one ({error}): run `priority set` or "
                           "`priority clear`") from error
    return held if until > (now or datetime.now()) else None


def set_priority(root: Path, words: str, terms: list[str], heard_in: str, until: str | None = None,
                 now: datetime | None = None) -> Priority:
    now = now or datetime.now()
    words, terms = _line("words", words), [_line("match", term) for term in terms or []]
    if not terms or any("," in term or "·" in term for term in terms):
        raise ProjectError("priority set takes at least one --match TERM, each without a comma or ·")
    try:
        end = datetime.strptime(until, STAMP if " " in until else "%Y-%m-%d") if until else now + LASTS
    except ValueError:
        raise ProjectError(f"--until takes YYYY-MM-DD or YYYY-MM-DD HH:MM, not {until!r}")
    if end <= now:
        raise ProjectError("--until is already past")
    held = Priority(now.strftime(SAID), heard_in, end.strftime(STAMP), tuple(terms), words)
    _write(root / PRIORITY_FILE, f"{PRIORITY_HEAD}\n{held.line()}\n")
    return held


def _said(held: Priority | None) -> datetime | None:
    return datetime.fromisoformat(held.said) if held else None


def _ahead(held: Priority | None, lines: list[str]) -> Callable[[Item], bool] | None:
    """The Queue's priority test, or None when no priority holds or it names no item here, so
    aging reorders only a queue the priority does."""
    test = (lambda item: held.matches(f"{item.name} {item.source}")) if held else None
    return test if test and any(map(test, queued(lines) or [])) else None


def _queued_units(lines: list[str]) -> list[tuple[str, str, str]]:
    """Each queued Workers row as (slug, the cells that say what it is, what it waits on), oldest
    first; Waits on stays out of the second, so a unit waiting on the priority's work isn't it."""
    return [(row.get("Worker", "?").split(" (")[0],
             " ".join(value for key, value in row.items() if key != COLUMNS["waits"]), row.get(COLUMNS["waits"], ""))
            for row in _workers(lines)[0] if row.get(COLUMNS["state"], "").startswith("queued")]


def priority_note(lines: list[str], held: Priority | None) -> str | None:
    """The line `queue show` adds while a priority holds: what it moves first here, and, until
    Listening's Priority line holds its time, that the coordinator echoes it once."""
    if held is None:
        return None
    items = queued(lines, _ahead(held, lines), held_since=_said(held)) or []
    hit = lambda item: held.matches(f"{item.name} {item.source}")
    last = max((at for at, item in enumerate(items) if hit(item)), default=-1)
    first = [f"{item.id} {item.name}" + ("" if hit(item) else " (waited a day under it)") for item in items[:last + 1]]
    units = [slug + (f" (waits on {waits})" if waits not in ("", "—", "slot") else "")
             for slug, text, waits in _queued_units(lines) if held.matches(text)]
    head = f'priority ({held.said[5:16]} in {held.heard_in}, until {held.until[5:]}): "{held.words}"'
    if not first and not units:
        return f"{head} · names nothing here"
    head += " · first here: " + "; ".join([*([", ".join(first)] if first else []),
                                           *([f"units {' ▸ '.join(units)}"] if units else [])])
    if _listened(lines, "Priority") == held.said:
        return head
    return f"{head}\nNew here: echo it in one line, then run `project.py <folder> listen Priority '{held.said}'`, so it shows once"


def _held(folder: Path) -> Priority | None:
    """The machine's priority, or None with the reason on standard error when it can't be read,
    so a broken file never stops a queue."""
    try:
        return priority(folder.resolve().parent)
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


def _line(name: str, value: str) -> str:
    if not value.strip() or "\n" in value.strip() or "\r" in value:
        raise ProjectError(f"--{name} takes one non-empty line")
    return value.strip()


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
LINK = re.compile(r"t3-thread://v2/([^/>\s)]+)/([^>\s)]+)")  # bare, in <…>, or a Markdown link's (…)
# A PR as its URL, owner/repo#N, repo#N (the checkout's owner), or #N (the checkout's repo).
PR_REF = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)|(?<![\w/.-])([\w.-]*\w(?:/[\w.-]+)?)#(\d+)\b"
                    r"|(?<![\w/#])#(\d+)\b")
REMOTE = re.compile(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$")
STALL = 3600  # seconds with no new thread item before a running worker counts as stalled
REPEAT = 3600  # a finding still true this long after it was sent is sent again
TIMER_STAMP = ".tick"  # touched in the coordinator folder by scripts/tick.sh on each run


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


def show_thread(thread: str) -> dict | None:
    """The thread's state from `t3 thread show`, or None when it can't be read, with the
    CLI's reason in the log."""
    code, out = _run(["t3", "thread", "show", thread, "--json", "--messages", "0", "--log-level", "error"])
    if code != 0:
        _warn(f"tick: `t3 thread show {thread}` exited {code}: {_reason(out)}")
        return None
    # A t3 CLI older than the server can still log a multi-line warning to stdout ahead of
    # the JSON, so parse from the first line that opens an object holding the thread.
    for start in re.finditer(r"^\{", out, re.M):
        try:
            return json.JSONDecoder().raw_decode(out, start.start())[0]["thread"]
        except (ValueError, KeyError, TypeError):
            continue
    return None


def view_pr(ref: str) -> list | None:
    """[state, isDraft] of `owner/repo#N`; None when unread."""
    repo, number = ref.split("#")
    code, out = _run(["gh", "pr", "view", number, "-R", repo, "--json", "state,isDraft"])
    if code:
        _warn(f"tick: `gh pr view {number} -R {repo}` exited {code}: {_reason(out)}")
    try:
        pr = json.loads(out) if code == 0 else None
        return [pr["state"], pr["isDraft"]] if pr else None
    except (ValueError, KeyError, TypeError):
        return None


def this_environment() -> str:
    """This machine's T3 environment id, or "" when unknown."""
    path = Path(os.environ.get("T3CODE_HOME") or "~/.t3").expanduser() / "userdata" / "environment-id"
    try:
        return path.read_text().strip()
    except OSError:
        return ""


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


def _ranges(text: str, bound: int = 20) -> str:
    """text with each range `#20–#22` or `#20–22`, up to bound apart, written out as `#20 #21 #22`."""
    return re.sub(r"(?<![\w/#])#(\d+)(?:\s*[–-]\s*#|–)(\d+)\b", lambda m: " ".join(
        f"#{n}" for n in range(int(m[1]), int(m[2]) + 1)) if 0 < int(m[2]) - int(m[1]) <= bound else m[0], text)


def _pr_refs(text: str, origin: str, refs: set[str]) -> None:
    """Adds each PR the text names to refs as `owner/repo#N`: `#N` and `repo#N` resolve
    against the checkout's origin, `owner/repo`, and a range `#20–#22` names each PR in
    it (`#20–22` too, but `#20 - 22` stays one PR, since 22 may count something else). Without an origin, `#N` becomes `?#N` and `repo#N` `?/repo#N`, which tick reports. A `none` Watches value names none."""
    if text.startswith("none"):
        return
    text = _ranges(text)
    owner = origin.split("/")[0] if origin else "?"
    for url_repo, url_n, repo, n, local in PR_REF.findall(text):
        repo = url_repo or (repo if not repo or "/" in repo else f"{owner}/{repo}") or origin or "?"
        refs.add(f"{repo}#{url_n or n or local}")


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


def tick(lines: list[str], state: dict, now: float, show=show_thread, view=view_pr,
         hold: bool = True) -> tuple[list[tuple[str, str]], dict] | None:
    """What changed since the last tick that T3 doesn't tell the coordinator, as (key, line)
    pairs due to send, and the state to save once they're sent; None when the coordinator's
    thread can't be read or is archived. While it runs, threads are still read, so a stop or
    a stall is timed from when it happened, but nothing is due and PRs wait, so its own turn
    settles first; hold=False, for a dry run, checks as if it were idle. A read that fails
    is named on stderr, which the timer logs. A row's thread is news when
    it stopped, or has a question, through two ticks while its row says running, since a
    completion T3 delivers gets its row fixed by then; when it runs with no new item for
    STALL since its `updatedAt`; or when it's on another machine, which `t3 thread show` can't read. Each of
    these repeats every REPEAT until its row changes. A PR on an open row or under Watches
    is news once when it merges, closes, reopens, or turns ready or draft against what the
    tick last saw, and a merged or closed PR still under Watches repeats like a row: T3's watch sends
    checks, comments, reviews, and conflicts, not those."""
    coordinator = LINK.search(_header(lines, "Coordinator"))
    lead = coordinator and show(coordinator.group(2))
    if not lead or lead.get("archived"):
        _warn(f"tick: can't read the coordinator's thread, or it's archived: {_header(lines, 'Coordinator')}")
        return None
    busy = hold and lead.get("status") in ACTIVE
    place = _header(lines, "Checkout").split(" (")[0].strip()
    checkout = Path(place).expanduser() if place else None
    origin = _origin(checkout)
    seen, threads, prs, found = state.get("threads", {}), {}, {}, []
    watched: set[str] = set()
    _pr_refs(_listened(lines, "Watches"), origin, watched)
    refs = set(watched)
    rows, odd = _workers(lines)
    for line in odd:
        if any(PR_ROW.match(cell) for cell in _cells(line)):  # a cell that opens with a state
            first = (_cells(line) or ["?"])[0]
            found.append((f"odd:{first}", f"{first}: its row's cells don't match the Workers header, so the tick "
                                          "can't read it"))
    for row in rows:
        slug, row_state = row.get("Worker", "?"), row.get(COLUMNS["state"], "")
        if PR_ROW.match(row_state):
            _pr_refs(row.get(COLUMNS["pr"], ""), origin, refs)
        link = LINK.search(row.get(COLUMNS["thread"], ""))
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
        before = seen.get(thread, {})
        status, runs, items = now_seen.get("status"), now_seen.get("runCount"), now_seen.get("itemCount")
        asked = now_seen.get("pendingRequestCount") or 0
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
        elif status == "running" and now - since >= STALL:
            found.append((f"stalled:{thread}:{items}", f"{slug}: no new thread item in {int((now - since) // 60)} min"))
    for ref in sorted(ref for ref in refs if ref.startswith("?")):
        refs.discard(ref)
        found.append((f"owner:{ref}", f"{ref.lstrip('?/')}: the tick can't tell its repo from the checkout's origin, so "
                                      "write it as owner/repo#N"))
    if busy:
        return [], {**state, "threads": threads}
    events = []
    for ref in sorted(refs):
        known = state.get("prs", {}).get(ref)
        prs[ref] = view(ref) or known
        if prs[ref] is known:
            _warn(f"tick: can't read PR {ref}")
        if ref in watched and prs[ref] and prs[ref][0] != "OPEN":  # a watch left on a finished PR
            found.append((f"watch:{ref}", f"{ref}: {prs[ref][0].lower()}, and still under Watches"))
        elif known and prs[ref] != known:
            change = ({"OPEN": "reopened"}.get(prs[ref][0], prs[ref][0].lower()) if prs[ref][0] != known[0]
                      else "turned draft" if prs[ref][1] else "marked ready")
            events.append((f"pr:{ref}", f"{ref}: {change}"))
    sent = {key: at for key, at in state.get("sent", {}).items() if key in {k for k, _ in found}}
    due = [(key, line) for key, line in found if now - sent.get(key, 0) >= REPEAT] + events
    sent.update({key: now for key, _ in due if not key.startswith("pr:")})
    kept = {**state.get("prs", {}), **{k: v for k, v in prs.items() if v}}  # a PR that leaves and returns isn't new
    return due, {"threads": threads, "prs": kept, "sent": sent}


def tick_message(lines: list[str], due: list[tuple[str, str]], path: Path) -> str:
    project = lines[0].removeprefix("# ◆").strip() if lines else "?"
    return "\n".join([f'<coordinator-tick project="{project}">', *(f"- {line}" for _, line in due),
                      "</coordinator-tick>",
                      f"Read {path} and handle each line with step 4 of the coordinator skill, loading it only "
                      "if it isn't in your context. Fix the line's row in project.md, or the tick repeats it hourly."])


def _write(path: Path, text: str) -> None:
    handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=".project.md.")
    with os.fdopen(handle, "w") as f:
        f.write(text)
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:  # a new file, or one another process just removed
        mode = 0o644
    os.chmod(tmp, mode)  # mkstemp makes it 0600
    os.replace(tmp, path)


def _tick(folder: Path, lines: list[str], send: bool) -> int:
    """Runs tick: with --send only while Listening's Heartbeat is `tick`, saving the state
    only after the message went out, so a failed send is retried next tick."""
    if send and _listened(lines, "Heartbeat") != "tick":
        return 0
    # A copy of a project whose coordinator runs on another machine: T3 here can't read or
    # message its thread, and that machine's timer ticks it.
    lead, here = LINK.search(_header(lines, "Coordinator")), this_environment()
    if lead and here and lead.group(1) != here:
        if not send:
            print(f"its coordinator's thread is on environment {lead.group(1)}, not this machine's {here}, "
                  "so that machine's timer ticks it")
        return 0
    store = folder / "tick.json"
    try:
        state = json.loads(store.read_text()) if store.exists() else {}
    except ValueError:
        state = {}
    if not send:
        stamp = folder.parent / TIMER_STAMP
        if not stamp.exists() or time.time() - stamp.stat().st_mtime > 1200:
            print("the tick timer hasn't run in 20 minutes: install it as references/tick.md says")
    result = tick(lines, state, time.time(), hold=send)
    if result is None:
        return 1
    due, after = result
    if not send:
        print("\n".join(f"- {line}" for _, line in due) or "nothing new")
        return 0
    if due:
        code, out = _run(["t3", "thread", "send", LINK.search(_header(lines, "Coordinator")).group(2), "-"],
                         stdin=tick_message(lines, due, folder / "project.md"))
        if code:
            raise ProjectError(f"t3 thread send failed: {out.strip()[:300]}")
    _write(store, json.dumps(after, indent=1) + "\n")
    return 0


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
    queue = commands.add_parser("queue", allow_abbrev=False).add_subparsers(dest="action", required=True)
    adding = queue.add_parser("add", allow_abbrev=False)
    adding.add_argument("kind", choices=QUEUE_RANK)
    adding.add_argument("name")
    adding.add_argument("--from", dest="source", default="coordinator")
    adding.add_argument("--batch", default="")
    resolving = queue.add_parser("done", allow_abbrev=False)
    resolving.add_argument("ident", type=int, metavar="id")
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
        if args.command == "queue":
            head = []
            if args.action == "add":
                item = queue_add(lines, args.kind, args.name, args.source, batch=args.batch)
                head = [f"queued {item.id}: {item.kind} · {item.name}"]
            elif args.action == "batch":
                head = [f"batched {item.id}: {item.batch} · {item.name}"
                        for item in queue_batch(lines, args.key, args.idents)]
            elif args.action == "done":
                item = queue_done(lines, args.ident, sys.stdin.read() if args.answer == "-" else args.answer)
                head = [f"done {item.id}: {item.kind} · {item.name}"]
            held = _held(args.dir)
            note = priority_note(lines, held)
            shown = queue_show(queued(lines, _ahead(held, lines), held_since=_said(held)))
            if head:  # after the response is built, so a failure to build it leaves the file as it was
                _write(path, "\n".join(lines))
            print("\n".join([*head, shown, *([note] if note else [])]))
            return 0
        if args.command in ("decide", "learn"):
            body = sys.stdin.read() if args.text == "-" else args.text
            (decide if args.command == "decide" else learn)(lines, body)
        elif args.command == "start":
            start(lines, args.goal, args.proof)
        elif args.command == "worker":
            worker(lines, args.slug, **{key: getattr(args, key) for key in COLUMNS})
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
