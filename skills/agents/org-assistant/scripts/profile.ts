/**
 * An organisation's profile, `~/.config/org-assistant/<org>/profile.json`, parsed and checked when
 * it loads, so a broken profile fails only its own organisation and nothing past this file
 * re-checks it. `references/state.md` shows a whole profile.
 */
import { createHash } from "node:crypto";
import { existsSync, readdirSync } from "node:fs";
import { join } from "node:path";

import {
  type Infer,
  ShapeError,
  array,
  boolean,
  count,
  isRecord,
  literal,
  map,
  object,
  optional,
  refine,
  string,
  unknown,
  withDefault,
} from "./parse.ts";
import { FileError, configRoot, expandHome, readJson } from "./store.ts";
import { type Clock, clock, isZone } from "./time.ts";

/** Every organisation with a profile, by folder name. */
export function orgs(): string[] {
  const root = configRoot();
  if (!existsSync(root)) return [];
  return readdirSync(root, { withFileTypes: true })
    .filter((entry) => entry.isDirectory() && existsSync(join(root, entry.name, "profile.json")))
    .map((entry) => entry.name)
    .sort();
}

/** A path, with `~` read as the home folder so the profile stays machine-neutral. */
const path = map(string, expandHome);
const strict = { strict: true };
const names = withDefault(array(string), []);
const flag = withDefault(boolean, false);

const window = refine(
  array(clock),
  (value): value is [Clock, Clock] => {
    const [first, last] = value;
    return value.length === 2 && first !== undefined && last !== undefined && first <= last;
  },
  'expected a start and an end time within one day, such as ["09:00", "23:59"]',
);

export const scheduleParser = object(
  {
    window: withDefault(window, ["09:00", "23:59"]),
    overview: withDefault(clock, "09:00"),
    batch_slots: withDefault(array(clock), ["13:00", "17:00"]),
    daily_deltas: withDefault(count, 6),
    slack_wait_minutes: withDefault(count, 30),
    /** The wait for a message in a conversation the user wrote in during the 2 hours before it. */
    slack_engaged_wait_minutes: withDefault(count, 120),
    /** Resends of an undelivered batch before the unit fails. */
    retries: withDefault(count, 1),
    /** Failed scans in a row before the unit fails. */
    source_failures: withDefault(count, 3),
  },
  strict,
);
export type Schedule = Infer<typeof scheduleParser>;

const name = refine(string, (value): value is string => value.length > 0, "expected a name");
/** A workspace's URL slug, which turns a ref into a link. */
const workspace = optional(
  refine(
    string,
    (value): value is string => /^[a-z0-9][a-z0-9-]*$/i.test(value),
    "expected the workspace's slug from its URLs, such as acme",
  ),
);

const linearId = refine(
  string,
  (v): v is string => /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(v),
  "expected a lowercase Linear UUID",
);
// Linear team UUID filters include descendants even with includeSubTeams disabled.
const teamKey = refine(
  string,
  (v): v is string => /^[A-Z][A-Z0-9]*$/.test(v),
  "expected an uppercase Linear team key",
);
const linearScope = object({ team: optional(teamKey), project: optional(linearId) }, strict);
const channelId = refine(
  string,
  (v): v is string => /^C[A-Z0-9]+$/.test(v),
  "expected a Slack channel ID starting with C",
);
const linear = object(
  {
    name,
    kind: literal("linear"),
    /** Executor is called from this repository. */
    repo: optional(path),
    account: string,
    /** A ticket's link is `https://linear.app/<workspace>/issue/<id>`. */
    workspace,
    teams: names,
    scope: optional(
      refine(
        linearScope,
        (v): v is Infer<typeof linearScope> => !!(v.team || v.project),
        "expected a team key or project UUID",
      ),
    ),
    tools: names,
  },
  strict,
);

const segment = refine(
  name,
  (v): v is string => !/[\/\\\x00-\x1f]/.test(v) && v !== "." && v !== "..",
  "expected a URL path segment",
);
const stateName = refine(
  name,
  (v): v is string => /^[\p{L}\p{N} _-]+$/u.test(v),
  "expected a workflow state name",
);
const boards = object(
  {
    name,
    kind: literal("azure-boards"),
    repo: path,
    account: name,
    tools: names,
    command: array(path),
    organization: segment,
    project: segment,
    active_states: refine(
      array(stateName),
      (states): states is string[] => states.length > 0,
      "expected at least one active state",
    ),
  },
  strict,
);
export type BoardsSource = Infer<typeof boards>;

