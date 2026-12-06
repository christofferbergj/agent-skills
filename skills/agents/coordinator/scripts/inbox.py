#!/usr/bin/env python3
"""The inbox ◉ Main reads: every open Queue item of every coordinator project on this machine,
in each coordinator's order, with its card and fingerprint (references/tick.md#main).

  inbox.py ROOT show [--json] [--put-off] [--skip KEY[@FINGERPRINT]...] [--first KEY...]
                                    print every ask, the keys of the open ones the next question
                                    shows as `next`, or of the put-off ones with --put-off, leaving
                                    out each skipped KEY, or only the version FINGERPRINT names,
                                    and a skipped layer's whole stack, and taking the card of the
                                    first KEY given with --first that is still open or put off
                                    before the queue's order, each project's coordinator, and each
                                    project folder it can't read
  inbox.py ROOT register THREAD     make THREAD this machine's ◉ Main
  inbox.py ROOT sent KEY FINGERPRINT
                                    record that ◉ Main sent the coordinator the user's answer
                                    to ask KEY (`<project>#<id>`) as FINGERPRINT showed it
  inbox.py ROOT defer KEY FINGERPRINT
                                    record that the user put ask KEY off as FINGERPRINT showed
                                    it, so it is no longer open and wakes nothing until it changes
  inbox.py ROOT request-id KEY@FINGERPRINT...
                                    print the clientRequestId for one message answering these asks,
                                    in its order, the same on every resend
  inbox.py ROOT forward-id PROJECT ITEM
                                    print the clientRequestId for the message passing the user's
                                    words in Main's thread item ITEM to PROJECT's coordinator
  inbox.py ROOT tick [--send]       print the <needs-you> message ◉ Main is due, and a warning while
                                    the tick timer is stale; --send sends it with `t3 thread send`
                                    and saves ROOT/main-wake.json

ROOT is the folder that holds every project folder, ~/.local/state/coordinator. Each file here has one
writer: main.json is register's, main-picks.jsonl sent's and defer's, and main-wake.json
tick's. Exits 2 on a usage error and 1 on a file it can't read or a failed send."""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import re
import shlex
import sys
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

from project import (ACTIVE, LINK, STALE_TIMER, _header, _held, _warn, elsewhere, send_thread, show_thread,
                     this_environment, timer_stale)
from project_queue import (FINGERPRINT, STAMP, Item, ProjectError, _since, _write, card, fingerprint, queued,
                           rank, read_card)

MAIN = "main.json"
PICKS = "main-picks.jsonl"  # what became of each ask's version: its answer sent, or put off
WAKE = "main-wake.json"
UNFINISHED_RUN = {"failed", "interrupted", "cancelled"}
KEY = re.compile(r"[^/\n]+#\d+\Z")  # a project folder's name, which may hold spaces or #, then the item's id


@dataclass(frozen=True)
class Ask:
    key: str
    project: str
    item: Item
    card: str | None
    fingerprint: str
    coordinator: str  # the coordinator's thread id, which t3_thread_send takes
    coordinator_link: str
    sent: str | None  # when ◉ Main sent the coordinator the user's answer to this version
    deferred: str | None  # when the user put this version off

    @property
    def open(self) -> bool:
        return self.sent is None and self.deferred is None

    def as_json(self) -> dict:
        fields = {name: value for name, value in asdict(self.item).items() if name != "band"}
        return {"key": self.key, "project": self.project, **fields, "card": self.card,
                "fingerprint": self.fingerprint, "coordinator": self.coordinator,
                "coordinatorLink": self.coordinator_link, "sent": self.sent, "deferred": self.deferred}


@dataclass(frozen=True)
class Unread:
    project: str
    reason: str


@dataclass(frozen=True)
class Inbox:
    asks: list[Ask]
    unread: list[Unread]
    next: list[str]  # the keys of the open asks the top one's coordinator puts on its card
    coordinators: list[dict[str, str]]  # every project read here, with its coordinator, asks or none


