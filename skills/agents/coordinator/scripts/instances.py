#!/usr/bin/env python3
"""Picks the provider instance a coordinator task runs on, from T3 Code's own reading of each
account's usage, so no launch or send starts on an account that is out of usage.
references/usage-limits.md says when to run it.

  instances.py --home ID --listed ID=DRIVER [ID=DRIVER...] [--model [DRIVER=]MODEL ...]
               [--order ID [ID...]] [--held ID=TIME ...]

--listed names each instance orchestrator_capabilities lists with canRunChildTask: true, with
its driverKind, such as claudeAgent=claudeAgent or codex=codex, and must include the home. The
order is the home, then
--order when a standing rule gives one, else `instanceOrder` from /swarm's personal
configuration (PSTACK_CONFIG or ~/.config/pstack/config.json), then the other listed instances
of the home's driver, then the listed instances of the counterpart vendor: Codex for a Claude
home, Claude for a Codex home.

--model names the model a task would run on each driver, as claudeAgent=claude-opus-5-5; a bare
MODEL covers every driver without its own. A window named for a model family, such as
seven_day_fable, limits only a model of that family; every other window limits every model.
--held names an instance whose usage-limit notice arrived at TIME (ISO 8601): it stays held
until T3 reads that instance again after its newest such TIME.

Each instance's state comes from T3's cache of it, $T3CODE_HOME/caches/<id>.json (default
~/.t3/caches), whose usage reading T3 refreshes every few minutes while a T3 window is in use:

  out      a window that limits the model is fully used and hasn't reset; `until` is when
           the last such window resets, or null when one names no reset
  held     a --held notice is newer than T3's last reading
  free     a reading from the last 30 minutes shows every window that limits the model below
           100% used
  unknown  no usable reading from the last 30 minutes, and no dated exhaustion

Prints JSON: `pick`, the first instance in the order that is free or unknown, or null; `order`,
each instance with its state; and, when `pick` is null, `nextReset`, the earliest `until`, or an
hour from now when that comes sooner and some instance is held or out with no `until`, so a timer
rechecks. Exits 2 on a usage error."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

STALE = timedelta(minutes=30)
RECHECK = timedelta(hours=1)
COUNTERPART = {"claudeAgent": "codex", "codex": "claudeAgent"}
FAMILY_WINDOWS = ("five_hour_", "seven_day_")  # a window id that adds a family, as seven_day_fable


class UsageError(Exception):
    pass


def _time(stamp: object) -> datetime | None:
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))  # Python 3.9 reads no Z
    except (AttributeError, ValueError):
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def _limits(window: str, model: str) -> bool:
    for base in FAMILY_WINDOWS:
        if window.startswith(base):
            return window[len(base):] in model.lower()
    return True


def _reading(caches: Path, instance: str) -> tuple[datetime, list[dict]] | None:
    """The time and windows of T3's usage reading of the instance, or None when it has no usable one."""
    try:
        usage = json.loads((caches / f"{instance}.json").read_text()).get("usageLimits")
        checked, windows = _time(usage.get("checkedAt")), usage.get("windows")
    except (OSError, ValueError, AttributeError):
        return None
    usable = [w for w in windows if isinstance(w, dict) and isinstance(w.get("usedPercent"), (int, float))] \
        if isinstance(windows, list) else []
    # T3 gives an account it couldn't read, or can't read at all, no windows and an `unavailable` reason.
    if checked is None or not usable:
        return None
    return checked, usable


def state(reading: tuple[datetime, list[dict]] | None, model: str, held: datetime | None, now: datetime) -> dict:
    """The instance's state from T3's reading of it and the newest limit notice it had, if any."""
    checked, windows = reading if reading else (None, [])
    spent = [(_time(w.get("resetsAt")), w) for w in windows
             if _limits(str(w.get("id", "")), model) and w["usedPercent"] >= 100]
    spent = [(resets, w) for resets, w in spent if resets is None or resets > now]
    fresh = checked is not None and now - checked <= STALE
    if not fresh:  # an old reading still proves exhaustion until its dated reset, and nothing else
        spent = [(resets, w) for resets, w in spent if resets is not None]
    seen = {"checkedAt": checked.isoformat()} if checked else {}
    if spent:
        resets = [r for r, _ in spent]
        last = None if None in resets else max(resets)
        window = max(spent, key=lambda pair: pair[0] or now)[1]
        return {"state": "out", "until": last.isoformat() if last else None,
                "window": window.get("label") or window.get("id"), **seen}
    if held is not None and (checked is None or checked <= held):
        return {"state": "held", "since": held.isoformat(), **seen}
    return {"state": "free" if fresh else "unknown", **seen}


