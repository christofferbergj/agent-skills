#!/usr/bin/env python3
"""Picks the provider instance a task runs on, from T3 Code's own reading of each
account's usage, so no launch or send starts on an account that is out of usage.
/coordinator's references/usage-limits.md and /swarm's references/t3.md say when to run it.

  instances.py [--home ID] --listed ID=DRIVER [ID=DRIVER...] --model ID=MODEL [--model ID=MODEL...]
               [--order ID [ID...]] [--held ID=TIME [--held ID=TIME...]] [--unread]

--listed names each instance a task may run on, with its driverKind, such as
claudeAgent=claudeAgent or codex=codex, and must include the home when one is given. The order is the home, then
--order when a standing rule gives one, else `instanceOrder` from /swarm's personal
configuration (PSTACK_CONFIG or ~/.config/pstack/config.json), then the other listed instances
of the home's driver, then the listed instances of the counterpart vendor: Codex for a Claude
home, Claude for a Codex home. Without --home, as for a delegate whose target names no
instance, the order is --order or `instanceOrder`, then the other listed instances in the order
--listed gives them.

--model names the model a task would run on each instance in the order, as
claude_work=claude-opus-5-5. A window T3 scopes to one model, such as seven_day_fable, limits
only that model, by T3's own rule; every other window limits every model. --held names an
instance whose usage-limit notice arrived at TIME (ISO 8601); the newest per instance counts, and
a notice older than seven days, the longest usage window, no longer does.
--unread sets T3's readings aside, for a task on another machine whose accounts T3 here
doesn't read.

Each instance's state comes from T3's cache of it, $T3CODE_HOME/caches/<id>.json (default
~/.t3/caches), whose usage reading T3 refreshes every few minutes while a T3 window is in use:

  out      a window that limits the model is fully used and hasn't reset; `until` is when
           the last such window resets, or null when one names no reset
  held     a --held notice is newer than T3's last reading; `until` is the soonest reset that
           reading names after the notice, when the account may have room again, or null
  free     a reading from the last 30 minutes shows every window that limits the model below
           100% used
  unknown  no usable reading from the last 30 minutes, and nothing above applies

Prints JSON: `pick`, the first instance in the order that is free or unknown, or null; `order`,
each instance with its state and `until`; and, when `pick` is null, `nextReset`, the earliest
`until`, or an hour from now when that comes sooner and some instance is held or has no `until`,
so a timer rechecks. Exits 2 on a usage error."""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

STALE = timedelta(minutes=30)
RECHECK = timedelta(hours=1)
NOTICE_LIFE = timedelta(days=7)  # the longest usage window, so any limit has reset by then
COUNTERPART = {"claudeAgent": "codex", "codex": "claudeAgent"}
SCOPED = "seven_day_"  # T3's prefix for a window scoped to one model, as seven_day_fable


def _time(stamp: object) -> datetime | None:
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))  # Python 3.9 reads no Z
    except (AttributeError, ValueError):
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def _limits(window: str, model: str) -> bool:
    """windowLimitsModel in t3code's apps/server/src/provider/claudeUsageLimits.ts: a scoped
    window limits a model whose token holds the scope."""
    return not window.startswith(SCOPED) or window[len(SCOPED):] in re.sub(r"[^a-z0-9]+", "_", model.lower())


Window = tuple[str, float, "datetime | None"]  # id, percent used, reset


def _reading(caches: Path, instance: str) -> tuple[datetime | None, list[Window]]:
    """The time and usable windows of T3's usage reading of the instance, or (None, []) without one."""
    try:
        usage = json.loads((caches / f"{instance}.json").read_text()).get("usageLimits")
        checked, windows = _time(usage.get("checkedAt")), usage.get("windows")
    except (OSError, ValueError, AttributeError):
        return None, []
    usable = [(str(w.get("id", "")), w["usedPercent"], _time(w.get("resetsAt"))) for w in windows
              if isinstance(w, dict) and isinstance(w.get("usedPercent"), (int, float))] \
        if isinstance(windows, list) else []
    if checked is None or not usable:
        return None, []
    # T3 marks a reading it couldn't complete `unavailable`, beside old windows or ones a limit event
    # just sent, so of those only a full window still proves anything, until its dated reset.
    if "unavailable" in usage:
        return None, [w for w in usable if w[1] >= 100]
    return checked, usable


