/**
 * Linear: the user's inbox as the event feed, their open tickets with relations and status history,
 * the tickets those depend on, and each listed team's changes since the last scan. Reads only;
 * never marks an inbox item read. Keeps ids, states, and staff names, never titles.
 */
import { type ExecutorSource, Executor, SourceError, type ToolCall, read } from "../calls.ts";
import type { Change } from "../changes.ts";
import {
  type Infer,
  type Parser,
  array,
  boolean,
  isRecord,
  map,
  literal,
  nullable,
  number,
  object,
  record,
  refine,
  string,
  unknown,
  withDefault,
} from "../parse.ts";
import type { LinearSource } from "../profile.ts";
import { DAY, HOUR, calendarDate, midnight, time } from "../time.ts";
import type { Adapter, Context, Window } from "./index.ts";

const TOOLS = {
  inbox: "tools.linear.ListInboxNotifications",
  list: "tools.linear.ListIssues",
  /** Reads tickets and teams by their key, such as `ENG-1` or `ENG`. */
  entities: "tools.linear.RetrieveEntities",
} as const;
const ISSUE = /\/issue\/([A-Z][A-Z0-9]*-\d+)/;
export const CLOSED = new Set(["completed", "canceled", "duplicate"]);
/**
 * The most items Linear puts on a page, and the most one read of the inbox or of a list takes. Pages
 * overlap by an item, so a read stops up to 2% short of its cap.
 */
const PAGE = 50;
const INBOX_CAP = 1000;
const LIST_CAP = 5000;
/** How often one read may start over because its list moved, before the source fails. */
const RESTARTS = 3;
const TEAM_MEMORY = 30 * DAY;
type InboxKind =
  | "ticket.assigned"
  | "ticket.unassigned"
  | "ticket.changed"
  | "ticket.mention"
  | "ticket.comment"
  | "linear.other";
/** Inbox type → change kind; any other type is `linear.other`, shown in the pulse. */
const INBOX: Record<string, InboxKind> = {
  issueAssignedToYou: "ticket.assigned",
  issueUnassignedFromYou: "ticket.unassigned",
  issueStatusChanged: "ticket.changed",
  issueCommentMention: "ticket.mention",
  issueMention: "ticket.mention",
  issueNewComment: "ticket.comment",
}; // Due dates and blockers come from the tickets themselves, so their inbox items aren't repeated.
/**
 * The inbox shows only the newest item on each ticket, so a mention under a later status change is
 * missing from it. Reading each category the scan classifies as well brings those back.
 */
const CATEGORIES = ["mentions", "assignments", "commentsAndReplies", "statusChanges"];
/**
 * The fields a read selects for the parser `P`: each one it reads, and no other. A field left out
 * would read as null. Linear always gives the id.
 */
type Fields<P extends Parser<unknown>> = Record<Exclude<keyof Infer<P>, "id">, unknown>;
const NOTE_FIELDS = { type: true, url: true, createdAt: true } satisfies Fields<typeof note>;
const ID_AND_NAME = { select: { id: true, name: true } };
const MINE_FIELDS = {
  identifier: true,
  status: true,
  priority: true,
  dueDate: true,
  assignee: ID_AND_NAME,
  updatedAt: true,
  project: ID_AND_NAME,
} satisfies Fields<typeof mineIssue>;
const TEAM_FIELDS = {
  identifier: true,
  status: true,
  statusType: true,
  assignee: ID_AND_NAME,
  createdAt: true,
  updatedAt: true,
  completedAt: true,
  project: ID_AND_NAME,
} satisfies Fields<typeof teamIssue>;
const HISTORY_FIELDS = {
  identifier: true,
  relations: { select: { relationType: true, issue: { select: { identifier: true } } } },
  stateHistory: true,
} satisfies Fields<typeof history>;
const BLOCKER_FIELDS = {
  status: true,
  statusType: true,
  assignee: ID_AND_NAME,
  updatedAt: true,
} satisfies Fields<typeof blocker>;
const ASSIGNMENT_FIELDS = {
  assignee: ID_AND_NAME,
  statusType: true,
  dueDate: true,
} satisfies Fields<typeof assignment>;
const COMMENT_FIELDS = {
  createdAt: true,
  author: true,
  body: true,
} satisfies Fields<typeof reply>;
const DISCUSSION_FIELDS = {
  title: true,
  description: true,
  comments: { select: { ...COMMENT_FIELDS, replies: { select: COMMENT_FIELDS } } },
} satisfies Fields<typeof discussion>;

