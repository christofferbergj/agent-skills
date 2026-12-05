#!/usr/bin/env python3
"""The inbox ◉ Main reads: every open Queue item of every coordinator project on this machine,
in each coordinator's order, with its card and fingerprint (references/tick.md#main).

  inbox.py ROOT show [--json]       print every open ask, the keys of those the next question shows
                                    as `next`, and each project folder it can't read
  inbox.py ROOT register THREAD     make THREAD this machine's ◉ Main
  inbox.py ROOT sent KEY FINGERPRINT
                                    record that ◉ Main sent the coordinator the user's answer
                                    to ask KEY (`<project>#<id>`) as FINGERPRINT showed it
  inbox.py ROOT tick [--send]       print the <needs-you> message ◉ Main is due, and a warning while
                                    the tick timer is stale; --send sends it with `t3 thread send`
                                    and saves ROOT/main-wake.json

ROOT is the folder that holds every project folder, ~/.local/state/coordinator. Each file here has one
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

from project import (ACTIVE, LINK, STALE_TIMER, _header, _held, _warn, elsewhere, send_thread, show_thread,
                     this_environment, timer_stale)
from project_queue import (FINGERPRINT, STAMP, ProjectError, _since, _write, card, fingerprint, queued, rank,
                           read_card)

MAIN = "main.json"
SENT = "main-sent.jsonl"
WAKE = "main-wake.json"
UNFINISHED_RUN = {"failed", "interrupted", "cancelled"}
KEY = re.compile(r"[^/#\s]+#\d+\Z")


@dataclass(frozen=True)
class Ask:
    key: str
    project: str
    id: int
    kind: str
    name: str
    source: str
    since: str
    batch: str
    card: str | None
    fingerprint: str
    coordinator: str | None
    coordinator_link: str | None
    sent: str | None

    def as_json(self) -> dict:
        data = asdict(self)
        data["coordinatorLink"] = data.pop("coordinator_link")
        return data


@dataclass(frozen=True)
class Unread:
    project: str
    reason: str


@dataclass(frozen=True)
class Inbox:
    asks: list[Ask]
    unread: list[Unread]
    next: list[str]  # the keys of the open asks the top one's coordinator puts on its card


def _answers(root: Path) -> tuple[str, dict[tuple[str, str], str]]:
    """main-sent.jsonl's text, and when each (key, fingerprint) it records was first sent."""
    try:
        text = (root / SENT).read_text()
    except FileNotFoundError:
        return "", {}
    found: dict[tuple[str, str], str] = {}
    for line in text.splitlines():
        try:
            entry = json.loads(line)
            found.setdefault((entry["key"], entry["fingerprint"]), entry["at"])
        except (ValueError, KeyError, TypeError):
            continue
    return text, found


def collect(root: Path) -> Inbox:
    held, here, (_, sent) = _held(root), this_environment(), _answers(root)
    ranked, unread, still_open = [], [], {}
    for path in sorted(root.glob("*/project.md")):
        folder = path.parent
        try:
            lines = path.read_text().split("\n")
            lead = LINK.search(_header(lines, "Coordinator"))
            if elsewhere(lead, here):
                continue
            found = [(item, read_card(folder, item.id)) for item in queued(lines, held) or []]
        except (OSError, UnicodeDecodeError, ProjectError) as error:
            unread.append(Unread(folder.name, str(error)))
            continue
        for item, text in found:
            key, mark = f"{folder.name}#{item.id}", fingerprint(item, text)
            ask = Ask(key, folder.name, item.id, item.kind, item.name, item.source, item.since, item.batch, text, mark,
                      lead and lead["thread"], lead and lead.group(0), sent.get((key, mark)))
            ranked.append(((*rank(item, held), _since(item), folder.name, item.id), ask))
            if ask.sent is None:
                still_open.setdefault(folder.name, []).append(item)
    asks = [ask for _, ask in sorted(ranked, key=lambda pair: pair[0])]
    top = next((ask.project for ask in asks if ask.sent is None), None)
    return Inbox(asks, unread, [f"{top}#{item.id}" for item in card(still_open[top])] if top else [])


