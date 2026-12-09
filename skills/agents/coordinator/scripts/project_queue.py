"""A coordinator project's queue and the user's priority, which `project.py queue` and
`project.py priority` edit (references/project.md says what each holds).

The queue is every stuck run, call, and Do that waits on the user, one row each in project.md's
`## Queue` table, so a wake or a compaction finds what the user still owes instead of
rebuilding it from memory:

  | # | Kind | Name | From | Since | Batch |

A Batch column, written the first time `queue add --batch` or `queue batch` names one, marks
calls one card can carry, such as `post` or `merge:<stack>`. The priority is one line in
priority.md, in the folder that holds every project folder: the user says it once, in their
words, and every coordinator on the machine orders its queue and queued units by it.

This module also holds the project.md and file helpers project.py shares, since project.py
imports it and it imports nothing of project.py's."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

CELL = re.compile(r"(?<!\\)\|")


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


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in CELL.split(row.strip())[1:-1]]


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _line(name: str, value: str) -> str:
    if not value.strip() or "\n" in value.strip() or "\r" in value:
        raise ProjectError(f"--{name} takes one non-empty line")
    return value.strip()


def _write(path: Path, text: str) -> None:
    handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(handle, "w") as f:
        f.write(text)
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:  # a new file, or one another process just removed
        mode = 0o644
    os.chmod(tmp, mode)  # mkstemp makes it 0600
    os.replace(tmp, path)


def _json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as error:
        raise ProjectError(f"{path} can't be read ({error})") from error
    if not isinstance(data, dict):
        raise ProjectError(f"{path} holds no JSON object")
    return data


MAIN_THREAD = "main.json"  # ◉ Main's thread, which `inbox.py register` writes beside the project folders
THREAD_ID = re.compile(r"[!-~]+")  # printable ASCII with no space, as every T3 thread id is


def main_thread(root: Path) -> str | None:
    """◉ Main's thread id from ROOT/main.json, or None when it holds none `inbox.py register` takes."""
    thread = (_json(root / MAIN_THREAD) or {}).get("thread")
    return thread if isinstance(thread, str) and THREAD_ID.fullmatch(thread) else None


def ask_key(project: str, ident: int) -> str:
    """The key ◉ Main's inbox and its questions give a project's Queue item."""
    return f"{project}#{ident}"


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
    band: int = 2  # under a priority: 0 waited a day under it, 1 its own, 2 the rest; a card keeps to one

    def cells(self, width: int) -> list[str]:
        return [str(self.id), self.kind, self.name, self.source, self.since, self.batch][:width]


@dataclass(frozen=True)
class Table:
    """Where the Queue table sits in project.md."""
    head: int  # the header row; the separator row follows it
    rows: list[int]  # each item's row
    counter: int  # the `Next id:` line
    width: int  # 5 cells, or 6 with the Batch column

    @property
    def last(self) -> int:
        """The table's last line, after which a new row goes."""
        return (self.rows or [self.head + 1])[-1]


def _queue_cells(row: str) -> list[str]:
    return [cell.replace("\\|", "|") for cell in _cells(row)]


def _queue_row(cells: list[str]) -> str:
    return _row([cell.replace("|", "\\|") for cell in cells])


def _table(lines: list[str]) -> Table | None:
    """The Queue table, or None when project.md predates the queue."""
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
    return Table(table[0], table[2:], counter, len(_queue_cells(lines[table[0]])))


def _queue_item(row: str, width: int) -> Item:
    cells = _queue_cells(row)
    if len(cells) != width or not cells[0].isdigit() or cells[1] not in QUEUE_RANK:
        raise ProjectError(f"a Queue row it can't read: {row.strip()!r}: fix it by hand")
    return Item(int(cells[0]), *cells[1:5], cells[5] if width > len(QUEUE_HEADER) else "")


def _rows(lines: list[str], table: Table) -> list[tuple[int, Item]]:
    """Each open item with the index of its row, in table order."""
    return [(i, _queue_item(lines[i], table.width)) for i in table.rows]


def _since(item: Item) -> datetime:
    try:
        return datetime.strptime(item.since, "%Y-%m-%d %H:%M")
    except ValueError:  # a hand-edited time: never aged
        return datetime.max