/** A time in the one form Linear writes, UTC to the millisecond, so any two compare as strings. */
type Stamp = string & { readonly __brand: "Stamp" };

function isStamp(text: string): text is Stamp {
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(text);
}

function stamp(instant: Date): Stamp {
  const text = instant.toISOString();
  if (!isStamp(text)) throw new Error(`toISOString gave ${text}`);
  return text;
}

/** A time a response gives, in Linear's form; one past year 9999 has no such form. */
const when: Parser<Stamp> = refine(
  map(time, (instant) => instant.toISOString()),
  isStamp,
  "expected a time before the year 10000",
);
/** A list that may also be absent or null. */
const list = <T>(item: Parser<T>) => map(nullable(array(item)), (value) => value ?? []);
const more = withDefault(boolean, false);

/** `total` counts the whole list, where Linear says. */
type Page<T> = { items: T[]; more: boolean; total: number | null };
const paging = object({ hasMore: more });

const note = object({ id: string, type: nullable(string), url: nullable(string), createdAt: when });
type Note = Infer<typeof note>;
const notes: Parser<Page<Note>> = map(
  object({ notifications: array(note), page: paging }),
  (read) => ({ items: read.notifications, more: read.page.hasMore, total: null }),
);

/** Linear names a priority; the snapshot keeps its number. */
const PRIORITIES = ["No priority", "Urgent", "High", "Medium", "Low"] as const;
const priority = map(nullable(literal(...PRIORITIES)), (name) =>
  name === null ? null : PRIORITIES.indexOf(name),
);
const named = nullable(object({ id: string, name: nullable(string) }));
const mineIssue = object({
  identifier: string,
  status: nullable(string),
  priority,
  dueDate: nullable(calendarDate),
  assignee: named,
  updatedAt: nullable(when),
  project: named,
});
const issues = <T>(item: Parser<T>): Parser<Page<T>> =>
  map(object({ issues: array(item), page: paging, totalCount: number }), (read) => ({
    items: read.issues,
    more: read.page.hasMore,
    total: read.totalCount,
  }));

const history = object({
  identifier: string,
  relations: list(object({ relationType: string, issue: object({ identifier: string }) })),
  stateHistory: list(
    object({ state: nullable(object({ name: nullable(string) })), startedAt: nullable(when) }),
  ),
});
const blocker = object({
  status: nullable(string),
  statusType: nullable(string),
  assignee: named,
  updatedAt: nullable(string),
});

const teamIssue = object({
  identifier: string,
  status: nullable(string),
  statusType: nullable(string),
  assignee: named,
  createdAt: nullable(when),
  updatedAt: nullable(when),
  completedAt: nullable(when),
  project: named,
});

const assignment = object({
  assignee: named,
  statusType: string,
  dueDate: nullable(calendarDate),
});
const said = { createdAt: when, author: unknown, body: nullable(string) };
const reply = object(said);
const discussion = object({
  title: nullable(string),
  description: nullable(string),
  comments: array(object({ ...said, replies: list(reply) })),
});

/** The read of one ticket's `select` fields, for `found` to parse. */
const readIssue = (id: string, select: Record<string, unknown>): ToolCall => ({
  path: TOOLS.entities,
  input: { entities: [{ type: "Issue", id }], selectByType: { Issue: select } },
});
/** The entity a read by key asked for, or null when Linear can't find it, which is no error there. */
const found = <T>(item: Parser<T>): Parser<T | null> =>
  map(object({ entities: array(item) }), ({ entities }) => entities[0] ?? null);