const slack = object(
  {
    name,
    kind: literal("slack"),
    repo: optional(path),
    account: string,
    /** The user's Slack id. */
    me: string,
    scope: optional(object({ channel: channelId }, strict)),
    /** A message's link is `https://<workspace>.slack.com/archives/<channel>/p<ts without the dot>`. */
    workspace,
    tools: names,
    channels: withDefault(array(object({ id: string, name: optional(string) }, strict)), []),
  },
  strict,
);

const github = object(
  {
    name,
    kind: literal("github"),
    /** The user's GitHub login. */
    me: string,
    repos: array(
      object(
        {
          repo: string,
          mine: flag,
          review_requests: flag,
          issues: flag,
          open_prs: flag,
          releases: flag,
        },
        strict,
      ),
    ),
  },
  strict,
);

const t3 = object(
  {
    name,
    kind: literal("t3"),
    projects: array(
      object(
        {
          path,
          /** The seat and coding model a thread launched in this project runs on. */
          provider: optional(string),
          model: optional(string),
          options: names,
        },
        strict,
      ),
    ),
  },
  strict,
);

/** How Linear and Slack reach Executor: the profile's command, which every such source shares. */
type ViaExecutor = { command: string[] };
export type LinearSource = Infer<typeof linear> & ViaExecutor;
export type SlackSource = Infer<typeof slack> & ViaExecutor;
export type GithubSource = Infer<typeof github>;
export type T3Source = Infer<typeof t3>;
/** A kind with no adapter yet: it fails every scan, so the gap shows in the health line. */
export type UnbuiltSource = { kind: "unbuilt"; name: string; wanted: string; problem?: string };
export type Source =
  | BoardsSource
  | LinearSource
  | SlackSource
  | GithubSource
  | T3Source
  | UnbuiltSource;

/** Each kind of source an adapter reads, by the parser for its profile entry. */
const SOURCE_KINDS = { "azure-boards": boards, linear, slack, github, t3 };
/** A source as the profile writes it, before the Executor command is attached. */
type ProfileSource = Infer<(typeof SOURCE_KINDS)[keyof typeof SOURCE_KINDS]> | UnbuiltSource;

function isSourceKind(kind: unknown): kind is keyof typeof SOURCE_KINDS {
  return typeof kind === "string" && Object.hasOwn(SOURCE_KINDS, kind);
}

const source = (value: unknown, at: string): ProfileSource => {
  if (!isRecord(value)) throw new ShapeError(at, "expected an object");
  // Before Boards had an adapter, profiles could include it with arbitrary metadata.
  // An incomplete entry still fails just that source, and explains how to configure it.
  let problem: string | undefined;
  if (isSourceKind(value.kind)) {
    try {
      return SOURCE_KINDS[value.kind](value, at);
    } catch (error) {
      if (value.kind !== "azure-boards" || !(error instanceof ShapeError)) throw error;
      problem = `configure the Azure Boards source: ${error.message}; see references/state.md`;
    }
  }
  return {
    kind: "unbuilt",
    name: name(value.name, `${at}.name`),
    wanted: string(value.kind, `${at}.kind`),
    ...(problem ? { problem } : {}),
  };
};

const zone = refine(string, (value): value is string => isZone(value), "unknown timezone");

const classifier = { codex: path, model: name };
const notificationMode = literal("actions", "actions_and_important");

const profile = object(
  {
    /** The folder's name. */
    org: optional(string),
    /** The thread's title is `✦ <name> assistant`. */
    name,
    timezone: withDefault(zone, "Europe/Copenhagen"),
    /** Empty until go-live: the scan then sends nothing. */
    thread: withDefault(string, ""),
    action_only: optional(object(classifier, strict)),
    notifications: optional(object({ mode: notificationMode, ...classifier }, strict)),
    executor: optional(object({ command: array(path) }, strict)),
    schedule: withDefault(scheduleParser, {}),
    sources: refine(
      array(source),
      (value): value is [ProfileSource, ...ProfileSource[]] => value.length > 0,
      "expected at least one source",
    ),
    people: optional(object({ file: path }, strict)),
    privacy: optional(object({ rules: array(string) }, strict)),
  },
  strict,
);