def _picks(path: Path) -> tuple[str, dict[tuple[str, str], tuple[str, str]]]:
    """The log's text, and the latest outcome, `sent` or `deferred`, of each (key, fingerprint)
    with its time, so what Main did last wins."""
    try:
        text = path.read_text()
    except FileNotFoundError:
        return "", {}
    found: dict[tuple[str, str], tuple[str, str]] = {}
    for line in text.splitlines():
        try:
            entry = json.loads(line)
            if entry["outcome"] in ("sent", "deferred"):
                found[(entry["key"], entry["fingerprint"])] = (entry["outcome"], entry["at"])
        except (ValueError, KeyError, TypeError):
            continue
    return text, found


def _answered(key: str, fp: str) -> None:
    if not KEY.match(key) or not FINGERPRINT.match(fp):
        raise ProjectError(f"{key!r} {fp!r} isn't an ask's key, `<project>#<id>`, and its 12-character fingerprint")


def record(path: Path, key: str, fp: str, outcome: str) -> None:
    """Appends `outcome` for ask `key` at fingerprint `fp` to the log at `path`, on a line of its
    own, unless it is already that version's latest."""
    _answered(key, fp)
    before, found = _picks(path)
    if found.get((key, fp), ("",))[0] == outcome:
        return
    at = datetime.now().astimezone().isoformat(timespec="seconds")
    with path.open("a") as out:
        out.write(("\n" if before and not before.endswith("\n") else "")
                  + json.dumps({"key": key, "fingerprint": fp, "outcome": outcome, "at": at}) + "\n")


def request_id(answered: list[str]) -> str:
    """One message's clientRequestId from its asks, `<key>@<fingerprint>` in its order: fixed in
    length, the same on a resend, and new when any card or the set of asks changes."""
    for token in answered:
        _answered(*(token.rsplit("@", 1) if "@" in token else (token, "")))
    return "main-answer:" + hashlib.sha256("\n".join(answered).encode()).hexdigest()[:32]


def forward_id(project: str, item: str) -> str:
    """The clientRequestId of the message passing the user's words in Main's thread item `item` to
    `project`'s coordinator: fixed in length, the same on a resend, and new for each item."""
    if not (project and item):
        raise ProjectError("forward-id takes a project and a thread item's id")
    return "main-forward:" + hashlib.sha256(f"{project}\n{item}".encode()).hexdigest()[:32]