const stamped = refine(string, isStamp, "expected a time to the millisecond");
const section = object({
  at: stamped,
  /**
   * The inbox's watermark: the newest item read, with every item before it, and the ids at that
   * time, so an item that shares it joins once.
   */
  inbox_at: stamped,
  inbox_ids: array(string),
  /** The user's Linear id, from their own tickets. */
  me: nullable(string),
  mine: record(
    object({ priority: nullable(number), due: nullable(calendarDate), blockedBy: array(string) }),
  ),
  /** The tickets that stopped being the user's between the last scan and this one. */
  left: withDefault(array(string), []),
  deps: record(object({ status: nullable(string) })),
  /** The due date each deadline change was raised for, so each due date wakes once. */
  deadlines: record(string),
  team: record(object({ status: nullable(string), seen: stamped })),
});
type Section = Infer<typeof section>;

/** A point in the inbox: a time, and the ids of the items read at that time. */
type Mark = { at: Stamp; ids: string[] };

/**
 * Up to `cap` items of `tool`, page by page; `stop(item)` ends the walk early. `capped` says the walk
 * reached the cap with pages left; the next scan doesn't go on from there, so the health line says
 * what this one left unread. Pages go by position, so an item that leaves the list or moves up it
 * meanwhile would hide another: each page starts at the last item read, and a list that has another
 * item there, repeats an earlier one, or changed its total is read again from its start.
 */
function walk<T extends { id: string } | { identifier: string }>(
  executor: Executor,
  tool: string,
  input: Record<string, unknown>,
  page: Parser<Page<T>>,
  cap: number,
  stop: (item: T) => boolean = () => false,
): { items: T[]; capped: boolean } {
  const idOf = (item: T) => ("id" in item ? item.id : item.identifier);
  /** One try from the start, or null once the list moved under it. */
  const attempt = (): { items: T[]; capped: boolean } | null => {
    const items: T[] = [];
    const seen = new Set<string>();
    let total: number | null = null;
    for (let count = 0; count < cap / PAGE; count++) {
      const last = items.at(-1);
      const paged = { ...input, limit: PAGE, ...(last ? { skip: items.length - 1 } : {}) };
      const [value] = executor.call([{ path: tool, input: paged }]);
      const got = read(page, value, tool);
      const next = last ? got.items.slice(1) : got.items;
      if (last) {
        const [first] = got.items;
        const met = first !== undefined && idOf(first) === idOf(last);
        if (!met || got.total !== total || next.some((item) => seen.has(idOf(item)))) return null;
      }
      total = got.total;
      items.push(...next);
      for (const item of next) seen.add(idOf(item));
      if (!got.more || got.items.length === 0 || got.items.some(stop))
        return { items, capped: false };
    }
    return { items, capped: true };
  };
  for (let tries = 0; tries <= RESTARTS; tries++) {
    const done = attempt();
    if (done) return done;
  }
  throw new SourceError(`${tool}: the list kept changing`);
}

/** What a read past the cap left out, for the health line. */
const capNote = (what: string, cap: number, rest: string) =>
  `${what} capped at ${cap.toLocaleString("en")}: ${rest}`;

/**
 * The id of each team in `keys`, which the issue lists take in place of its key. `field` names the
 * profile's field for an error, which never shows a key.
 */
function teamIds(
  executor: Executor,
  keys: readonly string[],
  field: (index: number) => string,
): { key: string; id: string }[] {
  const calls = keys.map((id) => ({
    path: TOOLS.entities,
    input: { entities: [{ type: "Team", id }] },
  }));
  const values = executor.call(calls);
  return keys.map((key, index) => {
    const team = read(found(object({ id: string })), values[index], TOOLS.entities);
    if (team === null) throw new SourceError(`${field(index)}: no such team`);
    return { key, id: team.id };
  });
}

