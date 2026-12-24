import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { test } from "node:test";

import { countBy, endingOf, extract, extractAll } from "./extract.ts";
import {
  classify,
  followUp,
  metrics,
  phraseCandidates,
  pickedLetter,
  rateOf,
  type Contract,
} from "./metrics.ts";
import {
  projectTitleRules,
  remoteProjectTitles,
  scan,
  scanLog,
  type Rules,
} from "./public-check.ts";

/** A state database with only the columns the scripts read. */
function fixture() {
  const db = new DatabaseSync(":memory:");
  db.exec(`
    create table projection_projects (project_id text, title text);
    create table orchestration_v2_projection_threads (thread_id text, project_id text, deleted_at text, payload_json text);
    create table orchestration_v2_projection_runs (run_id text, thread_id text, ordinal integer, status text, requested_at text, completed_at text, payload_json text);
    create table orchestration_v2_projection_messages (message_id text, thread_id text, run_id text, role text, created_at text, payload_json text);
    insert into projection_projects values ('p', 'demo');
  `);
  const thread = (id: string, lineage: string | null = null, createdBy = "user") =>
    db
      .prepare("insert into orchestration_v2_projection_threads values (?, 'p', null, ?)")
      .run(id, JSON.stringify({ createdBy, lineage: { relationshipToParent: lineage } }));
  const run = (
    id: string,
    threadId: string,
    status: string,
    at: string,
    done: string | null,
    userMessageId: string,
  ) =>
    db
      .prepare("insert into orchestration_v2_projection_runs values (?, ?, ?, ?, ?, ?, ?)")
      .run(id, threadId, Number(id.slice(1)), status, at, done, JSON.stringify({ userMessageId }));
  const message = (
    id: string,
    threadId: string,
    runId: string | null,
    role: string,
    at: string,
    text: string,
    source = "web",
    createdBy = role === "user" ? "user" : "agent",
    idleCompaction?: "onReturn" | "beforeCacheExpires",
  ) =>
    db
      .prepare("insert into orchestration_v2_projection_messages values (?, ?, ?, ?, ?, ?)")
      .run(
        id,
        threadId,
        runId,
        role,
        at,
        JSON.stringify({ text, createdBy, creationSource: source, idleCompaction }),
      );
  return { db, thread, run, message };
}

const MENU =
  "Done the thing.\n\n**Next**\n\n- **`a` → watch #1** · _recommended_\n- `b` → /babysit-and-ship #1";

test("owner messages are typed as request, answer, steer, and unpaired", () => {
  const { db, thread, run, message } = fixture();
  thread("t");
  run("r1", "t", "completed", "2026-11-01T10:00:00Z", "2026-11-01T10:05:00Z", "u1");
  message("u1", "t", "r1", "user", "2026-11-01T10:00:00Z", "build it");
  message("a1", "t", "r1", "assistant", "2026-11-01T10:04:00Z", MENU);
  run("r2", "t", "completed", "2026-11-01T10:06:00Z", "2026-11-01T10:20:00Z", "u2");
  message("u2", "t", "r2", "user", "2026-11-01T10:06:00Z", "b");
  message("u3", "t", "r2", "user", "2026-11-01T10:10:00Z", "also update the docs");
  run("r4", "t", "cancelled", "2026-11-01T10:21:00Z", "2026-11-01T10:22:00Z", "u4");
  message("u4", "t", "r4", "user", "2026-11-01T10:21:00Z", "stop");
  run("r5", "t", "completed", "2026-11-01T10:30:00Z", "2026-11-01T10:31:00Z", "u5");
  message("u5", "t", "r5", "user", "2026-11-01T10:30:00Z", "try again");

  const rows = extract(db, "2026-11-01T00:00:00Z");
  assert.deepEqual(
    rows.map((r) => [r.messageId, r.interaction]),
    [
      ["u1", "request"],
      ["u2", "answer"],
      ["u3", "steer"],
      ["u4", "unpaired"],
      ["u5", "unpaired"],
    ],
  );
  assert.equal(rows[1].ending?.kind, "options");
  assert.equal(
    rows[3].previousRunStatus,
    "completed",
    "a finished run without a reply is never paired with an older one",
  );
  assert.equal(rows[4].previousRunStatus, "cancelled");
});