def collect(root: Path, skip: frozenset[str] = frozenset(), put_off: bool = False,
            first: tuple[str, ...] = ()) -> Inbox:
    """Every project's asks in its own order, merged by comparing each project's next ask, so the
    top open ask is always the first open one of its coordinator's queue. `next` takes the open
    asks, or the put-off ones with `put_off`, passing over the keys in `skip`, such as asks
    whose send failed this turn, and each `<key>@<fingerprint>` there while its card is unchanged, and shows the card of the first key in `first` still open or put
    off, such as an ask the user's words answer, before the top one's."""
    held, here, (_, picks) = _held(root), this_environment(), _picks(root / PICKS)
    queues, unread, coordinators = [], [], []
    for path in sorted(root.glob("*/project.md")):
        folder = path.parent
        try:
            lines = path.read_text().split("\n")
            lead = LINK.search(_header(lines, "Coordinator"))
            if elsewhere(lead, here):
                continue
            if not lead:
                raise ProjectError("its Coordinator line holds no thread link, so no answer could reach it")
            found = [(item, read_card(folder, item.id)) for item in queued(lines, held) or []]
        except (OSError, UnicodeDecodeError, ProjectError) as error:
            unread.append(Unread(folder.name, str(error)))
            continue
        coordinators.append({"project": folder.name, "coordinator": lead["thread"], "coordinatorLink": lead.group(0)})
        queue = []
        for item, text in found:
            key, fp = f"{folder.name}#{item.id}", fingerprint(item, text)
            outcome, at = picks.get((key, fp), ("", None))
            queue.append(Ask(key=key, project=folder.name, item=item, card=text, fingerprint=fp,
                             coordinator=lead["thread"], coordinator_link=lead.group(0),
                             sent=at if outcome == "sent" else None, deferred=at if outcome == "deferred" else None))
        # a stack is one ship gate: a layer that changed after its answer went out reopens the rest
        reopened = {ask.item.batch for ask in queue if ask.open and ask.item.batch.startswith("merge:")}
        queues.append([replace(ask, sent=None, deferred=None) if ask.item.batch in reopened else ask for ask in queue])
    asks = list(heapq.merge(*queues, key=lambda ask: (*rank(ask.item, held), _since(ask.item), ask.project)))
    def skipped(ask: Ask) -> bool:  # a KEY skips the ask, a KEY@FINGERPRINT only that version of it
        return ask.key in skip or f"{ask.key}@{ask.fingerprint}" in skip
    # a skipped stack layer holds back its whole stack, which goes or waits whole
    held_back = {(ask.project, ask.item.batch) for ask in asks if skipped(ask) and ask.item.batch.startswith("merge:")}
    def waits(ask: Ask, deferred: bool) -> bool:
        return ((ask.deferred is not None if deferred else ask.open) and not skipped(ask)
                and (ask.project, ask.item.batch) not in held_back)
    waiting = [ask for ask in asks if waits(ask, put_off)]
    # a handed ask comes first, open or put off, with the card of the asks in its state
    lead = next((ask for key in first for ask in asks if ask.key == key and (waits(ask, False) or waits(ask, True))),
                waiting[0] if waiting else None)
    if not lead:
        return Inbox(asks, unread, [], coordinators)
    mine = [ask.item for ask in asks if ask.project == lead.project and waits(ask, lead.deferred is not None)]
    shows = card([lead.item, *(item for item in mine if item != lead.item)])
    if lead.item.batch.startswith("merge:"):  # a stack is one question, its layers in queue order
        layers = {item.id for item in shows}
        shows = [item for item in mine if item.id in layers]
    return Inbox(asks, unread, [f"{lead.project}#{item.id}" for item in shows], coordinators)


