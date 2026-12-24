/**
 * Reads the owner's messages from T3 Code's state database for /usage-review.
 * Writes one JSON line per owner message, typed by how it relates to the runs around it.
 * Each `--remote` names an SSH host whose own T3 Code state database is read by running this
 * script there; its rows carry that host as `machine`.
 *
 * Usage: extract.ts --out <file.jsonl> [--days 7 | --since <ISO>] [--db <path>] [--remote <host>]...
 */
import { DatabaseSync } from "node:sqlite";
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

export type Interaction = "request" | "steer" | "answer" | "unpaired";

export interface MenuOption {
  readonly letter: string;
  readonly text: string;
}

export type Ending =
  | { readonly kind: "options"; readonly options: readonly MenuOption[] }
  | { readonly kind: "next" | "done" | "none" };

export interface OwnerMessage {
  readonly messageId: string;
  readonly threadId: string;
  readonly project: string | null;
  /** SSH host the message was read from; absent for this machine's messages. */
  readonly machine?: string;
  readonly at: string;
  readonly interaction: Interaction;
  readonly text: string;
  /** Status of the run before an `unpaired` message, which left no final reply. */
  readonly previousRunStatus?: string;
  /** How the answered run's final assistant message ended; only on `answer`. */
  readonly ending?: Ending;
  readonly assistantWords?: number;
  /** Whether the answered run's final assistant message links a pull request; only on `answer`. */
  readonly replyLinksPr?: boolean;
}

const OPTION = /^\s*[-*]\s*\**`?([a-d])`?\s*(?:→|->)\s*(.*)$/i;
const PR_LINK = /github\.com\/[^\s/]+\/[^\s/]+\/pull\/\d+/;

export function stateDbPath(flag?: string): string {
  return flag ?? process.env.T3_STATE_DB ?? join(homedir(), ".t3", "userdata", "statev2.sqlite");
}