test("a compaction T3 starts by itself is no owner message, and the message after it answers the reply before it", () => {
  const { db, thread, run, message } = fixture();
  thread("t");
  run("r1", "t", "completed", "2026-11-01T10:00:00Z", "2026-11-01T10:05:00Z", "u1");
  message("u1", "t", "r1", "user", "2026-11-01T10:00:00Z", "build it");
  message("a1", "t", "r1", "assistant", "2026-11-01T10:04:00Z", MENU);
  // T3 compacts as the owner returns, so their message lands while that run is active.
  run("r2", "t", "completed", "2026-11-01T12:00:00Z", "2026-11-01T12:01:00Z", "c2");
  message("c2", "t", "r2", "user", "2026-11-01T12:00:00Z", "/compact", "web", "user", "onReturn");
  run("r3", "t", "completed", "2026-11-01T12:00:01Z", "2026-11-01T12:05:00Z", "u3");
  message("u3", "t", "r3", "user", "2026-11-01T12:00:01Z", "b");
  message("a3", "t", "r3", "assistant", "2026-11-01T12:04:00Z", MENU);
  // It also compacts an idle thread before the cache expires.
  run("r4", "t", "completed", "2026-11-01T12:55:00Z", "2026-11-01T12:56:00Z", "c4");
  message(
    "c4",
    "t",
    "r4",
    "user",
    "2026-11-01T12:55:00Z",
    "/compact",
    "server",
    "agent",
    "beforeCacheExpires",
  );
  run("r5", "t", "completed", "2026-11-01T13:30:00Z", "2026-11-01T13:31:00Z", "u5");
  // One the owner types stays theirs, and its run counts as the one before the next message.
  message("u5", "t", "r5", "user", "2026-11-01T13:30:00Z", "/compact");
  run("r6", "t", "completed", "2026-11-01T14:00:00Z", "2026-11-01T14:01:00Z", "u6");
  message("u6", "t", "r6", "user", "2026-11-01T14:00:00Z", "a");

  assert.deepEqual(
    extract(db, "2026-11-01T00:00:00Z").map((r) => [r.messageId, r.interaction, r.ending?.kind]),
    [
      ["u1", "request", undefined],
      ["u3", "answer", "options"],
      ["u5", "answer", "options"],
      ["u6", "unpaired", undefined],
    ],
  );
});

test("the corpus keeps owner messages in agent-created roots and drops subagents and server messages", () => {
  const { db, thread, message } = fixture();
  thread("root-by-agent", null, "agent");
  thread("child", "subagent");
  message("keep", "root-by-agent", null, "user", "2026-11-01T10:00:00Z", "hi");
  message("sub", "child", null, "user", "2026-11-01T10:00:00Z", "hi");
  message("prompt", "root-by-agent", null, "user", "2026-11-01T10:01:00Z", "scheduled", "server");
  message("old", "root-by-agent", null, "user", "2026-10-01T10:00:00Z", "hi");
  assert.deepEqual(
    extract(db, "2026-10-15T00:00:00Z").map((r) => r.messageId),
    ["keep"],
  );
});

/** An `ssh` that runs the remote command in a local shell, against a copy of `db` per host. */
function fakeSsh(dbs: Record<string, DatabaseSync>) {
  const dir = mkdtempSync(join(tmpdir(), "usage-review-"));
  const remoteTmp = join(dir, "tmp");
  mkdirSync(remoteTmp);
  for (const [host, db] of Object.entries(dbs)) db.exec(`vacuum into '${join(dir, host)}.sqlite'`);
  const run = (host: string, command: string, input?: string) =>
    execFileSync("bash", ["-c", command], {
      input,
      encoding: "utf8",
      env: { ...process.env, T3_STATE_DB: `${join(dir, host)}.sqlite`, TMPDIR: remoteTmp },
    });
  return { run, remoteTmp, cleanup: () => rmSync(dir, { recursive: true, force: true }) };
}

test("each remote machine's messages come back over ssh with the same window, tagged with its host", () => {
  const local = fixture();
  local.thread("l");
  local.message("here", "l", null, "user", "2026-11-02T09:00:00Z", "hi");
  const busy = fixture();
  busy.thread("t");
  busy.message("new", "t", null, "user", "2026-11-02T10:00:00Z", "hi");
  busy.message("old", "t", null, "user", "2026-10-01T10:00:00Z", "hi");
  const ssh = fakeSsh({ busy: busy.db, idle: fixture().db });
  try {
    const rows = extractAll(local.db, "2026-11-01T00:00:00.000Z", ["busy", "idle"], ssh.run);
    assert.deepEqual(
      rows.map((r) => [r.messageId, r.machine]),
      [
        ["here", undefined],
        ["new", "busy"],
      ],
    );
    assert.deepEqual(
      countBy(rows, (r) => r.machine ?? "local", ["local", "busy", "idle"]),
      { local: 1, busy: 1, idle: 0 },
      "a host with no messages still shows",
    );
    assert.deepEqual(readdirSync(ssh.remoteTmp), [], "the remote copy of the messages is removed");
  } finally {
    ssh.cleanup();
  }
});