def _age(since: str, now: datetime) -> str:
    try:
        minutes = int((now - datetime.strptime(since, STAMP)).total_seconds() // 60)
    except ValueError:
        return since
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h" if minutes < 48 * 60 else f"{minutes // 1440} d"


def _ask_line(ask: Ask, now: datetime) -> str:
    return f"- {ask.project} · {ask.item.kind} · {_age(ask.item.since, now)} · {ask.item.name}"


def show(inbox: Inbox, now: datetime) -> str:
    count = sum(ask.open for ask in inbox.asks)
    head = "Nothing needs you." if not count else f"{count} need{'s' if count == 1 else ''} you"
    notes = [" · answer sent" if ask.sent else " · put off" if ask.deferred else "" for ask in inbox.asks]
    return "\n".join([head, *(_ask_line(ask, now) + note for ask, note in zip(inbox.asks, notes)),
                      *(f"can't read {entry.project}: {entry.reason}" for entry in inbox.unread)])


def wake(inbox: Inbox, woke: dict, main: str, thread: dict) -> tuple[list[Ask] | None, dict]:
    """The asks to wake Main with, or None, and the state to save. An open ask Main wasn't woken
    for wakes it, and so does a run of Main's that failed with asks open, once: the run that wake
    starts is recorded, so a Main whose every run fails, as on a usage limit, isn't woken again
    until a later run fails. Afterwards every open ask counts as woken, and an unreadable project's
    asks keep their state, so they don't wake Main again once it can be read."""
    same_main = woke if woke.get("thread") == main else {}
    opened = {f"{ask.key}@{ask.fingerprint}": ask for ask in inbox.asks if ask.open}
    woken, retry = set(same_main.get("woken", [])), same_main.get("retryRun")
    run, unfinished = thread.get("runCount"), thread.get("status") in UNFINISHED_RUN
    lost = bool(opened) and unfinished and isinstance(run, int) and run > (retry if isinstance(retry, int) else -1)
    due = bool(opened.keys() - woken) or lost
    if lost:
        retry = run + 1
    unread = {entry.project for entry in inbox.unread}
    kept = {mark for mark in woken if mark.rsplit("#", 1)[0] in unread}
    return (list(opened.values()) if due else None), {"thread": main, "woken": sorted(opened.keys() | kept),
                                                      "retryRun": retry}


def message(asks: list[Ask], now: datetime, root: Path) -> str:
    read = f"{shlex.quote(str(Path(__file__).resolve()))} {shlex.quote(str(root.resolve()))} show --json"
    return "\n".join([f'<needs-you count="{len(asks)}">', *(_ask_line(ask, now) for ask in asks), "</needs-you>",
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


def _main_thread(root: Path) -> str | None:
    return (_json(root / MAIN) or {}).get("thread")


def register(root: Path, thread: str) -> None:
    if not thread or re.search(r"\s", thread):
        raise ProjectError("register takes ◉ Main's thread id, from t3_thread_list's currentThreadId")
    try:
        current = _main_thread(root)
    except ProjectError:
        current = None
    if current != thread:
        root.mkdir(parents=True, exist_ok=True)
        _write(root / MAIN, json.dumps({"thread": thread}) + "\n")


def tick(root: Path, send: bool) -> int:
    if not send and timer_stale(root):
        print(STALE_TIMER)
    main = _main_thread(root)
    if not main:
        if not send:
            print(f"no ◉ Main is registered: run `inbox.py {root} register <thread id>` from its thread")
        return 0
    inbox, now, thread = collect(root), datetime.now(), {}
    for entry in inbox.unread:
        _warn(f"inbox: can't read {entry.project}: {entry.reason}")
    if any(ask.open for ask in inbox.asks):  # with nothing open, Main's state changes nothing
        thread = show_thread(main)
        if thread is None:
            _warn(f"inbox: can't read ◉ Main's thread {main}, so tick --send wakes nothing")
            if send:
                return 0
            thread = {}
        # Unlike a coordinator, which waits on its workers, Main waits only on the user's answer
        # to its question, after which it reads the inbox again.
        if thread.get("status") in ACTIVE:
            if send:
                return 0
            print("◉ Main's turn is under way or holds a question, so nothing is sent until it ends")
    try:
        woke = _json(root / WAKE) or {}
    except ProjectError:
        woke = {}
    listed, after = wake(inbox, woke, main, thread)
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
    showing = commands.add_parser("show", allow_abbrev=False)
    showing.add_argument("--json", action="store_true")
    showing.add_argument("--skip", action="extend", nargs="+", default=[], metavar="KEY[@FINGERPRINT]")
    showing.add_argument("--put-off", action="store_true")
    showing.add_argument("--first", action="extend", nargs="+", default=[], metavar="KEY")
    commands.add_parser("register", allow_abbrev=False).add_argument("thread")
    for name in ("sent", "defer"):
        logging = commands.add_parser(name, allow_abbrev=False)
        logging.add_argument("key")
        logging.add_argument("fingerprint")
    commands.add_parser("request-id", allow_abbrev=False).add_argument("answered", nargs="+",
                                                                        metavar="KEY@FINGERPRINT")
    forwarding = commands.add_parser("forward-id", allow_abbrev=False)
    forwarding.add_argument("project")
    forwarding.add_argument("item")
    commands.add_parser("tick", allow_abbrev=False).add_argument("--send", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "show":
            inbox = collect(args.root, frozenset(args.skip), args.put_off, tuple(args.first))
            print(json.dumps({"asks": [ask.as_json() for ask in inbox.asks], "next": inbox.next,
                              "coordinators": inbox.coordinators,
                              "unread": [asdict(entry) for entry in inbox.unread]}, ensure_ascii=False, indent=1)
                  if args.json else show(inbox, datetime.now()))
        elif args.command == "register":
            register(args.root, args.thread)
        elif args.command in ("sent", "defer"):
            record(args.root / PICKS, args.key, args.fingerprint, "sent" if args.command == "sent" else "deferred")
        elif args.command == "request-id":
            print(request_id(args.answered))
        elif args.command == "forward-id":
            print(forward_id(args.project, args.item))
        else:
            return tick(args.root, args.send)
    except ProjectError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
