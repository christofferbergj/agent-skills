#!/usr/bin/env python3
"""The inbox ◉ Main reads: every open Queue item of every coordinator project on this machine,
in each coordinator's order, with its card and fingerprint (references/tick.md#main).

  inbox.py ROOT show [--json]       print every open ask, and each project folder it can't read
  inbox.py ROOT register THREAD     make THREAD this machine's ◉ Main
  inbox.py ROOT sent KEY FINGERPRINT
                                    record that ◉ Main sent the coordinator the user's answer
                                    to ask KEY (`<project>#<id>`) as FINGERPRINT showed it
  inbox.py ROOT tick [--send]       print the <needs-you> message ◉ Main is due; --send sends
                                    it with `t3 thread send` and saves ROOT/main-wake.json

ROOT holds every project folder, by default ~/.local/state/coordinator. Each file here has one
writer: main.json is register's, main-sent.jsonl sent's, and main-wake.json tick's. Exits 2 on a
usage error and 1 on a file it can't read or a failed send."""
from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from project import ACTIVE, LINK, _header, _run, _warn, show_thread, this_environment
from project_queue import (QUEUE_RANK, Item, Priority, ProjectError, _since, _write, fingerprint, priority, queued,
                           read_card)

MAIN = "main.json"
SENT = "main-sent.jsonl"
WAKE = "main-wake.json"
LOST = {"failed", "interrupted", "cancelled"}  # a run that ended before it could ask the user
KEY = re.compile(r"[^/#\s]+#\d+\Z")
FINGERPRINT = re.compile(r"[0-9a-f]{12}\Z")


@dataclass(frozen=True)
class Ask:
    key: str  # `<project folder>#<id>`
    project: str
    id: int
    kind: str
    name: str
    source: str  # the From cell
    since: str
    batch: str
    card: str | None  # None for an item queued before cards
    fingerprint: str
    coordinator: str | None  # the coordinator's thread id
    coordinator_link: str | None
    sent: str | None  # when ◉ Main sent the answer to this key at this fingerprint

    def as_json(self) -> dict:
        data = asdict(self)
        data["coordinatorLink"] = data.pop("coordinator_link")
        return data


@dataclass(frozen=True)
class Inbox:
    asks: list[Ask]
    unread: list[dict]  # {project, reason} per folder it can't read


def _order(item: Item, held: Priority | None) -> tuple:
    """queued()'s order, comparable across projects under the machine's one priority."""
    if item.band == 0:
        return 0, max(_since(item), held.said), _since(item)
    return item.band, QUEUE_RANK[item.kind], _since(item)


def _sent(root: Path) -> dict[tuple[str, str], str]:
    """When each (key, fingerprint) was first sent; a line a crash cut short reads as none."""
    try:
        lines = (root / SENT).read_text().splitlines()
    except FileNotFoundError:
        return {}
    found: dict[tuple[str, str], str] = {}
    for line in lines:
        try:
            entry = json.loads(line)
            found.setdefault((entry["key"], entry["fingerprint"]), entry["at"])
        except (ValueError, KeyError, TypeError):
            continue
    return found


def collect(root: Path) -> Inbox:
    """Every open ask under root, skipping each project whose coordinator is on another machine,
    since that machine's ◉ Main shows it."""
    try:
        held = priority(root)
    except ProjectError as error:
        print(error, file=sys.stderr)
        held = None
    here, sent, ranked, unread = this_environment(), _sent(root), [], []
    for path in sorted(root.glob("*/project.md")):
        folder = path.parent
        try:
            lines = path.read_text().split("\n")
            lead = LINK.search(_header(lines, "Coordinator"))
            if lead and here and lead.group(1) != here:
                continue
            found = [(item, read_card(folder, item.id)) for item in queued(lines, held) or []]
        except (OSError, UnicodeDecodeError, ProjectError) as error:
            unread.append({"project": folder.name, "reason": str(error)})
            continue
        for item, card in found:
            key, mark = f"{folder.name}#{item.id}", fingerprint(item, card)
            ask = Ask(key, folder.name, item.id, item.kind, item.name, item.source, item.since, item.batch, card, mark,
                      lead and lead.group(2), lead and lead.group(0), sent.get((key, mark)))
            ranked.append(((*_order(item, held), folder.name, item.id), ask))
    return Inbox([ask for _, ask in sorted(ranked, key=lambda pair: pair[0])], unread)