/** The newest of `items` and `mark`, with the ids of the items at that time. */
function newest(items: Note[], mark: Mark): Mark {
  const at = items.reduce((top, item) => (item.createdAt > top ? item.createdAt : top), mark.at);
  const ids = items.filter((item) => item.createdAt === at).map((item) => item.id);
  return { at, ids: [...new Set([...ids, ...(at === mark.at ? mark.ids : [])])].sort() };
}

/**
 * The inbox items above the watermark, read newest first down to the first item older than it;
 * an item at its time that was read already joins once, by its id. The watermark rises to the
 * newest item read, so items a read past the cap didn't reach stay unread.
 */
function readInbox(executor: Executor, prev: Section | null, since: Stamp) {
  const mark: Mark = { at: prev?.inbox_at ?? since, ids: prev?.inbox_ids ?? [] };
  const older = (item: Note) => item.createdAt < mark.at;
  const take = (filter: { categories?: string[] }) =>
    walk(executor, TOOLS.inbox, { ...filter, select: NOTE_FIELDS }, notes, INBOX_CAP, older);
  // The reads share one watermark, so an item newer than all the first one saw waits for the next
  // scan: taking it could raise the watermark past an item that reached a category already read.
  const all = take({});
  const { at: ceiling } = newest(all.items, mark);
  const reads = [all, ...CATEGORIES.map((category) => take({ categories: [category] }))];
  const items = new Map(reads.flatMap((read) => read.items).map((item) => [item.id, item]));
  const fresh = [...items.values()].filter(
    (item) =>
      !older(item) &&
      item.createdAt <= ceiling &&
      !(item.createdAt === mark.at && mark.ids.includes(item.id)),
  );
  const top = newest(fresh, mark);
  return {
    fresh,
    capped: reads.some((read) => read.capped),
    mark: { inbox_at: top.at, inbox_ids: top.ids },
  };
}