export type Profile = Omit<
  Infer<typeof profile>,
  "org" | "thread" | "executor" | "sources" | "action_only"
> & {
  org: string;
  /** The assistant thread's id, or null before go-live. */
  thread: string | null;
  sources: [Source, ...Source[]];
};

/**
 * The organisations an assistant thread could serve, by each profile's top-level `thread` and `name`
 * alone, so a profile broken elsewhere still matches: those whose profile names `thread` as its
 * assistant thread or, when none does, those whose `name` is `name`; and those whose profile isn't
 * a JSON object, since one of them could be it. A name further in, such as a source's, never counts.
 */
export function matchOrgs(wanted: { thread: string | null; name: string | null }): {
  matches: string[];
  /** The field the matches share. */
  by: "thread" | "name";
  unreadable: string[];
} {
  const heads: { org: string; thread: unknown; name: unknown }[] = [];
  const unreadable: string[] = [];
  for (const org of orgs()) {
    let value: unknown;
    try {
      value = readJson(profilePath(org), unknown);
    } catch (error) {
      if (!(error instanceof FileError)) throw error;
    }
    if (isRecord(value)) heads.push({ org, thread: value.thread, name: value.name });
    else unreadable.push(org);
  }
  const named = (by: "thread" | "name") =>
    wanted[by] === null
      ? []
      : heads.filter((head) => head[by] === wanted[by]).map((head) => head.org);
  const byThread = named("thread");
  return byThread.length > 0
    ? { matches: byThread, by: "thread", unreadable }
    : { matches: named("name"), by: "name", unreadable };
}

export function profilePath(org: string): string {
  return join(configRoot(), org, "profile.json");
}

export function loadProfile(org: string): Profile {
  const file = profilePath(org);
  const read = readJson(file, profile);
  if (read === null) throw new FileError(file, "missing");
  if (read.org !== undefined && read.org !== org) {
    throw new FileError(file, `org is ${read.org}, but its folder is ${org}`);
  }
  const seen = new Set<string>();
  for (const entry of read.sources) {
    if (seen.has(entry.name)) throw new FileError(file, `two sources are named ${entry.name}`);
    if (
      entry.kind === "slack" &&
      entry.scope &&
      (!/^[UW][A-Z0-9]+$/.test(entry.me) ||
        entry.channels.some((c) => c.id !== entry.scope?.channel))
    )
      throw new FileError(file, "scoped Slack requires a user ID and only its scoped channel");
    if (entry.kind === "linear" && entry.scope && entry.teams.length)
      throw new FileError(file, "use scope.team instead of teams on a scoped Linear source");
    seen.add(entry.name);
  }
  const { executor, sources, action_only, notifications, ...rest } = read;
  if (notifications && action_only)
    throw new FileError(file, "choose one notification policy: notifications or action_only");
  const withCommand = (entry: ProfileSource): Source => {
    if (entry.kind !== "linear" && entry.kind !== "slack") return entry;
    if (executor === undefined)
      throw new FileError(file, `the ${entry.name} source needs the executor command`);
    return { ...entry, command: executor.command };
  };
  const [head, ...tail] = sources;
  return {
    ...rest,
    notifications: notifications ?? (action_only && { mode: "actions", ...action_only }),
    org,
    thread: read.thread === "" ? null : read.thread,
    sources: [withCommand(head), ...tail.map(withCommand)],
  };
}

export function isScoped(source: Source): boolean {
  return (
    source.kind === "azure-boards" ||
    ((source.kind === "slack" || source.kind === "linear") && !!source.scope)
  );
}

/** Pending batches can mix sources, so a change of scoped profile invalidates the whole batch. */
export function scopeKey(sources: readonly Source[]): string | undefined {
  if (!sources.some(isScoped)) return undefined;
  return createHash("sha256").update(JSON.stringify(sources)).digest("hex");
}