def _age(since: str, now: datetime) -> str:
    try:
        minutes = int((now - datetime.strptime(since, "%Y-%m-%d %H:%M")).total_seconds() // 60)
    except ValueError:  # a hand-edited time
        return since
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h" if minutes < 48 * 60 else f"{minutes // 1440} d"


def _line(ask: Ask, now: datetime) -> str:
    return f"- {ask.project} · {ask.kind} · {_age(ask.since, now)} · {ask.name}"


def show(inbox: Inbox, now: datetime) -> str:
    count = len(inbox.asks)
    head = ["Nothing needs you." if not count else f"{count} need{'s' if count == 1 else ''} you"]
    return "\n".join([*head, *(_line(ask, now) + (" · answer sent" if ask.sent else "") for ask in inbox.asks),
                      *(f"can't read {entry['project']}: {entry['reason']}" for entry in inbox.unread)])


def wake(asks: list[Ask], woke: dict, main: str, thread: dict) -> tuple[list[Ask] | None, dict]:
    """The asks a <needs-you> message lists, or None when none is due, and the state to save.

    An ask is open while ◉ Main hasn't sent its answer at its current fingerprint, so a revised
    card opens it again. A message is due for an open ask Main wasn't woken for, or, once per
    run, for any open ask when Main's latest run was lost before it asked the user. Closed asks
    leave the woken set without a message."""
    if woke.get("thread") != main:  # a new ◉ Main hears of every open ask
        woke = {}
    opened = {f"{ask.key}@{ask.fingerprint}": ask for ask in asks if ask.sent is None}
    woken, healed = set(woke.get("woken", [])), woke.get("healed")
    run = thread.get("latestRunId") or thread.get("runCount")
    lost = bool(opened) and thread.get("status") in LOST and run != healed
    due = bool(opened.keys() - woken) or lost
    after = {"thread": main, "woken": sorted(opened if due else woken & opened.keys()),
             "healed": run if due and thread.get("status") in LOST else healed}
    return (list(opened.values()) if due else None), after


def message(asks: list[Ask], now: datetime, root: Path) -> str:
    read = f"{shlex.quote(str(Path(__file__).resolve()))} {shlex.quote(str(root.resolve()))} show --json"
    return "\n".join([f'<needs-you count="{len(asks)}">', *(_line(ask, now) for ask in asks), "</needs-you>",
                      f"Read the inbox with {read} and handle it with /main-session."])


def _json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise ProjectError(f"{path} can't be read ({error})") from error
    if not isinstance(data, dict):
        raise ProjectError(f"{path} holds no JSON object")
    return data


def register(root: Path, thread: str) -> None:
    if not thread or re.search(r"\s", thread):
        raise ProjectError("register takes ◉ Main's thread id, from t3_thread_list's currentThreadId")
    try:
        current = (_json(root / MAIN) or {}).get("thread")
    except ProjectError:  # a broken registration is replaced
        current = None
    if current != thread:
        root.mkdir(parents=True, exist_ok=True)
        _write(root / MAIN, json.dumps({"thread": thread}) + "\n")


def record_sent(root: Path, key: str, mark: str) -> None:
    if not KEY.match(key) or not FINGERPRINT.match(mark):
        raise ProjectError("sent takes an ask's key, `<project>#<id>`, and its 12-character fingerprint")
    if (key, mark) in _sent(root):
        return
    path = root / SENT
    before = path.read_text() if path.exists() else ""
    entry = json.dumps({"key": key, "fingerprint": mark, "at": datetime.now().astimezone().isoformat(timespec="seconds")})
    with path.open("a") as out:  # after a line a crash cut short, on a line of its own
        out.write(("\n" if before and not before.endswith("\n") else "") + entry + "\n")


def tick(root: Path, send: bool) -> int:
    """With --send, wakes ◉ Main once for what it is due, saving the state only after the send
    went out, so a failed send is retried next tick."""
    main = (_json(root / MAIN) or {}).get("thread")
    if not main:  # no ◉ Main on this machine: the feature is off
        if not send:
            print(f"no ◉ Main is registered: run `inbox.py {root} register <thread id>` from its thread")
        return 0
    thread = show_thread(main)
    if thread is None:
        _warn(f"inbox: can't read ◉ Main's thread {main}, so tick --send wakes nothing")
        if send:
            return 0
        thread = {}
    if thread.get("status") in ACTIVE or thread.get("pendingRequestCount"):
        if not send:
            print("◉ Main's turn is under way, so nothing is sent until it ends")
        return 0
    inbox, now = collect(root), datetime.now()
    for entry in inbox.unread:
        _warn(f"inbox: can't read {entry['project']}: {entry['reason']}")
    try:
        woke = _json(root / WAKE) or {}
    except ProjectError:  # Main hears of every open ask again
        woke = {}
    listed, after = wake(inbox.asks, woke, main, thread)
    if not send:
        print(message(listed, now, root) if listed else "nothing to send")
        return 0
    if listed:
        code, out = _run(["t3", "thread", "send", main, "-"], stdin=message(listed, now, root))
        if code:
            raise ProjectError(f"t3 thread send to ◉ Main failed: {out.strip()[:300]}")
    if after != woke:
        _write(root / WAKE, json.dumps(after, indent=1) + "\n")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="inbox.py", description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show", allow_abbrev=False).add_argument("--json", action="store_true")
    commands.add_parser("register", allow_abbrev=False).add_argument("thread")
    sending = commands.add_parser("sent", allow_abbrev=False)
    sending.add_argument("key")
    sending.add_argument("fingerprint")
    commands.add_parser("tick", allow_abbrev=False).add_argument("--send", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "show":
            inbox = collect(args.root)
            print(json.dumps({"asks": [ask.as_json() for ask in inbox.asks], "unread": inbox.unread}, ensure_ascii=False,
                             indent=1) if args.json else show(inbox, datetime.now()))
        elif args.command == "register":
            register(args.root, args.thread)
        elif args.command == "sent":
            record_sent(args.root, args.key, args.fingerprint)
        else:
            return tick(args.root, args.send)
    except ProjectError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