function scan(source: LinearSource, window: Window<Section>, ctx: Context) {
  const executor = new Executor(
    source,
    source.scope ? [TOOLS.list, TOOLS.entities] : Object.values(TOOLS),
  );
  const now = stamp(ctx.now);
  const baseline = window.kind === "baseline";
  const prev = window.kind === "resume" ? window.prev : null;
  const since = prev?.at ?? (window.kind === "since" ? stamp(window.since) : now);
  const changes: Change[] = [];
  const notes: string[] = [];

  const scope = source.scope;
  const inbox = scope
    ? { fresh: [], capped: false, mark: { inbox_at: now, inbox_ids: [] } }
    : readInbox(executor, prev, since);
  if (inbox.capped) notes.push(capNote("inbox", INBOX_CAP, "older items unread"));
  const { fresh } = inbox;
  const ticketOf = (item: Note) => ISSUE.exec(item.url ?? "")?.[1] ?? null;
  const noted = (type: string) =>
    new Set(fresh.filter((item) => item.type === type).flatMap((item) => ticketOf(item) ?? []));
  const statusNoted = noted("issueStatusChanged");

  // The user's open tickets.
  const [scopedTeam] = scope?.team ? teamIds(executor, [scope.team], () => "scope.team") : [];
  const assigned = walk(
    executor,
    TOOLS.list,
    {
      view: scopedTeam
        ? { type: "Team", teamId: scopedTeam.id, facet: "all", includeSubTeams: false }
        : { type: "All" },
      filter: {
        assignee: { $is: "current" },
        statusType: { $not: [...CLOSED] },
        ...(scope?.project ? { project: { $is: scope.project } } : {}),
      },
      orderBy: "createdAt",
      select: MINE_FIELDS,
    },
    issues(mineIssue),
    LIST_CAP,
  );
  // A team's list can bring its subteams' tickets along.
  const listed = {
    ...assigned,
    items: assigned.items.filter(
      (issue) => !scope?.team || issue.identifier.startsWith(scope.team + "-"),
    ),
  };
  if (scope?.project && listed.items.some((issue) => scope.project !== issue.project?.id))
    throw new SourceError("issue list returned a ticket outside its scope");
  if (scope && listed.capped)
    throw new SourceError("scoped assignment list incomplete at page limit");
  const assignee = (items: Infer<typeof mineIssue>[]) =>
    items.find((issue) => issue.assignee !== null)?.assignee?.id ?? null;
  let me = assignee(listed.items) ?? prev?.me ?? null;
  if (me === null && !scope) {
    // With no open ticket, any ticket that was ever the user's says who they are.
    const input = {
      view: { type: "All" },
      filter: { assignee: { $is: "current" } },
      limit: 1,
      select: MINE_FIELDS,
    };
    const [value] = executor.call([{ path: TOOLS.list, input }]);
    me = assignee(read(issues(mineIssue), value, TOOLS.list).items);
  }
  const before = prev?.mine ?? {};
  const stale = listed.items
    .filter((issue) => baseline || !(issue.identifier in before) || (issue.updatedAt ?? "") > since)
    .map((issue) => issue.identifier);
  const details = new Map(
    executor.call((scope ? [] : stale).map((id) => readIssue(id, HISTORY_FIELDS))).map((value) => {
      const detail = read(found(history), value, TOOLS.entities);
      // Going on without it would mark the ticket's change as read.
      if (detail === null) throw new SourceError("an assigned ticket's history is missing");
      return [detail.identifier, detail];
    }),
  );
  const mine: Section["mine"] = {};
  const projects = new Set<string>();
  for (const issue of listed.items) {
    const ref = issue.identifier;
    const old = before[ref];
    const detail = details.get(ref);
    mine[ref] = {
      priority: issue.priority,
      due: issue.dueDate,
      blockedBy: detail
        ? detail.relations
            .filter((relation) => relation.relationType === "blockedBy")
            .map((relation) => relation.issue.identifier)
            .sort()
        : (old?.blockedBy ?? []),
    };
    if (issue.project !== null) projects.add(issue.project.id);
    if (baseline) continue;
    if (scope && prev && !old)
      changes.push(
        ctx.change("ticket.assigned", {
          ref,
          at: issue.updatedAt ?? now,
          detail: { type: "enteredScopedAssignments" },
        }),
      );
    for (const entry of detail?.stateHistory ?? []) {
      const started = entry.startedAt;
      if (started === null || started <= since) continue;
      changes.push(
        ctx.change(statusNoted.has(ref) ? "ticket.changed" : "ticket.moved", {
          ref,
          at: started,
          key: `status@${started}`,
          detail: { field: "status", to: entry.state?.name ?? null },
        }),
      );
    }
    if (old === undefined) continue;
    const current = mine[ref];
    for (const field of ["priority", "due"] as const) {
      if (old[field] === current[field]) continue;
      changes.push(
        ctx.change("ticket.changed", {
          ref,
          at: issue.updatedAt ?? now,
          key: `${field}@${issue.updatedAt}`,
          detail: { field, to: current[field], by: "unknown" },
        }),
      );
    }
  }
  // A list past the cap keeps each ticket it didn't reach as the last scan saw it.
  if (listed.capped) {
    notes.push(capNote("assigned tickets", LIST_CAP, "the rest kept as last read"));
    const reached = new Set(listed.items.map((issue) => issue.identifier));
    for (const [ref, entry] of Object.entries(before)) if (!reached.has(ref)) mine[ref] = entry;
  }

  // The inbox items, read against the user's tickets: a status change or a comment counts only on
  // their own ticket, and a status change the history already shows isn't repeated.
  const moved = new Set(
    changes
      .filter((item) => "field" in item.detail && item.detail.field === "status")
      .map((item) => item.ref),
  );
  // A ticket closed or reassigned since the last scan was still theirs. It counts for one scan more,
  // since an inbox item from before it left can come after this scan's inbox read.
  const left = [...new Set([...Object.keys(before), ...noted("issueAssignedToYou")])].filter(
    (ref) => !(ref in mine),
  );
  const owned = new Set([...Object.keys(mine), ...left, ...(prev?.left ?? [])]);
  for (const item of baseline ? [] : fresh) {
    const ref = ticketOf(item) ?? "linear";
    let kind = INBOX[item.type ?? ""] ?? "linear.other";
    if ((kind === "ticket.changed" || kind === "ticket.comment") && !owned.has(ref))
      kind = "linear.other";
    if (kind === "ticket.changed" && moved.has(ref)) continue;
    changes.push(
      ctx.change(kind, { ref, at: item.createdAt, key: item.id, detail: { type: item.type } }),
    );
  }

  // Deadlines within 24 hours, each due date once.
  const deadlines: Record<string, string> = {};
  for (const [ref, issue] of Object.entries(mine)) {
    const raised = prev?.deadlines[ref];
    if (raised !== undefined) deadlines[ref] = raised;
    if (issue.due === null) continue;
    const remaining = midnight(issue.due, ctx.zone, 1).getTime() - ctx.now.getTime();
    if (remaining <= 0 || remaining > 24 * HOUR || raised === issue.due) continue;
    deadlines[ref] = issue.due;
    if (!baseline) {
      changes.push(
        ctx.change("deadline.soon", { ref, at: now, key: issue.due, detail: { due: issue.due } }),
      );
    }
  }

  // Tickets the user's work waits on: typed blocked-by relations, and the ones the user confirmed.
  const depends = new Map<string, Set<string>>();
  const blocks = (blockerRef: string, blocked: string) =>
    depends.set(blockerRef, (depends.get(blockerRef) ?? new Set()).add(blocked));
  for (const [ref, issue] of Object.entries(mine))
    for (const blockerRef of issue.blockedBy) blocks(blockerRef, ref);
  for (const pair of ctx.ledger.depends)
    if (!scope && pair.ticket in mine) blocks(pair.on, pair.ticket);
  // A blocker this scan can't read keeps its last state: one deleted ticket can't stop the source.
  const order = scope ? [] : [...depends.keys()].sort();
  const fetched = executor.callEach(order.map((id) => readIssue(id, BLOCKER_FIELDS)));
  const deps: Section["deps"] = {};
  const oldDeps = prev?.deps ?? {};
  order.forEach((ref, index) => {
    const value = fetched[index];
    const old = oldDeps[ref];
    const issue = isRecord(value) ? read(found(blocker), value, TOOLS.entities) : null;
    if (issue === null) {
      if (old !== undefined) deps[ref] = old;
      return;
    }
    deps[ref] = { status: issue.status };
    const moment = issue.updatedAt ?? issue.status;
    if (baseline || old === undefined || old.status === issue.status) return;
    for (const blocked of [...(depends.get(ref) ?? [])].sort()) {
      changes.push(
        CLOSED.has(issue.statusType ?? "")
          ? ctx.change("ticket.unblocked", {
              ref: blocked,
              at: now,
              key: `${ref}@${moment}`,
              detail: { blocker: ref, to: issue.status },
            })
          : ctx.change("dependency.changed", {
              ref,
              at: now,
              key: `${moment}@${blocked}`,
              detail: {
                blocks: blocked,
                before: old.status,
                to: issue.status,
                owner: issue.assignee?.name ?? null,
              },
            }),
      );
    }
  });

  // Each team's movement since the last scan, as a pulse, and new tickets in the user's projects.
  const forget = stamp(new Date(ctx.now.getTime() - TEAM_MEMORY));
  const team = Object.fromEntries(
    Object.entries(prev?.team ?? {}).filter(([, entry]) => entry.seen >= forget),
  );
  const names = baseline ? [] : source.teams;
  for (const { key: name, id } of teamIds(executor, names, (at) => `teams[${at}]`)) {
    const input = {
      view: { type: "Team", teamId: id, facet: "all" },
      orderBy: "updatedAt",
      select: TEAM_FIELDS,
    };
    const settled = (issue: Infer<typeof teamIssue>) => (issue.updatedAt ?? "") <= since;
    const read = walk(executor, TOOLS.list, input, issues(teamIssue), LIST_CAP, settled);
    if (read.capped) notes.push(capNote(`team ${name}`, LIST_CAP, "the rest unread"));
    for (const issue of read.items) {
      if (settled(issue)) continue;
      const ref = issue.identifier;
      const old = team[ref];
      team[ref] = { status: issue.status, seen: now };
      if ((me !== null && issue.assignee?.id === me) || ref in mine) continue;
      const who = issue.assignee?.name ?? "unassigned";
      // A move needs the status this scan saw before; a finish needs only its completion time.
      const movedOn = old !== undefined && old.status !== issue.status;
      const finished = issue.statusType === "completed" && (issue.completedAt ?? "") > since;
      if (movedOn || finished) {
        // A finish is keyed by its completion and a move by the window it was seen in, so a later
        // edit to the ticket, or a replay after a crash, can't count either twice.
        const key = finished
          ? `finished@${issue.completedAt}`
          : `${old?.status}>${issue.status}@${since}`;
        changes.push(
          ctx.change("team.pulse", {
            ref,
            at: issue.updatedAt ?? now,
            key,
            detail: { team: name, who, finished },
          }),
        );
      }
      const created = issue.createdAt;
      if (created === null || created <= since) continue;
      changes.push(
        issue.project !== null && projects.has(issue.project.id)
          ? ctx.change("ticket.new_in_project", {
              ref,
              at: created,
              detail: { project: issue.project.name ?? issue.project.id },
            })
          : ctx.change("team.pulse", {
              ref,
              at: created,
              key: "new",
              detail: { team: name, who, new: true },
            }),
      );
    }
  }

  return {
    section: { at: now, ...inbox.mark, me, mine, left, deps, deadlines, team },
    changes,
    ...(scope ? { still: (item: Change) => Object.hasOwn(mine, item.ref) } : {}),
    ...(notes.length > 0 ? { note: notes.join("; ") } : {}),
  };
}

