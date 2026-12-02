/**
 * One scan of one organisation: read the assistant thread and every source, gather what changed,
 * and carry out each step the wake policy names until one ends the scan. `references/scan.md`
 * describes the files and the failure rules this follows.
 *
 * Everything that decides a send (the batches, the gathered changes, and what today already sent)
 * lives in pending.json, written before snapshot.json: a crash between the two writes only makes
 * the next scan read the same events again, and their ids keep them from joining twice.
 */
import { join } from "node:path";

import { gate } from "./triage.ts";
import { SourceError } from "./calls.ts";
import {
  type Change,
  type ChangeFields,
  type ChangeKind,
  change as makeChange,
  gather,
  muted,
  standing,
  tier,
} from "./changes.ts";
import { EMPTY_LEDGER, type Ledger, ledgerParser } from "./ledger.ts";
import {
  EMPTY_PENDING,
  type Pending,
  type SentBatch,
  finishTry,
  forgetOld,
  freezeInline,
  freezeSent,
  known,
  pendingParser,
  startTry,
  unfreeze,
} from "./pending.ts";
import { type Ending, type Mode, type Thread, apply, holds, names, nextStep } from "./policy.ts";
import { type Profile, isScoped, loadProfile, scopeKey } from "./profile.ts";
import {
  EMPTY_SNAPSHOT,
  type Health,
  type Snapshot,
  THREAD,
  healthLine,
  snapshotParser,
} from "./snapshot.ts";
import { type Context, type Fresh, newAllowance, scanSource } from "./sources/index.ts";
import { readThread, sendWake } from "./sources/t3.ts";
import { FileError, readJson, stateDir, withLock, writeJson, writeText } from "./store.ts";
import { type Local, iso, local, localIso } from "./time.ts";

export type ScanOptions = {
  mode: Mode;
  /** With `--since`, how far back a source with no snapshot yet counts changes, in milliseconds. */
  since: number | null;
};

const say = (line: string) => process.stderr.write(`org-assistant: ${line}\n`);

/** Scans one organisation; returns 1 when the unit should fail, else 0. */
export function scanOrg(org: string, now: Date, options: ScanOptions): number {
  try {
    const profile = loadProfile(org);
    const folder = stateDir(org);
    const scan = { org, profile, folder, now, ...options };
    // A dry run reads only, so it takes no lock and creates no folder.
    if (options.mode === "dry") return runScan(scan);
    const done = withLock(join(folder, ".lock"), () => runScan(scan));
    if (done !== "busy") return done;
    say(`${org}: another scan holds the lock; skipping this one`);
    return 0;
  } catch (error) {
    if (!(error instanceof FileError)) throw error;
    say(error.message);
    return 1;
  }
}

/** A failure recorded in a source's health entry; returns how many scans in a row it has failed. */
function failHealth(health: Record<string, Health>, name: string, error: SourceError): number {
  const old = health[name];
  const failures = (old?.ok === false ? old.failures : 0) + 1;
  health[name] = {
    ok: false,
    at: old?.at ?? null,
    failures,
    error: error.auth ? "auth" : "failed",
    message: error.message,
  };
  return failures;
}

/** Where an unexpected error was thrown, by its first stack frame: a file and line, never text. */
function where(cause: unknown): string {
  const frame = cause instanceof Error ? cause.stack?.match(/^\s+at .*:\d+:\d+\)?$/m) : null;
  return frame ? `, ${frame[0].trim()}` : "";
}

function counts(items: Change[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const item of items) out[item.kind] = (out[item.kind] ?? 0) + 1;
  return out;
}

/**
 * The message that wakes the assistant thread: the batch's id, why now, and its refs, never text.
 */