def queued(lines: list[str], held: Priority | None = None, now: datetime | None = None) -> list[Item] | None:
    """The open items in the order the user gets them, or None without a Queue. A priority that
    names an item here puts first each item that has waited AGED since it was said, longest-waiting
    first, then the items it takes, then the rest, those two in step 5's order."""
    if (table := _table(lines)) is None:
        return None
    items = [item for _, item in _rows(lines, table)]
    if held is not None and any(map(held.takes, items)):  # aging reorders only a queue the priority does
        old = (now or datetime.now()) - AGED
        items = [replace(item, band=0 if max(_since(item), held.said) <= old else 1 if held.takes(item) else 2)
                 for item in items]
    return sorted(items, key=lambda item: (*rank(item, held), item.id))


def rank(item: Item, held: Priority | None) -> tuple:
    """Where an item goes in queued()'s order before ties, which a queue breaks by id and the
    machine's inbox by age. Each project's queue sets its own bands, so the inbox keeps every
    project in its coordinator's order."""
    if item.band == 0:
        return 0, max(_since(item), held.said), _since(item)
    return item.band, QUEUE_RANK[item.kind]


def _batch_column(lines: list[str], table: Table) -> Table:
    """Widens a table from before the Batch column, each old row's cell empty, after reading
    every row, so a table it can't read stays as it is, and returns the table as it now is."""
    rows = _rows(lines, table)
    if table.width == len(QUEUE_HEADER):
        lines[table.head], lines[table.head + 1] = _row(QUEUE_BATCHED), "|" + "---|" * len(QUEUE_BATCHED)
        for i, _ in rows:
            lines[i] = lines[i].rstrip() + "  |"
        table = replace(table, width=len(QUEUE_BATCHED))
    return table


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
    if (table := _table(lines)) is None:
        at = lines.index("## Decisions") if "## Decisions" in lines else len(lines)
        lines[at:at] = ["## Queue", "", f"{COUNTER}1", "", _row(QUEUE_HEADER), "|" + "---|" * len(QUEUE_HEADER), ""]
        table = _table(lines)
    if batch:
        table = _batch_column(lines, table)
    stored = lines[table.counter][len(COUNTER):].strip()
    ident = max([int(stored) if stored.isdigit() else 1, *(item.id + 1 for _, item in _rows(lines, table))])
    item = Item(ident, kind, name, source, (now or datetime.now()).strftime("%Y-%m-%d %H:%M"), batch)
    lines.insert(table.last + 1, _queue_row(item.cells(table.width)))
    lines[table.counter] = f"{COUNTER}{ident + 1}"
    return item


def queue_batch(lines: list[str], key: str, idents: list[int]) -> list[Item]:
    """Puts open items in batch key and returns them, each keeping its id, for a call queued
    before its batch was known."""
    _batch_key(key)
    if (table := _table(lines)) is None:
        raise ProjectError("project.md has no Queue")
    found = []
    for i, item in _rows(lines, _batch_column(lines, table)):
        if item.id in idents:
            found.append(replace(item, batch=key))
            lines[i] = _queue_row(found[-1].cells(len(QUEUE_BATCHED)))
    if missing := sorted(set(idents) - {item.id for item in found}):
        raise ProjectError(f"no open Queue item {', '.join(map(str, missing))}")
    return found


def _find(lines: list[str], ident: int) -> tuple[int, Item]:
    if (table := _table(lines)) is None:
        raise ProjectError("project.md has no Queue")
    for i, item in _rows(lines, table):
        if item.id == ident:
            return i, item
    raise ProjectError(f"no open Queue item {ident}")


def open_item(lines: list[str], ident: int) -> Item:
    return _find(lines, ident)[1]


def queue_done(lines: list[str], ident: int) -> Item:
    """Removes item `ident` and returns it."""
    i, item = _find(lines, ident)
    del lines[i]
    return item


CARDS = "cards"


def card_file(folder: Path, ident: int) -> Path:
    return folder / CARDS / f"{ident}.md"


def card_text(text: str) -> str:
    """The card as read_card will read it back, with its line endings made \\n, so the fingerprint
    `queue add` and `queue card` print matches the inbox's."""
    if not text.strip():
        raise ProjectError("--card takes the card's text, or - to read it from standard input")
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def read_card(folder: Path, ident: int) -> str | None:
    """Item `ident`'s card, or None for an item queued before cards, which has none."""
    path = card_file(folder, ident)
    try:
        return path.read_text().strip()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as error:
        raise ProjectError(f"{path} can't be read ({error}): rewrite it with `queue card {ident}`") from error