/** One ticket as it is now, for private triage; a ticket Linear can't find fails the read. */
function readNow<T>(
  source: ExecutorSource,
  ref: string,
  select: Record<string, unknown>,
  item: Parser<T>,
  timeout: number,
): T {
  const [value] = new Executor(source, [TOOLS.entities], timeout).call([readIssue(ref, select)]);
  const issue = read(found(item), value, TOOLS.entities);
  if (issue === null) throw new SourceError(`${TOOLS.entities}: no such ticket`);
  return issue;
}

/** Who has the ticket now, whether it is open, and its due date. */
export const readAssignment = (source: ExecutorSource, ref: string, timeout: number) =>
  readNow(source, ref, ASSIGNMENT_FIELDS, assignment, timeout);

/**
 * The ticket's 30 newest comments, oldest first; Linear nests replies under the one they answer.
 * Its title and description are read only when `text` asks, and are null otherwise.
 */
export function readDiscussion(
  source: ExecutorSource,
  ref: string,
  text: boolean,
  timeout: number,
) {
  const select = text ? DISCUSSION_FIELDS : { comments: DISCUSSION_FIELDS.comments };
  const issue = readNow(source, ref, select, discussion, timeout);
  const comments = issue.comments
    .flatMap(({ replies, ...top }) => [top, ...replies])
    .sort((a, b) => a.createdAt.localeCompare(b.createdAt))
    .slice(-30);
  return { ...issue, comments };
}

export const linear: Adapter<LinearSource, Section> = { section, scan };