export function wakeMessage(
  org: string,
  batch: SentBatch,
  snapshot: Snapshot,
  zone: string,
): string {
  const named = batch.items.filter((item) => tier(item) !== "pulse");
  const pulse = counts(batch.items.filter((item) => tier(item) === "pulse"));
  const parts = named.slice(0, 12).map((item) => `${item.kind} ${item.ref}`);
  if (named.length > 12) parts.push(`${named.length - 12} more`);
  for (const [kind, count] of Object.entries(pulse).sort(([a], [b]) => (a < b ? -1 : 1))) {
    parts.push(`${count} ${kind}`);
  }
  const refs = parts.length > 0 ? `: ${parts.join(", ")}` : "";
  return (
    `<org-assistant org="${org}" batch="${batch.id}" kind="${batch.kind}" try="${batch.tries.length + 1}">\n` +
    `Use /org-assistant: post batch ${batch.id}, which \`node scripts/assistant.ts batch ${org} ${batch.id}\` prints, then mark it delivered.\n` +
    `Why now: ${batch.reason}. ${batch.items.length} items${refs}.\n` +
    `Health: ${healthLine(snapshot, zone)}\n</org-assistant>\n`
  );
}

/** What one scan knows from the start and doesn't change. */
type Scan = {
  org: string;
  profile: Profile;
  now: Date;
  at: Local;
  /**
   * The organisation's first scan, which records a baseline; `--since` stands in for a snapshot.
   */
  first: boolean;
  since: number | null;
  ledger: Ledger;
};

/** What a scan changes as it goes, and the lines that will fail its unit. */
type State = { snapshot: Snapshot; pending: Pending; failed: string[] };

/** The assistant thread; one that can't be read counts as a failing source. */
function readAssistant(scan: Scan, state: State): { thread: Thread; state: State } {
  const id = scan.profile.thread;
  if (id === null) return { thread: { kind: "absent" }, state };
  const thread = readThread(id);
  const health = { ...state.snapshot.health };
  const failed = [...state.failed];
  if (thread.kind === "unreadable") {
    const failures = failHealth(health, THREAD, new SourceError("t3 thread show: failed"));
    say(`${scan.org}: can't read the assistant thread`);
    if (failures >= scan.profile.schedule.source_failures) {
      failed.push(`the assistant thread was unreadable ${failures} scans in a row`);
    }
  } else {
    delete health[THREAD];
  }
  return { thread, state: { ...state, snapshot: { ...state.snapshot, health }, failed } };
}

/**
 * Every source's changes, gathered, and those of them that are new: not muted, and neither gathered
 * already nor delivered or frozen, since a source reports a standing change again while it holds,
 * such as a DM still unanswered. A source with no section yet counts from the earliest start it was
 * given, its first attempt or the start `--since` named, kept until it succeeds: one whose sign-in
 * failed from the start still reports what happened meanwhile.
 */