def card_note(folder: Path, items: list[Item]) -> str | None:
    """The line naming each item queued before cards, which ◉ Main can show only by its name."""
    uncarded = [str(item.id) for item in items if not card_file(folder, item.id).exists()]
    return (f"no card for item{'s' if len(uncarded) > 1 else ''} {', '.join(uncarded)}, so ◉ Main shows only the "
            "name: write each with `queue card <id> -`") if uncarded else None


def write_card(folder: Path, ident: int, text: str) -> None:
    try:
        (folder / CARDS).mkdir(exist_ok=True)
        _write(card_file(folder, ident), text + "\n")
    except OSError as error:
        raise ProjectError(f"card {ident} can't be written ({error}), so nothing changed") from error


FINGERPRINT = re.compile(r"[0-9a-f]{12}\Z")  # what fingerprint() returns


def fingerprint(item: Item, card: str | None) -> str:
    """One version of an ask as the user sees it, computed on read and never stored: a revised
    card, name, or batch is a new fingerprint, so an answer to an older one can be refused."""
    fields = json.dumps([item.kind, item.name, item.batch, card], ensure_ascii=False)
    return hashlib.sha256(fields.encode()).hexdigest()[:12]


def card(items: list[Item]) -> list[Item]:
    """The items the next card shows: the top one, and each other of its batch in its priority
    band, so a card never carries an item past one the priority puts first. A `merge:` batch
    goes whole, since merging a stack's layer merges each one under it."""
    top = items[0]
    whole = top.batch.startswith("merge:")
    return [top, *(item for item in items[1:]
                   if top.batch and item.batch == top.batch and (whole or item.band == top.band))]


def queue_show(items: list[Item] | None, answered: list[Item] = ()) -> str:
    """The strip a reply carries, `1 of <total> need you · <name> · <from>`, or for a card of
    several `<n> of <total> need you, on one card · <batch> · <id> <name>; ...`, then every item.

    After `queue done`, answered is what it took off. The output then opens on the reply's
    confirmation line, `✅ **<answered>**: `, naming each, and the strip leads with what the next card shows,
    marked 🟡, so the user sees the subject changed. On Dec 3, 2026 a user answered one scope
    card, got a card on another subject whose headline opened on the first, and asked which one
    it was about. A `*` in the name is escaped, so a name holding `**` stays inside the bold."""
    if items is None:
        return "No Queue yet: queue every call still open with `queue add`."
    if not items:
        return "Nothing waits on the user."
    shows = card(items)
    mark = " 🟡" if answered else ""
    if len(shows) > 1:
        strip = (f"{len(shows)} of {len(items)} need you, on one card{mark} · {shows[0].batch} · "
                 + "; ".join(f"{item.id} {item.name}" for item in shows))
    elif answered:
        strip = f"{items[0].name}{mark} · 1 of {len(items)} need you · {items[0].source}"
    else:
        strip = f"1 of {len(items)} need you · {items[0].name} · {items[0].source}"
    names = ", ".join(f"**{item.name.replace('*', chr(92) + '*')}**" for item in answered)
    confirm = [f"✅ {names}: "] if answered else []
    return "\n".join([*confirm, strip, *(f"  {item.id} {item.kind} · {item.name} · {item.source} · since {item.since}"
                                         + (f" · {item.batch}" if item.batch else "") for item in items)])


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
    said: datetime
    heard_in: str  # the project whose coordinator heard it
    until: datetime
    terms: tuple[str, ...]
    words: str
    prs: tuple[tuple[str, ...], ...] = field(init=False, repr=False, compare=False)  # each PR term's PRs
    patterns: tuple[re.Pattern, ...] = field(init=False, repr=False, compare=False)  # each other term
    written: str | None = field(default=None, compare=False)  # said as the file wrote it, which Listening's Priority echoes

    def __post_init__(self) -> None:
        named = [tuple(_only_prs(term)) for term in self.terms]
        object.__setattr__(self, "prs", tuple(refs for refs in named if refs))
        object.__setattr__(self, "patterns", tuple(
            re.compile(("(?<!\\w)" if term[0].isalnum() else "") + re.escape(term)
                       + ("(?!\\w)" if term[-1].isalnum() else ""), re.I)
            for term, refs in zip(self.terms, named) if not refs))

    @property
    def stamp(self) -> str:
        """When it was said, as the line writes it and Listening's Priority echoes it."""
        return self.written or self.said.strftime(SAID)

    def matches(self, text: str) -> bool:
        """Whether a term is in text. A term that is only PRs, a range, a URL, `owner/repo#N`,
        or `repo#N`, matches each PR text names in its fullest form; an owner rules out only
        text naming another owner, so `alice/api#41` takes `api#41` but not `bob/api#41`.
        Any other term matches as written, also against each PR text names as `#N`."""
        named = _prs(text)
        if any(_names(named, ref) for refs in self.prs for ref in refs):
            return True
        text = f"{text} {' '.join(named)}"
        return any(pattern.search(text) for pattern in self.patterns)

    def takes(self, item: Item) -> bool:
        """Whether it names a queue item, by its name or who asked."""
        return self.matches(f"{item.name} {item.source}")

    def line(self) -> str:
        return (f"- {self.stamp} · {self.heard_in} · until {self.until.strftime(STAMP)} · "
                f"match: {', '.join(self.terms)} · \"{self.words}\"")