def order(home: str, preferred: list[str], drivers: dict[str, str]) -> list[str]:
    driver = drivers.get(home)
    rest = [i for i, d in drivers.items() if d == driver]
    counterpart = [i for i, d in drivers.items() if d == COUNTERPART.get(driver)]
    seen: list[str] = []
    for instance in [home, *preferred, *rest, *counterpart]:
        if instance in drivers and instance not in seen:
            seen.append(instance)
    return seen


def preferred_order(config: Path) -> list[str]:
    try:
        data = json.loads(config.read_text())
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        raise UsageError(f"can't read {config}: {error}")
    if not isinstance(data, dict):
        raise UsageError(f"{config} isn't a JSON object")
    found = data.get("instanceOrder", [])
    if not isinstance(found, list) or not all(isinstance(i, str) for i in found):
        raise UsageError(f"instanceOrder in {config} isn't a list of instance ids")
    return found


def pick(home: str, drivers: dict[str, str], models: dict[str, str], preferred: list[str],
         held: dict[str, datetime], caches: Path, now: datetime) -> dict:
    rows = []
    for instance in order(home, preferred, drivers):
        model = models.get(drivers[instance], models.get("", ""))
        rows.append({"instance": instance,
                     **state(_reading(caches, instance), model, held.get(instance), now)})
    chosen = next((row["instance"] for row in rows if row["state"] in ("free", "unknown")), None)
    result = {"pick": chosen, "order": rows}
    if chosen is None:
        dated = [_time(row["until"]) for row in rows if row.get("until")]
        recheck = now + RECHECK
        wake = min(dated) if len(dated) == len(rows) else min([*dated, recheck])
        result["nextReset"] = wake.isoformat()
    return result


def _pairs(values: list[str], flag: str, bare: bool = False) -> dict[str, str]:
    found = {}
    for value in values:
        key, sep, rest = value.partition("=")
        if not sep and bare:
            key, rest = "", key
        elif not sep or not key or not rest:
            raise UsageError(f"{flag} takes ID=VALUE, not {value!r}")
        found[key] = rest
    return found


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="instances.py", description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--home", required=True, help="the project's home instance")
    parser.add_argument("--listed", required=True, nargs="+", metavar="ID=DRIVER")
    parser.add_argument("--model", action="append", required=True, metavar="[DRIVER=]MODEL")
    parser.add_argument("--order", nargs="+", metavar="ID", help="a standing rule's order, in place of instanceOrder")
    parser.add_argument("--held", action="append", default=[], metavar="ID=TIME")
    args = parser.parse_args(argv)
    caches = Path(os.environ.get("T3CODE_HOME") or "~/.t3").expanduser() / "caches"
    config = Path(os.environ.get("PSTACK_CONFIG") or "~/.config/pstack/config.json").expanduser()
    try:
        drivers = _pairs(args.listed, "--listed")
        if args.home not in drivers:
            raise UsageError(f"the home {args.home} isn't among --listed, so no order starts from it")
        models = _pairs(args.model, "--model", bare=True)
        held: dict[str, datetime] = {}
        for value in args.held:
            instance, _, stamp = value.partition("=")
            moment = _time(stamp)
            if not instance or moment is None:
                raise UsageError(f"--held takes ID=TIME with an ISO 8601 TIME, not {value!r}")
            held[instance] = max(moment, held.get(instance, moment))
        preferred = args.order if args.order is not None else preferred_order(config)
    except UsageError as error:
        print(f"instances.py: {error}", file=sys.stderr)
        return 2
    print(json.dumps(pick(args.home, drivers, models, preferred, held, caches, datetime.now(timezone.utc)), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