function readSources(scan: Scan, state: State): { found: Change[]; state: State } {
  const { org, profile, now, ledger } = scan;
  const { snapshot } = state;
  const sources = { ...snapshot.sources };
  const health = { ...snapshot.health };
  const starts = { ...snapshot.starts };
  const failed = [...state.failed];
  const stillCurrent = new Map<string, (item: Change) => boolean>();
  const checkFrozen = new Set<string>();
  const unreadable = new Set<string>();
  const found: Change[] = [];
  const allowance = newAllowance();
  // Scoped channels share the Slack allowance. Rotate the first channel so a busy project
  // cannot consume it before another project is ever read.
  const slack = profile.sources.filter((s) => s.kind === "slack");
  const rotate = slack.length > 1 && slack.some((s) => s.scope);
  const first = Math.max(
    0,
    slack.findIndex((s) => s.name === snapshot.next_slack),
  );
  const order = [...slack.slice(first), ...slack.slice(0, first)];
  let channelIndex = 0;
  const orderedSources = rotate
    ? profile.sources.map((s) => (s.kind === "slack" ? order[channelIndex++]! : s))
    : profile.sources;
  for (const source of orderedSources) {
    const { name } = source;
    const prev = sources[name];
    const scoped = (source.kind === "linear" || source.kind === "slack") && source.scope;
    // For a new scoped feed absence of a start means a quiet baseline, even after a failure.
    // Save an explicit lookback until the first complete read consumes it.
    if (prev === undefined && (!scoped || (!scan.first && scan.since !== null))) {
      const asked = now.getTime() - (scan.since ?? 0);
      const kept = starts[name];
      starts[name] = new Date(
        kept === undefined ? asked : Math.min(asked, Date.parse(kept)),
      ).toISOString();
    }
    const start = starts[name];
    const fresh: Fresh =
      scan.first || start === undefined
        ? { kind: "baseline" }
        : { kind: "since", since: new Date(start) };
    const context: Context = {
      now,
      zone: profile.timezone,
      schedule: profile.schedule,
      notificationMode: profile.notifications?.mode,
      seen: state.pending.seen,
      ledger,
      thread: profile.thread,
      allowance,
      change: <K extends ChangeKind>(kind: K, fields: ChangeFields<K>) =>
        makeChange(
          name,
          kind,
          scoped ? { ...fields, key: JSON.stringify([name, fields.key || fields.at]) } : fields,
        ),
    };
    // Whether a change the source gathered earlier is still true. A standing one is while the source
    // reports it again, so a read that failed vouches for none, and the next good one gathers those
    // still true again. Keep the failed source's last complete section.
    const verifyMembership = isScoped(source);
    if (verifyMembership) checkFrozen.add(name);
    let vouched = (item: Change) => !standing(item);
    try {
      const result = scanSource(source, { prev, fresh, ctx: context });
      sources[name] = result.section;
      delete starts[name];
      const { still, note } = result;
      health[name] = { ok: true, at: iso(now), ...(note === undefined ? {} : { note }) };
      const reported = new Set(result.changes.map(({ id }) => id));
      vouched = (item) => (standing(item) ? reported.has(item.id) : (still?.(item) ?? true));
      found.push(...result.changes);
    } catch (error) {
      if (!(error instanceof SourceError)) throw error;
      if (verifyMembership) unreadable.add(name);
      const failures = failHealth(health, name, error);
      say(`${org}: ${name}: ${error.message}${where(error.cause)}`);
      if (failures >= profile.schedule.source_failures) {
        failed.push(`${name} failed ${failures} scans in a row`);
      }
    }
    stillCurrent.set(name, vouched);
  }
  const kept = new Set([...profile.sources.map((source) => source.name), THREAD]);
  const live = (item: Change) => !muted(item, ledger.mutes, now);
  const current = (item: Change) => stillCurrent.get(item.source)?.(item) ?? false;
  let pending = state.pending;
  // Retire the entire ID: a queued wake can quote its original items even after a later scan.
  for (const slot of ["sent", "inline"] as const) {
    const batch = pending[slot];
    if (
      batch?.items.some(
        (item) =>
          !kept.has(item.source) ||
          (checkFrozen.has(item.source) && (unreadable.has(item.source) || !current(item))),
      )
    ) {
      pending = unfreeze(pending, slot);
      if (batch.kind === "overview") {
        pending = { ...pending, meta: { ...pending.meta, overview_on: null, overview_id: null } };
      }
    }
  }
  const backlog = [...pending.gathered, ...(pending.awaiting_scope ?? [])];
  const awaiting = backlog.filter((item) => unreadable.has(item.source));
  if (profile.notifications && awaiting.length > 0) {
    failed.push("could not confirm the scope of pending requests; retry next scan");
  }
  const remaining = backlog.filter(
    (item) => !unreadable.has(item.source) && current(item) && live(item),
  );
  const merged = gather(remaining, found.filter(live), known(pending));
  return {
    found: merged.slice(remaining.length),
    state: {
      snapshot: {
        ...snapshot,
        sources: Object.fromEntries(Object.entries(sources).filter(([name]) => kept.has(name))),
        next_slack: rotate ? order[1]?.name : undefined,
        health: Object.fromEntries(Object.entries(health).filter(([name]) => kept.has(name))),
        starts: Object.fromEntries(Object.entries(starts).filter(([name]) => kept.has(name))),
        last_scan: iso(now),
      },
      pending: {
        ...pending,
        awaiting_scope: awaiting.length ? awaiting : undefined,
        gathered: merged,
      },
      failed,
    },
  };
}