test("a remote machine's project titles and its host name are private", () => {
  const remote = fixture();
  remote.db.exec("insert into projection_projects values ('q', 'Server Only Client')");
  const ssh = fakeSsh({ server: remote.db });
  try {
    assert.deepEqual(projectTitleRules(remoteProjectTitles("server", ssh.run), "skills"), [
      "demo",
      "server only client",
    ]);
  } finally {
    ssh.cleanup();
  }
});

test("endings read options, a plain next step, and Done", () => {
  const menu = endingOf(MENU);
  assert.equal(menu.kind, "options");
  assert.deepEqual(menu.kind === "options" && menu.options.map((o) => o.letter), ["a", "b"]);
  assert.equal(endingOf("**Next**: I'll report when CI finishes.").kind, "next");
  assert.equal(endingOf("**Done**. Nothing open.").kind, "done");
});

test("picked letters come from bare letters, tweaks, and option phrasing", () => {
  assert.equal(pickedLetter("a"), "a");
  assert.equal(pickedLetter("B, but keep the name"), "b");
  assert.equal(pickedLetter("Do option A, then merge"), "a");
  assert.equal(pickedLetter("add a test"), null);
  assert.equal(pickedLetter("A small tweak to the copy"), null);
});

const contract: Contract = {
  rule: "babysit-b",
  opportunity: { offered: "babysit-and-ship" },
  success: { picked: "babysit-and-ship" },
  direction: "up",
};

test("a follow-up rate counts picks among the menus that offered the option", () => {
  const row = (text: string) => ({
    messageId: text,
    threadId: "t",
    project: null,
    at: "",
    interaction: "answer" as const,
    text,
    ending: endingOf(MENU),
  });
  assert.deepEqual(rateOf(contract, [row("b"), row("a"), row("my own words")]), {
    numerator: 1,
    opportunities: 3,
  });
});

test("predicates also match a pattern, the message type, the project, and a PR link in the reply", () => {
  const pr =
    "Opened https://github.com/christofferbergj/agent-skills/pull/12 as a draft.\n\n" + MENU;
  const { db, thread, run, message } = fixture();
  thread("t");
  run("r1", "t", "completed", "2026-11-01T10:00:00Z", "2026-11-01T10:05:00Z", "u1");
  message("u1", "t", "r1", "user", "2026-11-01T10:00:00Z", "build it");
  message("a1", "t", "r1", "assistant", "2026-11-01T10:04:00Z", pr);
  run("r2", "t", "completed", "2026-11-01T10:06:00Z", "2026-11-01T10:20:00Z", "u2");
  message("u2", "t", "r2", "user", "2026-11-01T10:06:00Z", "Was this verified in the browser?");
  message("a2", "t", "r2", "assistant", "2026-11-01T10:19:00Z", MENU);
  run("r3", "t", "completed", "2026-11-01T10:21:00Z", "2026-11-01T10:30:00Z", "u3");
  message("u3", "t", "r3", "user", "2026-11-01T10:21:00Z", "a");
  const rows = extract(db, "2026-11-01T00:00:00Z");
  assert.deepEqual(
    rows.map((r) => r.replyLinksPr),
    [undefined, true, false],
  );

  const verifiedAsk: Contract = {
    rule: "pr-verified-ask",
    opportunity: { interaction: "answer", replyLinksPr: true, project: "DEMO" },
    success: { matches: "verif|screenshot|browser" },
    direction: "down",
  };
  assert.deepEqual(rateOf(verifiedAsk, rows), { numerator: 1, opportunities: 1 });
  assert.deepEqual(rateOf({ ...verifiedAsk, opportunity: { replyLinksPr: false } }, rows), {
    numerator: 0,
    opportunities: 1,
  });
  const opportunities = (opportunity: Contract["opportunity"]) =>
    rateOf({ ...verifiedAsk, opportunity }, rows).opportunities;
  assert.equal(opportunities({ interaction: "request" }), 1);
  assert.equal(opportunities({ project: "elsewhere" }), 0);
});