def state(reading: tuple[datetime | None, list[Window]], model: str, held: datetime | None,
          now: datetime) -> tuple[str, datetime | None]:
    """The instance's state and `until`, from T3's reading of it and its newest limit notice."""
    checked, windows = reading
    fresh = checked is not None and now - checked <= STALE
    # An old reading still proves exhaustion until its dated reset, and nothing else.
    spent = [resets for window, used, resets in windows
             if _limits(window, model) and used >= 100 and (resets > now if resets else fresh)]
    if spent:
        return "out", None if None in spent else max(spent)
    if held is not None and (checked is None or checked <= held):
        # T3 reads an idle account only while a T3 window is open, so the hold, which no model
        # names, ends at the soonest reset after the notice; a launch that still hits the limit
        # brings a new reading.
        lifts = min((resets for _, _, resets in windows if resets and resets > held), default=None)
        if lifts is None or lifts > now:
            return "held", lifts
    return ("free" if fresh else "unknown"), None


def order(home: str | None, preferred: list[str], drivers: dict[str, str]) -> list[str]:
    if home is None:
        return list(dict.fromkeys(i for i in [*preferred, *drivers] if i in drivers))
    driver = drivers[home]
    rest = [i for i, d in drivers.items() if d == driver]
    counterpart = [i for i, d in drivers.items() if d == COUNTERPART.get(driver)]
    return list(dict.fromkeys(i for i in [home, *preferred, *rest, *counterpart] if i in drivers))


def preferred_order(config: Path) -> list[str]:
    try:
        data = json.loads(config.read_text())
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        raise ValueError(f"can't read {config}: {error}")
    if not isinstance(data, dict):
        raise ValueError(f"{config} isn't a JSON object")
    found = data.get("instanceOrder", [])
    if not isinstance(found, list) or not all(isinstance(i, str) for i in found):
        raise ValueError(f"instanceOrder in {config} isn't a list of instance ids")
    return found


def pick(sequence: list[str], models: dict[str, str], held: dict[str, datetime], caches: Path,
         now: datetime, unread: bool) -> dict:
    rows = []
    for instance in sequence:
        reading = (None, []) if unread else _reading(caches, instance)
        rows.append((instance, *state(reading, models[instance], held.get(instance), now)))
    chosen = next((instance for instance, name, _ in rows if name in ("free", "unknown")), None)
    result = {"pick": chosen, "order": [{"instance": instance, "state": name,
                                         "until": until.isoformat() if until else None}
                                        for instance, name, until in rows]}
    if chosen is None:
        recheck = now + RECHECK
        # A held account frees up as soon as T3 reads it again, so it waits no longer than a recheck.
        wakes = [until or recheck for _, _, until in rows] + [recheck for _, name, _ in rows if name == "held"]
        result["nextReset"] = min(wakes).isoformat()
    return result


def _pair(value: str) -> tuple[str, str]:
    key, sep, rest = value.partition("=")
    if not (key and sep and rest):
        raise argparse.ArgumentTypeError(f"takes ID=VALUE, not {value!r}")
    return key, rest


def _notice(value: str) -> tuple[str, datetime]:
    instance, stamp = _pair(value)
    moment = _time(stamp)
    if moment is None:
        raise argparse.ArgumentTypeError(f"takes ID=TIME with an ISO 8601 TIME, not {value!r}")
    return instance, moment


def main() -> None:
    parser = argparse.ArgumentParser(prog="instances.py", description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--home", help="the project's home instance")
    parser.add_argument("--listed", required=True, nargs="+", type=_pair, metavar="ID=DRIVER")
    parser.add_argument("--model", required=True, action="append", type=_pair, metavar="ID=MODEL")
    parser.add_argument("--order", nargs="+", metavar="ID", help="an order in place of instanceOrder: a standing rule's, or the listing's own to set a broken configuration aside")
    parser.add_argument("--held", action="append", default=[], type=_notice, metavar="ID=TIME")
    parser.add_argument("--unread", action="store_true", help="set T3's readings aside, for another machine")
    args = parser.parse_args()
    drivers, models = dict(args.listed), dict(args.model)
    if args.home is not None and args.home not in drivers:
        parser.error(f"the home {args.home} isn't among --listed, so no order starts from it")
    config = Path(os.environ.get("PSTACK_CONFIG") or "~/.config/pstack/config.json").expanduser()
    try:
        preferred = args.order if args.order is not None else preferred_order(config)
    except ValueError as error:
        parser.error(str(error))
    sequence = order(args.home, preferred, drivers)
    missing = [i for i in sequence if i not in models]
    if missing:
        parser.error(f"--model names no model for {', '.join(missing)}")
    now = datetime.now(timezone.utc)
    held: dict[str, datetime] = {}
    for instance, moment in args.held:
        if now - moment <= NOTICE_LIFE:
            held[instance] = max(moment, held.get(instance, moment))
    caches = Path(os.environ.get("T3CODE_HOME") or "~/.t3").expanduser() / "caches"
    print(json.dumps(pick(sequence, models, held, caches, now, args.unread), indent=1))


if __name__ == "__main__":
    main()