/** Carries out each step the wake policy names, until one ends the scan. */
function drive(scan: Scan, mode: Mode, start: State) {
  let state = start;
  // An inline scan runs in the assistant thread's own run, so it doesn't read the thread.
  let thread: Thread | null = null;
  if (mode !== "inline") ({ thread, state } = readAssistant(scan, state));
  const delivered = new Set(scan.ledger.delivered.map((entry) => entry.batch));
  const hold = holds(scan.ledger, scan.now);
  let found: Change[] | null = null;
  for (;;) {
    const base = {
      at: scan.at,
      schedule: scan.profile.schedule,
      first: scan.first,
      read: found !== null,
      pending: state.pending,
      delivered,
      hold,
    };
    const step = nextStep(
      thread === null
        ? { ...base, mode: "inline" }
        : { ...base, mode: mode === "dry" ? "dry" : "timer", thread },
    );
    switch (step.kind) {
      case "settle":
      case "release":
      case "rejoin":
        state = { ...state, pending: apply(step, state.pending, scan.now) };
        break;
      case "read":
        ({ found, state } = readSources(scan, state));
        break;
      default: {
        const end: Ending = step;
        return { end, found: found ?? [], state };
      }
    }
  }
}

/** Freezes the batch the scan's last step names; returns the batch to send, if any. */
function finish(scan: Scan, end: Ending, state: State): { send: SentBatch | null; state: State } {
  const { org, at, profile } = scan;
  switch (end.kind) {
    case "inline":
      return { send: null, state: { ...state, pending: freezeInline(state.pending, { org, at }) } };
    case "giveUp": {
      // A legacy or exhausted batch can stop needing the user while it blocks later work.
      if (profile.notifications && state.pending.sent) {
        const checked = gate(scan, state.pending.sent, state, state.pending);
        state = checked.state;
        if (!state.pending.sent) return { send: null, state };
      }
      return { send: null, state: { ...state, failed: [...state.failed, end.failure] } };
    }
    case "resend":
      return { send: state.pending.sent, state };
    case "wake": {
      const pending = freezeSent(state.pending, {
        org,
        at,
        schedule: profile.schedule,
        kind: end.batch,
        items: end.items,
        reason: end.reason,
      });
      return { send: pending.sent, state: { ...state, pending } };
    }
    case "wait":
      return { send: null, state };
  }
}