test("follow-ups need minimum exposure and five points either way", () => {
  assert.equal(
    classify(contract, { numerator: 5, opportunities: 10 }, { numerator: 0, opportunities: 40 }),
    "insufficient-exposure",
  );
  assert.equal(
    classify(contract, { numerator: 8, opportunities: 40 }, { numerator: 4, opportunities: 40 }),
    "moved",
  );
  assert.equal(
    classify(contract, { numerator: 4, opportunities: 40 }, { numerator: 8, opportunities: 40 }),
    "wrong-way",
  );
  assert.equal(
    classify(contract, { numerator: 5, opportunities: 40 }, { numerator: 4, opportunities: 40 }),
    "unchanged",
  );
});

test("phrase candidates need enough messages across enough threads", () => {
  const rows = Array.from({ length: 12 }, (_, i) => ({
    messageId: `m${i}`,
    threadId: `t${i % 6}`,
    project: null,
    at: "",
    interaction: "request" as const,
    text: "please merge it when CI is green",
  }));
  const phrases = phraseCandidates(rows).map((c) => c.phrase);
  assert.ok(phrases.includes("merge it when ci"));
  assert.ok(
    !phrases.includes("merge it"),
    "a shorter phrase inside a longer one with the same count is dropped",
  );
  assert.deepEqual(phraseCandidates(rows.slice(0, 9)), []);
});

const rules: Rules = {
  allowedRepos: new Set(["christofferbergj/agent-skills", "mattpocock/skills"]),
  projectTitles: ["acme-portal"],
  privateNames: ["jane doe"],
};

test("the public check rejects each private identifier class by position only", () => {
  const text = [
    "see https://github.com/acme/secret-repo/pull/3",
    "fixes DEV-1234",
    "ask someone@acme.io",
    "in Acme-Portal today",
    "per Jane Doe",
  ].join("\n");
  assert.deepEqual(scan(text, "pr-body", rules), [
    { class: "github-url", where: "pr-body:1" },
    { class: "ticket-id", where: "pr-body:2" },
    { class: "email", where: "pr-body:3" },
    { class: "project-title", where: "pr-body:4" },
    { class: "private-name", where: "pr-body:5" },
  ]);
});

test("the public check allows upstream attribution, this repository, and standards ids", () => {
  const text =
    "from https://github.com/mattpocock/skills and https://github.com/christofferbergj/agent-skills/pull/60, UTF-8, ISO-8601, noreply@example.com";
  assert.deepEqual(scan(text, "file", rules), []);
});

test("a follow-up waits until the change is live and compares with the frozen baseline", () => {
  const row = (text: string, at: string) => ({
    messageId: text + at,
    threadId: "t",
    project: null,
    at,
    interaction: "answer" as const,
    text,
    ending: endingOf(MENU),
  });
  const rows = [
    ...Array.from({ length: 30 }, (_, i) => row(i < 6 ? "b" : "a", "2026-11-01T00:00:00.000Z")),
    ...Array.from({ length: 30 }, (_, i) => row(i < 15 ? "b" : "a", "2026-11-09T00:00:00.000Z")),
  ];
  const shipped = { ...contract, baseline: { numerator: 6, opportunities: 30 } };
  assert.equal(
    followUp(shipped, rows),
    "insufficient-exposure",
    "not live until measureFrom is set",
  );
  assert.equal(followUp({ ...shipped, measureFrom: "2026-11-08T00:00:00.000Z" }, rows), "moved");
  assert.equal(
    followUp({ ...contract, measureFrom: "2026-11-08T00:00:00.000Z" }, rows),
    "insufficient-exposure",
    "no frozen baseline",
  );
});

test("the public check reads every pushed commit, its paths, and binaries", () => {
  const log = [
    "\u0000COMMIT 1111111aaaa\nAdd notes\n\u0000",
    "diff --git a/notes.txt b/notes.txt",
    "--- /dev/null",
    "+++ b/notes.txt",
    "@@ -0,0 +1,2 @@",
    "+see ENG-321 later",
    "+++ not a header DEV-9",
    "diff --git a/x/OPS-456.md b/x/OPS-456.md",
    "@@ -0,0 +1 @@",
    "+hello",
    "diff --git a/shot.bin b/shot.bin",
    "Binary files /dev/null and b/shot.bin differ",
    "\u0000COMMIT 2222222bbbb\nRemove notes\n\nRefs ENG-999\n\u0000",
    "diff --git a/notes.txt b/notes.txt",
    "@@ -1,2 +0,0 @@",
    "-see ENG-321 later",
  ].join("\n");
  assert.deepEqual(scanLog(log, rules), [
    { class: "ticket-id", where: "notes.txt:1@1111111" },
    { class: "ticket-id", where: "notes.txt:2@1111111" },
    { class: "binary-file", where: "shot.bin@1111111" },
    { class: "ticket-id", where: "commit 2222222:3" },
  ]);
});