def _age(since: str, now: datetime) -> str:
    try:
        minutes = int((now - datetime.strptime(since, STAMP)).total_seconds() // 60)
    except ValueError:
        return since
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h" if minutes < 48 * 60 else f"{minutes // 1440} d"


def _line(ask: Ask, now: datetime) -> str:
    return f"- {ask.project} · {ask.kind} · {_age(ask.since, now)} · {ask.name}"


def show(inbox: Inbox, now: datetime) -> str:
    count = len(inbox.asks)
    head = "Nothing needs you." if not count else f"{count} need{'s' if count == 1 else ''} you"
    return "\n".join([head, *(_line(ask, now) + (" · answer sent" if ask.sent else "") for ask in inbox.asks),
                      *(f"can't read {entry.project}: {entry.reason}" for entry in inbox.unread)])


def wake(asks: list[Ask], woke: dict, main: str, thread: dict) -> tuple[list[Ask] | None, dict]:
    """The asks to wake Main with, or None, and the state to save. Every open ask counts as woken
    afterwards: one Main was woken for, or one that opened while Main held a question, since Main
    reads the inbox again when the user answers."""
    same_main = woke if woke.get("thread") == main else {}
    opened = {f"{ask.key}@{ask.fingerprint}": ask for ask in asks if ask.sent is None}
    healed, due = same_main.get("healed"), False
    if not thread.get("pendingRequestCount"):
        run, unfinished = thread.get("runCount"), thread.get("status") in UNFINISHED_RUN
        due = bool(opened.keys() - set(same_main.get("woken", []))) or (bool(opened) and unfinished and run != healed)
        if due and unfinished:
            healed = run
    return (list(opened.values()) if due else None), {"thread": main, "woken": sorted(opened), "healed": healed}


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
    except ProjectError:
        current = None
    if current != thread:
        root.mkdir(parents=True, exist_ok=True)
        _write(root / MAIN, json.dumps({"thread": thread}) + "\n")


def record_sent(root: Path, key: str, mark: str) -> None:
    if not KEY.match(key) or not FINGERPRINT.match(mark):
        raise ProjectError("sent takes an ask's key, `<project>#<id>`, and its 12-character fingerprint")
    before, sent = _answers(root)
    if (key, mark) in sent:
        return
    entry = json.dumps({"key": key, "fingerprint": mark, "at": datetime.now().astimezone().isoformat(timespec="seconds")})
    on_new_line = not before or before.endswith("\n")
    with (root / SENT).open("a") as out:
        out.write(("" if on_new_line else "\n") + entry + "\n")


def tick(root: Path, send: bool) -> int:
    if not send and timer_stale(root):
        print(STALE_TIMER)
    main = (_json(root / MAIN) or {}).get("thread")
    if not main:
        if not send:
            print(f"no ◉ Main is registered: run `inbox.py {root} register <thread id>` from its thread")
        return 0
    inbox, now, thread = collect(root), datetime.now(), {}
    for entry in inbox.unread:
        _warn(f"inbox: can't read {entry.project}: {entry.reason}")
    if any(ask.sent is None for ask in inbox.asks):  # with nothing open, Main's state changes nothing
        thread = show_thread(main)
        if thread is None:
            _warn(f"inbox: can't read ◉ Main's thread {main}, so tick --send wakes nothing")
            if send:
                return 0
            thread = {}
        if thread.get("status") in ACTIVE and not thread.get("pendingRequestCount"):
            if not send:
                print("◉ Main's turn is under way, so nothing is sent until it ends")
            return 0
    try:
        woke = _json(root / WAKE) or {}
    except ProjectError:
        woke = {}
    listed, after = wake(inbox.asks, woke, main, thread)
    if not send:
        print(message(listed, now, root) if listed else "nothing to send")
        return 0
    if listed:
        send_thread(main, message(listed, now, root))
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
            print(json.dumps({"asks": [ask.as_json() for ask in inbox.asks], "next": inbox.next,
                              "unread": [asdict(entry) for entry in inbox.unread]}, ensure_ascii=False, indent=1)
                  if args.json else show(inbox, datetime.now()))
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