/** Reads the lettered options, plain next step, or Done from a reply's last lines. */
export function endingOf(reply: string): Ending {
  const tail = reply.split("\n").slice(-25);
  // Options count only under the menu's own `**Next**` heading, not any lettered list nearby.
  const heading = tail.findLastIndex((line) => /^\s*\*\*Next\*\*\s*$/.test(line));
  const options = (heading < 0 ? [] : tail.slice(heading + 1)).flatMap((line) => {
    const match = line.match(OPTION);
    if (!match) return [];
    const text = match[2].replace(/\*\*|`|·\s*_recommended_/g, "").trim();
    return [{ letter: match[1].toLowerCase(), text }];
  });
  if (options.length > 0) return { kind: "options", options };
  const joined = tail.join("\n");
  if (/\*\*Next\*\*:/.test(joined)) return { kind: "next" };
  if (/^\s*\**Done\b/m.test(joined)) return { kind: "done" };
  return { kind: "none" };
}

interface MessageRow {
  id: string;
  threadId: string;
  project: string | null;
  at: string;
  runId: string | null;
  text: string;
}

interface RunRow {
  runId: string;
  status: string;
  completedAt: string | null;
}

/**
 * Owner messages are typed by message provenance, whatever created the thread: the owner wrote
 * them in the web or mobile client, outside subagent and delegated-task threads. The window
 * applies to message time, so older threads still active in it count. T3 Code marks the `/compact`
 * it sends by itself with `idleCompaction`: that is no owner message, and its run, which writes no
 * reply, is skipped when pairing the next message with the reply it answers.
 */
export function extract(db: DatabaseSync, since: string): OwnerMessage[] {
  const messages = db
    .prepare(
      `select m.message_id id, m.thread_id threadId, p.title project, m.created_at at, m.run_id runId,
              json_extract(m.payload_json, '$.text') text
       from orchestration_v2_projection_messages m
       join orchestration_v2_projection_threads t on t.thread_id = m.thread_id
       left join projection_projects p on p.project_id = t.project_id
       where m.role = 'user' and m.created_at >= ?
         and json_extract(m.payload_json, '$.createdBy') = 'user'
         and json_extract(m.payload_json, '$.creationSource') in ('web', 'mobile')
         and json_extract(m.payload_json, '$.idleCompaction') is null
         and t.deleted_at is null
         and coalesce(json_extract(t.payload_json, '$.lineage.relationshipToParent'), '') <> 'subagent'
         and t.thread_id not like 'thread:delegated-task:%'
         and coalesce(json_extract(t.payload_json, '$.lineage.rootThreadId'), '') not like 'thread:delegated-task:%'
       order by m.thread_id, m.created_at, m.message_id`,
    )
    .all(since) as unknown as MessageRow[];
  // A message starts the run that names it; one sent while a run is active joins that run instead.
  const startedBy = db.prepare(
    `select json_extract(payload_json, '$.userMessageId') = ? started
     from orchestration_v2_projection_runs where run_id = ?`,
  );
  const previousRun = db.prepare(
    `select r.run_id runId, r.status, r.completed_at completedAt
     from orchestration_v2_projection_runs r
     left join orchestration_v2_projection_messages m
       on m.message_id = json_extract(r.payload_json, '$.userMessageId')
     where r.thread_id = ? and r.requested_at <= ?
       and coalesce(json_extract(r.payload_json, '$.userMessageId'), '') <> ?
       and json_extract(m.payload_json, '$.idleCompaction') is null
     order by r.ordinal desc limit 1`,
  );
  const finalReply = db.prepare(
    `select json_extract(payload_json, '$.text') text from orchestration_v2_projection_messages
     where run_id = ? and role = 'assistant' order by created_at desc, message_id desc limit 1`,
  );

  return messages.map((message) => {
    const base = {
      messageId: message.id,
      threadId: message.threadId,
      project: message.project,
      at: message.at,
      text: message.text ?? "",
    };
    const own = message.runId
      ? (startedBy.get(message.id, message.runId) as { started: number | null } | undefined)
      : undefined;
    if (own && !own.started) return { ...base, interaction: "steer" };
    const run = previousRun.get(message.threadId, message.at, message.id) as RunRow | undefined;
    if (!run) return { ...base, interaction: "request" };
    if (run.completedAt === null || run.completedAt > message.at)
      return { ...base, interaction: "steer" };
    const reply = (finalReply.get(run.runId) as { text: string | null } | undefined)?.text;
    if (!reply) return { ...base, interaction: "unpaired", previousRunStatus: run.status };
    return {
      ...base,
      interaction: "answer",
      ending: endingOf(reply),
      assistantWords: reply.split(/\s+/).filter(Boolean).length,
      replyLinksPr: PR_LINK.test(reply),
    };
  });
}

export type Ssh = (host: string, command: string, input?: string) => string;

export const ssh: Ssh = (host, command, input) =>
  execFileSync("ssh", ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15", host, command], {
    input,
    encoding: "utf8",
    maxBuffer: 1 << 30,
  });

/** Runs this script on `host` against that machine's state database, with the same window. */
export function extractRemote(host: string, since: string, run: Ssh = ssh): OwnerMessage[] {
  const script = readFileSync(fileURLToPath(import.meta.url), "utf8");
  const output = run(
    host,
    `dir=$(mktemp -d "\${TMPDIR:-/tmp}/usage-review.XXXXXX") && trap 'rm -rf "$dir"' EXIT && cat > "$dir/extract.ts" && ` +
      `node "$dir/extract.ts" --since ${since} --out "$dir/messages.jsonl" >&2 && cat "$dir/messages.jsonl"`,
    script,
  );
  return output
    .split("\n")
    .filter(Boolean)
    .map((line) => ({ ...(JSON.parse(line) as OwnerMessage), machine: host }));
}

/** This machine's owner messages followed by each remote host's. */
export function extractAll(
  db: DatabaseSync,
  since: string,
  remotes: readonly string[],
  run: Ssh = ssh,
): OwnerMessage[] {
  return [...extract(db, since), ...remotes.flatMap((host) => extractRemote(host, since, run))];
}

/** Counts rows per key, starting each of `keys` at zero so an empty group still shows. */
export function countBy<T>(
  rows: readonly T[],
  key: (row: T) => string,
  keys: readonly string[] = [],
): Record<string, number> {
  const counts: Record<string, number> = Object.fromEntries(keys.map((k) => [k, 0]));
  for (const row of rows) counts[key(row)] = (counts[key(row)] ?? 0) + 1;
  return counts;
}

if (import.meta.main) {
  const { values } = parseArgs({
    options: {
      days: { type: "string", default: "7" },
      since: { type: "string" },
      db: { type: "string" },
      out: { type: "string" },
      remote: { type: "string", multiple: true, default: [] },
    },
  });
  if (!values.out)
    throw new Error(
      "usage: extract.ts --out <file.jsonl> [--days 7 | --since <ISO>] [--db <path>] [--remote <host>]...",
    );
  // Stored times are all UTC with milliseconds, so the window compares as text in that form.
  const since = new Date(
    values.since ?? Date.now() - Number(values.days) * 86_400_000,
  ).toISOString();
  const db = new DatabaseSync(stateDbPath(values.db), { readOnly: true, timeout: 5_000 });
  try {
    const rows = extractAll(db, since, values.remote);
    mkdirSync(dirname(values.out), { recursive: true });
    writeFileSync(values.out, rows.map((row) => JSON.stringify(row)).join("\n") + "\n");
    console.log(
      JSON.stringify({
        since,
        messages: rows.length,
        threads: new Set(rows.map((r) => r.threadId)).size,
        ...countBy(rows, (row) => row.interaction),
        machines: countBy(rows, (row) => row.machine ?? "local", ["local", ...values.remote]),
      }),
    );
  } finally {
    db.close();
  }
}