# A PR as its URL, owner/repo#N, repo#N (the checkout's owner), or #N (the checkout's repo).
PR_REF = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)|(?<![\w/.-])([\w.-]*\w(?:/[\w.-]+)?)#(\d+)\b"
                    r"|(?<![\w/#])#(\d+)\b")
PR_RANGE = re.compile(r"#(\d+)(?:\s*[–-]\s*#|–)(\d+)")
# A term written like a PR, which `priority set` refuses unless it reads whole as one PR or a range.
PR_LIKE = re.compile(r"\S*#\d+(?:\s*[–-]\s*#?\d+)?|https?://\S+/pull/\S*")
PR_ONE = re.compile(r"(?:[\w.-]*\w(?:/[\w.-]+)?)?#\d+|https?://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
PR_PREFIX = re.compile(r"\Apr\s+(?=#\d+(?:\s*[–-]\s*#?\d+)?\Z)", re.I)  # `PR #41` means `#41`; `PR#41` is repo pr


def _ranges(text: str, bound: int = 20) -> str:
    """text with each range `#20–#22` or `#20–22`, up to bound apart, written out as `#20 #21 #22`."""
    return re.sub(r"(?<![\w/#])" + PR_RANGE.pattern + r"\b", lambda m: " ".join(
        f"#{n}" for n in range(int(m[1]), int(m[2]) + 1)) if 0 < int(m[2]) - int(m[1]) <= bound else m[0], text)


PR_LINK = re.compile(r"\]\(<?(https?://github\.com/[\w.-]+/[\w.-]+/pull/\d+)>?[^)]*\)")  # a Markdown link to a PR, from its `](`
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")  # a Markdown code span: a backtick run, closed by one as long


def _unlabel(text: str) -> str:
    """text with each Markdown link to a PR replaced by its URL, so a label such as
    `[#7, Their change](…/other/repo/pull/7)` names only the URL's PR, not the checkout's #7.
    The label runs back from the link's `](` to its matching `[`, as CommonMark reads it:
    brackets nest, a backslash escapes one, and one inside a code span doesn't count."""
    code = {i for span in CODE_SPAN.finditer(text) for i in range(*span.span())}
    out, at = [], 0
    for match in PR_LINK.finditer(text):
        depth, start = 0, None
        for i in range(match.start(), at - 1, -1):
            escaped = (len(text[:i]) - len(text[:i].rstrip("\\"))) % 2
            if text[i] in "[]" and not escaped and i not in code:
                depth += 1 if text[i] == "]" else -1
                if depth == 0:
                    start = i
                    break
        if start is not None:
            out += [text[at:start], match.group(1)]
            at = match.end()
    return "".join(out) + text[at:]


def _pr_refs(text: str, origin: str, refs: set[str], bare: bool = True) -> None:
    """Adds each PR the text names to refs as `owner/repo#N`: `#N` and `repo#N` resolve
    against the checkout's origin, `owner/repo`, and a range `#20–#22` names each PR in
    it (`#20–22` too, but `#20 - 22` stays one PR, since 22 may count something else). Without an origin, `#N` becomes `?#N` and `repo#N` `?/repo#N`, which the tick reports. With bare=False, a bare number always has an unknown repo. Text that opens with `none` names none."""
    if text.startswith("none"):
        return
    text = _ranges(_unlabel(text))
    owner = origin.split("/")[0] if origin else "?"
    for url_repo, url_n, repo, n, local in PR_REF.findall(text):
        repo = url_repo or (repo if not repo or "/" in repo else f"{owner}/{repo}") or (origin if bare else "") or "?"
        refs.add(f"{repo}#{url_n or n or local}")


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


def _pr_term(term: str) -> str:
    """term without a leading `PR`, refused when it is written like a PR but doesn't read whole
    as one PR or as a range of up to SPAN_MAX in order."""
    term = PR_PREFIX.sub("", term)
    if not (PR_LIKE.fullmatch(term) or not re.search(r"\s", term) and re.search(r"#\d", term)):
        return term
    span = PR_RANGE.fullmatch(term)
    if span and 0 < int(span[2]) - int(span[1]) <= SPAN_MAX or not span and PR_ONE.fullmatch(term):
        return term
    raise ProjectError(f"--match {term!r} is written like a PR but doesn't read as one: write a PR as #N, repo#N, "
                       f"owner/repo#N, or its URL, and a range as #N–#M, in order and at most {SPAN_MAX} apart")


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
    said, heard_in, until, terms, words = found[0].groups()
    terms = tuple(term.strip() for term in terms.split(","))
    if not all(terms):
        raise ProjectError(f"{path} holds an empty match term: run `priority set` or `priority clear`")
    try:
        held = Priority(datetime.fromisoformat(said), heard_in, datetime.strptime(until, STAMP), terms, words, said)
    except ValueError as error:
        raise ProjectError(f"{path} holds a date that isn't one ({error}): run `priority set` or "
                           "`priority clear`") from error
    return held if held.until > (now or datetime.now()) else None


def set_priority(root: Path, words: str, terms: list[str], heard_in: str, until: str | None = None,
                 now: datetime | None = None) -> Priority:
    now = now or datetime.now()
    words, terms = _line("words", words), [_line("match", term) for term in terms or []]
    if not terms or any("," in term or "·" in term for term in terms):
        raise ProjectError("priority set takes at least one --match TERM, each without a comma or ·")
    terms = [_pr_term(term) for term in terms]
    try:
        end = datetime.strptime(until, STAMP if " " in until else "%Y-%m-%d") if until else now + LASTS
    except ValueError:
        raise ProjectError(f"--until takes YYYY-MM-DD or YYYY-MM-DD HH:MM, not {until!r}")
    if end <= now:
        raise ProjectError("--until is already past")
    held = Priority(now, heard_in, end.replace(second=0, microsecond=0), tuple(terms), words)
    _write(root / PRIORITY_FILE, f"{PRIORITY_HEAD}\n{held.line()}\n")
    return held


def priority_note(items: list[Item], held: Priority | None, units: list[tuple[str, str, str]],
                  echoed: Callable[[], str]) -> str | None:
    """The line `queue show` adds while a priority holds: the items queued() put ahead of the
    rest and the queued units, (slug, what it is, what it waits on), it names; and, until
    echoed, Listening's Priority line, holds its time, that the coordinator echoes it once."""
    if held is None:
        return None
    first = [f"{item.id} {item.name}" + (" (waited a day under it)" if item.band == 0 and not held.takes(item) else "")
             for item in items if item.band < 2]
    named = [slug + (f" (waits on {waits})" if waits not in ("", "—", "slot") else "")
             for slug, text, waits in units if held.matches(text)]
    head = f'priority ({held.said:%m-%d %H:%M} in {held.heard_in}, until {held.until:%m-%d %H:%M}): "{held.words}"'
    if not first and not named:
        return f"{head} · names nothing here"
    head += " · first here: " + "; ".join([*([", ".join(first)] if first else []),
                                           *([f"units {' ▸ '.join(named)}"] if named else [])])
    if echoed() == held.stamp:
        return head
    return f"{head}\nNew here: echo it in one line, then run `project.py <folder> listen Priority '{held.stamp}'`, so it shows once"