test("the public check decodes URLs, reads git remotes, and finds names split across lines", () => {
  assert.deepEqual(scan("https://github.com%2Facme%2Fsecret", "f", rules), [
    { class: "github-url", where: "f:1" },
  ]);
  assert.deepEqual(
    scan("git@github.com:christofferbergj/agent-skills.git and github.com/mattpocock", "f", rules),
    [],
  );
  assert.deepEqual(scan("ask Jane\nDoe today", "f", rules), [
    { class: "private-name", where: "f:across lines" },
  ]);
});

test("the public check reads full-width and percent-encoded hosts and decomposed names", () => {
  assert.deepEqual(scan("https://github%2ecom/acme/secret", "f", rules), [
    { class: "github-url", where: "f:1" },
  ]);
  assert.deepEqual(scan("https://Ｇｉｔｈｕｂ.com/acme/secret", "f", rules), [
    { class: "github-url", where: "f:1" },
  ]);
  const named: Rules = { ...rules, privateNames: ["josé vega"] };
  assert.deepEqual(scan("per José Vega", "f", named), [{ class: "private-name", where: "f:1" }]);
});

test("a letter after a verb is a pick only when nothing follows it, and five points is a move", () => {
  assert.equal(pickedLetter("Do a review instead of merging"), null);
  assert.equal(pickedLetter("do b"), "b");
  assert.equal(pickedLetter("Go with c, then ship"), "c");
  assert.equal(
    classify(contract, { numerator: 7, opportunities: 60 }, { numerator: 4, opportunities: 60 }),
    "moved",
  );
  assert.equal(
    classify(
      { ...contract, direction: "down" },
      { numerator: 4, opportunities: 60 },
      { numerator: 7, opportunities: 60 },
    ),
    "moved",
  );
});

test("the median of an even sample averages the middle pair", () => {
  const row = (assistantWords: number) => ({
    messageId: String(assistantWords),
    threadId: "t",
    project: null,
    at: "",
    interaction: "answer" as const,
    text: "a",
    assistantWords,
  });
  assert.equal(metrics([row(10), row(20)]).medianAssistantWords, 15);
});

test("delegated-task threads and their forks stay out of the corpus", () => {
  const { db, message } = fixture();
  const insert = db.prepare(
    "insert into orchestration_v2_projection_threads values (?, 'p', null, ?)",
  );
  insert.run("thread:delegated-task:legacy", JSON.stringify({ lineage: {} }));
  insert.run(
    "fork",
    JSON.stringify({
      lineage: { relationshipToParent: "fork", rootThreadId: "thread:delegated-task:x" },
    }),
  );
  message("m1", "thread:delegated-task:legacy", null, "user", "2026-11-01T10:00:00Z", "hi");
  message("m2", "fork", null, "user", "2026-11-01T10:00:00Z", "hi");
  assert.deepEqual(extract(db, "2026-10-01T00:00:00Z"), []);
});

test("a lettered list outside the Next menu is not a menu", () => {
  assert.equal(
    endingOf("Keys:\n- `a` → first\n- `b` → second\n\n**Done**. Nothing open.").kind,
    "done",
  );
});

test("extensions and confusion list their message ids", () => {
  const row = (messageId: string, text: string) => ({
    messageId,
    threadId: "t",
    project: null,
    at: "",
    interaction: "answer" as const,
    text,
    ending: endingOf(MENU),
  });
  const result = metrics([
    row("m1", "a, then merge it when green"),
    row("m2", "?"),
    row("m3", "b"),
  ]);
  assert.deepEqual(result.extensions.merge, ["m1"]);
  assert.deepEqual(result.confusion, ["m2"]);
});

test("a stray percent sign doesn't stop the decoding of an encoded host", () => {
  assert.deepEqual(scan("https://github%2ecom/acme/secret (100% done)", "f", rules), [
    { class: "github-url", where: "f:1" },
  ]);
});

test("a binary file in the log is a hit for a person to check", () => {
  const log = [
    "\u0000COMMIT 3333333cccc\nAdd image\n\u0000",
    "diff --git a/shot.png b/shot.png",
    "new file mode 100644",
    "Binary files /dev/null and b/shot.png differ",
  ].join("\n");
  assert.deepEqual(scanLog(log, rules), [{ class: "binary-file", where: "shot.png@3333333" }]);
});
