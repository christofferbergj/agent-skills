/**
 * Fake `probe.ts`, `gh`, and `t3` for the scan's tests: `node fakes.ts probe|gh|t3 …`. Each serves
 * `world.json` in the folder $FAKE names, shaped like the responses recorded from the live tools on
 * 26 Nov 2026 (Linear's on 22 Dec 2026), and logs every call, so a test can assert what a source and a thread received. Every
 * value in the fixtures is invented: no real ticket text, message text, or person.
 */
import { appendFileSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

export type Note = { id: string; type: string; url: string; createdAt: string };
export type MineIssue = {
  id: string;
  status: string;
  statusType: string;
  priority: { value: number; name: string } | null;
  dueDate: string | null;
  assigneeId: string;
  updatedAt: string;
  project: string | null;
  team: string;
  projectId?: string;
};
export type IssueDetail = {
  id: string;
  relations?: {
    blocks: unknown[];
    blockedBy: { id: string; title?: string }[];
    relatedTo: unknown[];
  };
  stateHistory?: {
    state: { name: string; type?: string };
    startedAt: string;
    endedAt: string | null;
  }[];
  status?: string;
  statusType?: string;
  assignee?: string;
  updatedAt?: string;
  comments?: Comment[];
};
export type Comment = {
  createdAt: string;
  body: string;
  author: { id: string; name: string } | null;
  replies?: Comment[];
};
export type TeamIssue = {
  id: string;
  status: string;
  statusType: string;
  assignee: string;
  assigneeId: string;
  createdAt: string;
  updatedAt: string;
  completedAt?: string;
  project: string | null;
};
export type SlackMessage = {
  channel: string;
  ts: string;
  from: string;
  thread?: string;
  mentions?: string[];
  name?: string;
  /** What the record's `Text:` line holds; the fixture leaves message text out by default. */
  text?: string;
  /** A record the tool sent without its `Message_ts:` line. */
  broken?: boolean;
  /** An app's message, which the tool marks `[BOT]`. */
  bot?: boolean;
};
export type Check = { status: string; conclusion: string; name?: string; __typename?: string };
export type Pr = {
  number: number;
  isDraft?: boolean;
  reviewDecision?: string;
  statusCheckRollup?: Check[];
  updatedAt?: string;
};
export type Repo = {
  mine?: Pr[];
  requested?: { number: number; updatedAt: string }[];
  issues?: {
    number: number;
    createdAt: string;
    updatedAt: string;
    assignees: { login: string }[];
  }[];
  open?: { number: number; createdAt: string }[];
  releases?: { tagName: string; publishedAt: string; isDraft: boolean }[];
};
export type T3Thread = {
  threadId: string;
  status: string;
  settled: boolean;
  snoozed: boolean;
  snoozedUntil: string | null;
  parentThreadId: string | null;
  itemCount: number;
  pendingRequestCount?: number;
  blockedOnThreadWait?: boolean;
  latestRunId: string | null;
  createdAt: string;
  updatedAt: string;
  link?: string;
  archived?: boolean;
};
export type World = {
  _about?: string;
  boards?: number[];
  linear: {
    notifications: Note[];
    /** The user's tickets, in the order `ListIssues` pages them. */
    mine: MineIssue[];
    issues: Record<string, IssueDetail>;
    team: Record<string, TeamIssue[]>;
    /** The most items a page holds, when it is fewer than a call's `limit`. */
    page_size?: number;
    /** What Linear holds from right after the first call of one kind, while the scan reads on. */
    meanwhile?: {
      after: "inbox" | "mentions" | "assigned" | "team";
      then: Partial<World["linear"]>;
    };
    /** The key of a team under every other one, whose tickets a team's list brings along. */
    subteam?: string;
  };
  slack: { me: string; messages: SlackMessage[] };
  github: Record<string, Repo>;
  t3: {
    assistant: { threadId: string; status: string; last: string } | null;
    threads: T3Thread[];
    context?: Record<string, string>;
    send_code?: number;
    /** Statuses the assistant thread shows at the next `thread show` calls, one each, in order. */
    shows?: string[];
    /** How long `thread show` takes, so a test can catch a scan while it runs. */
    show_ms?: number;
  };
  /** A source's app (`linear`, `slack`, `github`) → `auth`, or the text its error should carry. */
  fail?: Record<string, string>;
  /** Linear tickets `RetrieveEntities` leaves out, as for a ticket since deleted. */
  unreadable?: string[];
};

const FAKE = process.env.FAKE ?? "";

function world(): World {
  return JSON.parse(readFileSync(join(FAKE, "world.json"), "utf8"));
}

function log(name: string, entry: unknown): void {
  appendFileSync(join(FAKE, `${name}.jsonl`), `${JSON.stringify(entry)}\n`);
}

const text = (payload: unknown) => ({ content: [{ type: "text", text: JSON.stringify(payload) }] });

/**
 * A search page in the Slack tool's Markdown, as recorded: the header counts this page, and a next
 * cursor follows while more remain.
 */
function slackPage(messages: SlackMessage[], limit: number, offset: number) {
  const shown = messages.slice(offset, offset + limit);
  const lines = ["# Search Results for: ", "", `## Messages (${shown.length} results)`];
  shown.forEach((m, index) => {
    const label = m.channel.startsWith("D") ? "DM" : `#${m.name ?? "channel"}`;
    const thread = m.thread ? `?thread_ts=${m.thread}&cid=${m.channel}` : "";
    lines.push(
      `### Result ${index + 1} of ${shown.length}`,
      `Channel: ${label} (ID: ${m.channel})`,
      `From: Invented Person <invented@example.com> (ID: ${m.from}) ${m.bot ? " [BOT]" : ""}`,
      "Time: 2026-11-26 10:00:00 CET",
      ...(m.broken ? [] : [`Message_ts: ${m.ts}`]),
      `Permalink: [link](https://example.slack.com/archives/${m.channel}/p${m.ts.replace(".", "")}${thread})`,
      `Text: ${m.text ?? "(left out of the fixture)"}`,
      "---",
    );
  });
  const more = messages.length > offset + limit;
  return {
    results: lines.join("\n"),
    pagination_info: more ? `Next page: \`${String(offset + limit).padStart(8, "0")}\`` : "",
  };
}

function slack(args: Record<string, unknown>, state: World["slack"]) {
  const after = Number(args.after ?? 0);
  const me = state.me;
  const filters = String(args.filters ?? "");
  const channels = [...filters.matchAll(/in:<#([A-Z0-9]+)>/g)].map((m) => m[1]);
  const messages = state.messages.filter(
    (m) => Number(m.ts) >= after && (!channels.length || channels.includes(m.channel)),
  );
  const keywords = JSON.stringify(args.keywords ?? []);
  let picked: SlackMessage[] = [];
  if (filters === "to:me")
    picked = messages.filter((m) => m.channel.startsWith("D") && m.from !== me);
  else if (keywords === JSON.stringify([`<@${me}>`]))
    picked = messages.filter((m) => m.mentions?.includes(me));
  else if (filters.split(" ").includes(`from:<@${me}>`))
    picked = messages.filter((m) => m.from === me);
  else if (channels.length) picked = messages;
  const sign = args.sort_dir === "asc" ? 1 : -1;
  picked.sort((a, b) => sign * (Number(a.ts) - Number(b.ts)));
  return slackPage(picked, Number(args.limit ?? 20), Number(args.cursor ?? "0"));
}

/** The inbox category Linear files each notification type under. */
const CATEGORY: Record<string, string> = {
  issueAssignedToYou: "assignments",
  issueUnassignedFromYou: "assignments",
  issueStatusChanged: "statusChanges",
  issueNewComment: "commentsAndReplies",
  issueCommentMention: "mentions",
  issueMention: "mentions",
};
const teamId = (key: string) => `uuid-${key}`;

/**
 * One page of `items` from `skip`: at most the `limit` asked for, or the world's smaller
 * `page_size`. Issue lists leave `hasMore` out on their last page.
 */
function page<T>(items: T[], args: Record<string, unknown>, state: World["linear"]) {
  const offset = Number(args.skip ?? 0);
  const size = Math.min(Number(args.limit ?? 25), 50, state.page_size ?? Infinity);
  const shown = items.slice(offset, offset + size);
  const more = offset + size < items.length;
  return {
    items: shown,
    page: { offset, count: shown.length, ...(more ? { hasMore: true } : {}) },
  };
}

/** Only the fields a read selects, at every depth, beside the id Linear always gives. */
function selected(value: unknown, select: unknown): unknown {
  if (Array.isArray(value)) return value.map((item) => selected(item, select));
  if (typeof value !== "object" || value === null) return value;
  const entity = value as Record<string, unknown>;
  const fields = Object.entries((select ?? {}) as Record<string, true | { select: unknown }>).map(
    ([field, how]) => [field, how === true ? entity[field] : selected(entity[field], how.select)],
  );
  return Object.fromEntries([["id", entity.id], ...fields]);
}

/** A world ticket as Linear's issue entity. */
function entity(ticket: Partial<MineIssue & TeamIssue> & IssueDetail) {
  const { id, priority, assignee, assigneeId, project, projectId, relations, ...rest } = ticket;
  return {
    comments: [],
    ...rest,
    id: `uuid-${id}`,
    identifier: id,
    priority: priority?.name ?? "No priority",
    assignee:
      assignee || assigneeId ? { id: assigneeId ?? `u-${assignee}`, name: assignee ?? "Me" } : null,
    project: project ? { id: projectId ?? `p-${project}`, name: project } : null,
    relations: (relations?.blockedBy ?? []).flatMap((blocker) => [
      { relationType: "blockedBy", direction: "inbound", issue: { identifier: blocker.id } },
      { relationType: "related", direction: "outbound", issue: { identifier: "ENG-998" } },
    ]),
  };
}

type IssueQuery = {
  view: { type: string; teamId?: string };
  filter?: {
    assignee?: { $is: string };
    project?: { $is: string };
    statusType?: { $not: string[] };
  };
};

/** Lets `meanwhile` happen once the call it follows was answered. */
function moveOn(path: string, args: Record<string, unknown>): void {
  const now = world();
  const { meanwhile } = now.linear;
  const list = "filter" in args ? "assigned" : "team";
  const inbox = path.endsWith("ListInboxNotifications") ? String(args.categories ?? "inbox") : null;
  const kind = path.endsWith("ListIssues") ? list : inbox;
  if (meanwhile?.after !== kind) return;
  delete now.linear.meanwhile;
  Object.assign(now.linear, meanwhile.then);
  writeFileSync(join(FAKE, "world.json"), JSON.stringify(now));
}

function linear(path: string, args: Record<string, unknown>, state: World["linear"]) {
  if (path === "tools.linear.ListInboxNotifications") {
    // Each ticket shows only its newest item among the categories asked for.
    const categories = args.categories as string[] | undefined;
    const shown = new Set<string>();
    const visible = [...state.notifications]
      .sort((a, b) => (a.createdAt < b.createdAt ? 1 : -1))
      .filter((item) => !categories || categories.includes(CATEGORY[item.type] ?? "subscriptions"))
      .filter((item) => {
        const stack = /\/issue\/([A-Z]+-\d+)/.exec(item.url)?.[1] ?? item.id;
        return !shown.has(stack) && shown.add(stack);
      });
    const { items, page: at } = page(visible, args, state);
    return { page: at, notifications: items.map((item) => selected(item, args.select)) };
  }
  if (path === "tools.linear.ListIssues") {
    const { view, filter } = args as unknown as IssueQuery;
    const key = Object.keys(state.team).find((name) => teamId(name) === view.teamId);
    if (view.type === "Team" && key === undefined) throw new Error("no such team");
    const all: Partial<MineIssue & TeamIssue>[] =
      filter?.assignee?.$is === "current"
        ? state.mine.filter((issue) =>
            [key ?? "", state.subteam ?? key].some(
              (team) => !key || issue.id.startsWith(`${team}-`),
            ),
          )
        : [...(state.team[key ?? ""] ?? [])];
    const matching = all.filter(
      (issue) =>
        (!filter?.project || filter.project.$is === issue.projectId) &&
        !filter?.statusType?.$not.includes(issue.statusType ?? ""),
    );
    if (args.orderBy === "updatedAt")
      matching.sort((a, b) => String(b.updatedAt).localeCompare(String(a.updatedAt)));
    const { items, page: at } = page(matching, args, state);
    const issues = items.map((issue) =>
      selected(entity(issue as Partial<MineIssue & TeamIssue> & IssueDetail), args.select),
    );
    return { totalCount: matching.length, page: at, issues };
  }
  if (path === "tools.linear.RetrieveEntities") {
    // An entity Linear can't find is left out of the answer, without an error.
    const { entities, selectByType } = args as {
      entities: { type: string; id: string }[];
      selectByType?: Record<string, unknown>;
    };
    return {
      entities: entities.flatMap(({ type, id }) => {
        if (type === "Team")
          return id in state.team ? [{ id: teamId(id), key: id, entityName: type }] : [];
        if (world().unreadable?.includes(id)) return [];
        return [selected(entity(state.issues[id] ?? { id }), selectByType?.[type])];
      }),
    };
  }
  throw new Error(`the fake has no ${path}`);
}

type Call = { path: string; input: { input: Record<string, unknown> } };

/** `probe … call <body>`: answers each call in the body as Executor would. */
function probe(args: string[], project = false): void {
  const body: { calls: Call[] } = JSON.parse(args[1] ?? "{}");
  const state = world();
  const values = body.calls.map(({ path, input: { input } }) => {
    log("probe", { path, input });
    const app = path.split(".")[1] ?? "";
    const failure = state.fail?.[app];
    if (path === 'tools["azure-devops"].workItems.queryByWiql') {
      if (!project || process.cwd() !== FAKE || args[0] !== "call")
        throw new Error("wrong project route");
      return {
        path,
        ok: true,
        value: {
          workItems: state.boards
            ?.slice(0, Number(input.top))
            .map((id) => ({ id, url: "private-url" })),
          asOf: "now",
        },
      };
    }
    if (failure === "auth") {
      return {
        path,
        ok: false,
        error: { kind: "ToolFailure", message: "UNAUTHORIZED: sign in again" },
      };
    }
    if (failure) return { path, ok: false, error: { kind: "ToolFailure", message: failure } };
    const payload = path.endsWith("slack_read_thread")
      ? state.slack.messages.filter(
          (m) => m.channel === input.channel_id && (m.thread ?? m.ts) === input.message_ts,
        )
      : path.endsWith("slack_read_channel")
        ? state.slack.messages
            .filter(
              (m) =>
                m.channel === input.channel_id &&
                (!input.oldest || Number(m.ts) > Number(input.oldest)) &&
                (!input.latest || Number(m.ts) < Number(input.latest)),
            )
            .sort((a, b) => Number(b.ts) - Number(a.ts))
            .slice(0, Number(input.limit ?? 100))
        : app === "slack"
          ? slack(input, state.slack)
          : linear(path, input, state.linear);
    if (app === "linear") moveOn(path, input);
    return { path, ok: true, value: text(payload) };
  });
  console.log("executor_client: fake mapping");
  console.log(
    JSON.stringify({
      tool: "call",
      result: { structuredContent: { execution: { value: values } } },
    }),
  );
}

function gh(args: string[]): void {
  log("gh", args);
  const state = world();
  if (state.fail?.github) {
    process.stderr.write("HTTP 401: Bad credentials\n");
    process.exit(1);
  }
  const repo = state.github[args[args.indexOf("-R") + 1] ?? ""] ?? {};
  const [noun, verb] = args;
  if (noun === "pr" && verb === "view") {
    const pr = repo.mine?.find((p) => p.number === Number(args[2]));
    if (!pr) process.exit(1);
    console.log(JSON.stringify({ ...pr, state: "OPEN" }));
    return;
  }
  const out =
    noun === "release" && verb === "list"
      ? repo.releases
      : noun === "issue" && verb === "list"
        ? repo.issues
        : args.includes("--author")
          ? repo.mine
          : args.includes("--search")
            ? repo.requested
            : repo.open;
  console.log(JSON.stringify(out ?? []));
}

function t3(args: string[]): void {
  const all = world();
  const state = all.t3;
  const [noun, verb] = args;
  if (noun !== "thread") return;
  if (verb === "list") {
    console.log(
      JSON.stringify(state.threads.map(({ pendingRequestCount: _count, ...summary }) => summary)),
    );
  } else if (verb === "show") {
    log("show", args);
    const other = state.threads.find(
      (thread) =>
        thread.threadId === args[2] && args[2] !== (state.assistant?.threadId ?? "t-assistant"),
    );
    if (other) {
      console.log(
        JSON.stringify({
          thread: {
            pendingRequestCount: 0,
            ...other,
          },
          messages: [{ role: "assistant", text: state.context?.[other.threadId] ?? "" }],
        }),
      );
      return;
    }
    if (state.show_ms) Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, state.show_ms);
    if (state.assistant === null) {
      process.stderr.write("the thread is gone\n");
      process.exit(1);
    }
    const status = state.shows?.shift() ?? state.assistant.status;
    if (state.shows !== undefined) writeFileSync(join(FAKE, "world.json"), JSON.stringify(all));
    const messages = [{ role: "assistant", text: state.assistant.last }];
    console.log(JSON.stringify({ thread: { ...state.assistant, status }, messages }));
  } else if (verb === "send") {
    log("sent", { to: args[2], message: readFileSync(0, "utf8") });
    process.exit(state.send_code ?? 0);
  }
}

const [tool, ...rest] = process.argv.slice(2);
if (tool === "probe" && rest[0] === "project") probe(rest.slice(1), true);
else if (tool === "probe") probe(rest);
else if (tool === "gh") gh(rest);
else if (tool === "t3") t3(rest);