function runScan(
  options: ScanOptions & { org: string; profile: Profile; folder: string; now: Date },
): number {
  const { org, profile, folder, now, mode } = options;
  const zone = profile.timezone;
  const files = {
    snapshot: join(folder, "snapshot.json"),
    pending: join(folder, "pending.json"),
  };
  const stored = readJson(files.snapshot, snapshotParser);
  const queued = readJson(files.pending, pendingParser);
  const key = scopeKey(profile.sources);
  const reset =
    (stored !== null && stored.scope_key !== key) || (queued !== null && queued.scope_key !== key);
  const readLedger = () => readJson(join(folder, "ledger.json"), ledgerParser) ?? EMPTY_LEDGER;
  const scan: Scan = {
    org,
    profile,
    now,
    at: local(now, zone),
    first: reset || (stored === null && options.since === null),
    since: options.since,
    ledger: readLedger(),
  };
  const start = {
    snapshot: reset || !stored ? { ...EMPTY_SNAPSHOT, scope_key: key } : stored,
    pending:
      reset || !queued
        ? { ...EMPTY_PENDING, scope_key: key, serial: queued?.serial ?? 0 }
        : forgetOld(queued, now),
    failed: [],
  };
  const driven = drive(scan, mode, start);
  const { end, found } = driven;
  // Remote reads run outside the ledger lock. A wait or notification can be withdrawn meanwhile.
  if (profile.notifications) scan.ledger = readLedger();
  const candidate = finish(scan, end, driven.state);
  const { send, state, notices } =
    profile.notifications && candidate.send
      ? gate(scan, candidate.send, candidate.state, driven.state.pending)
      : { ...candidate, notices: null };

  let { pending } = state;
  const { snapshot } = state;
  const failed = [...state.failed];

  const shown = mode === "inline" ? pending.inline : send;
  const items = shown?.items ?? [];
  const report: Record<string, unknown> = {
    org,
    at: localIso(scan.at),
    first: scan.first,
    dry_run: mode === "dry",
    wake: send?.kind ?? null,
    reason:
      notices !== null && send === null
        ? state.failed.length > driven.state.failed.length
          ? "private action check deferred"
          : "private check found nothing to notify"
        : end.reason,
    batch: shown?.id ?? null,
    // The timer's report goes to the journal, so it counts the batch by kind; a dry run's and an
    // inline scan's go to the person or the run, and name each change.
    ...(mode === "timer"
      ? { kinds: counts(items) }
      : { items: items.map(({ id, kind, ref }) => ({ id, kind, ref })) }),
    gathered: counts(pending.gathered),
    found: counts(found),
    health: healthLine(snapshot, zone),
    failed,
  };
  if (mode === "inline") {
    report.batch_items = pending.inline?.items ?? [];
    report.in_flight = pending.sent;
  }
  const message =
    send === null
      ? null
      : notices === null
        ? wakeMessage(org, send, snapshot, zone)
        : `<org-assistant org="${org}" batch="${send.id}" mode="${profile.notifications?.mode === "actions_and_important" ? "attention" : "action-only"}" try="${send.tries.length + 1}">\n${notices.join("\n")}\nUse /org-assistant to report the confirmed items and mark batch ${send.id} delivered.\n</org-assistant>\n`;
  if (mode === "dry") {
    report.would_send =
      send && profile.notifications && !stillWanted(send, readLedger(), now) ? null : message;
    if (!report.would_send) report.wake = null;
    process.stdout.write(`${JSON.stringify(report, null, 1)}\n`);
    return failed.length > 0 ? 1 : 0;
  }

  writeJson(files.pending, pending);
  writeJson(files.snapshot, snapshot);
  writeText(join(folder, "scan.stamp"), `${iso(now)}\n`);
  const target = profile.thread;
  // The sources took minutes to read; the thread may have turned busy or answered meanwhile.
  if (send !== null && message !== null && target !== null && !moved(target, send.id)) {
    if (profile.notifications && !stillWanted(send, readLedger(), now)) {
      report.wake = null;
      report.reason = "delivery changed during the scan";
    } else {
      pending = startTry(pending, now);
      writeJson(files.pending, pending);
      const ok = sendWake(target, message);
      pending = finishTry(pending, ok);
      writeJson(files.pending, pending);
      if (!ok) {
        say(`${org}: t3 thread send failed`);
        if ((pending.sent?.tries.length ?? 0) >= 1 + profile.schedule.retries) {
          failed.push(`batch ${send.id}'s last wake failed to send`);
        }
      }
    }
  }
  process.stdout.write(`${JSON.stringify(report)}\n`);
  for (const line of failed) say(`${org}: ${line}`);
  return failed.length > 0 ? 1 : 0;
}

/** Check user decisions again immediately before dispatch. The next scan reconciles a held batch. */
function stillWanted(batch: SentBatch, ledger: Ledger, now: Date): boolean {
  const hold = holds(ledger, now);
  if (
    hold.paused ||
    (hold.quiet && batch.kind === "delta") ||
    ledger.delivered.some((d) => d.batch === batch.id)
  )
    return false;
  return batch.items.every(
    (item) =>
      !muted(item, ledger.mutes, now) &&
      (item.kind !== "release.awaited" ||
        item.detail.prs.every((pr) =>
          ledger.waits.some((wait) => wait.pr === pr && item.ref.startsWith(wait.on + "@")),
        )),
  );
}

/** Whether the thread turned busy, or named this batch, since the scan first read it. */
function moved(thread: string, batch: string): boolean {
  const now = readThread(thread);
  return now.kind !== "idle" || names(now.lastText, batch);
}
