import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { Org, linearTime, slackTs, utc } from "./helpers.ts";

function activate(org: Org, important = false) {
  const cmd = join(org.fake, "judge");
  writeFileSync(
    cmd,
    `#!/bin/sh
input=$(cat)
case "$input" in
  *request-withdrawn*) echo QUIET ;;
  *private-approval*) echo APPROVE ;;
  *private-build-error*) echo PROVIDE ;;
  *private-impact*) echo DISRUPTION ;;
  *private-failure*) echo broken >&2; exit 1 ;;
  *private-underway*) echo QUIET ;;
  *) exit 2 ;;
esac
`,
    { mode: 0o700 },
  );
  org.writeProfile((p) => {
    const classifier = { codex: cmd, model: "fixture" };
    if (important) p.notifications = { mode: "actions_and_important", ...classifier };
    else p.action_only = classifier;
    const slack = p.sources.find((s) => s.kind === "slack");
    (slack?.tools as string[]).push(
      "tools.slack.mcp.slack_read_thread",
      "tools.slack.mcp.slack_read_channel",
    );
  });
}

test("timer privately acknowledges the overview, ongoing verification, and draft CI; asks for real approval", (t) => {
  const org = new Org(t);
  activate(org);
  org.scan("08:30");
  const timer = org.cli(["scan"], utc("09:00"));
  assert.equal(timer.code, 0, timer.stderr);
  assert.deepEqual(org.sent(), []);
  assert.equal(org.pending().meta.overview_on, "2026-11-26");
  const thread = org.world.t3.threads.find((s) => s.threadId === "t-other")!;
  thread.status = "waiting";
  org.world.t3.context = {
    "t-other": "private-underway: layout verification and review still running",
  };
  org.save();
  thread.blockedOnThreadWait = true;
  org.save();
  org.scan("09:15");
  thread.blockedOnThreadWait = false;
  org.save();
  org.scan("09:20");
  const pr = org.world.github["example/web"]!.mine![0]!;
  pr.isDraft = true;
  pr.statusCheckRollup = [
    { name: "private-underway: draft guard", status: "COMPLETED", conclusion: "FAILURE" },
  ];
  org.save();
  org.scan("09:30");
  assert.deepEqual(org.sent(), []);
  assert.equal(org.pending().sent, null);
  assert.deepEqual(org.pending().meta.deltas, {});
  thread.itemCount++;
  org.world.t3.context["t-other"] = "private-approval: approve the release?";
  org.save();
  const report = org.cli(["scan"], utc("09:45"));
  assert.equal(report.code, 0, report.stderr);
  assert.match(org.lastSent()!.message, /Give or decline approval at t3:t-other/);
  assert.doesNotMatch(
    org.stateText() + report.stderr + report.stdout + JSON.stringify(org.sent()),
    /private-approval|private-underway/,
  );
  org.deliver();
  pr.isDraft = false;
  pr.statusCheckRollup[0]!.name = "private-build-error: typecheck";
  org.save();
  org.scan("10:00");
  assert.match(org.lastSent()!.message, /Resolve the failing check at example\/web#11/);
});

test("a legacy retry rechecks Slack privately; an unavailable check costs no send try", (t) => {
  const org = new Org(t);
  org.startDay();
  org.world.slack.messages.push({
    from: "U1",
    channel: "DASK",
    ts: slackTs("09:10"),
    text: "private-failure",
  });
  org.save();
  org.scan("10:00");
  const old = org.pending().sent!;
  assert.equal(old.items[0]?.kind, "slack.waiting");
  activate(org);
  org.scan("11:00", { code: 1 });
  assert.deepEqual(org.pending().sent?.tries, old.tries);
  assert.equal(org.sent().length, 2);
  org.world.slack.messages.at(-1)!.text = "private-underway";
  org.save();
  org.scan("11:15");
  assert.equal(org.sent().length, 2);
  assert.equal(org.pending().sent, null);
  org.world.slack.messages.push({
    from: "U2",
    channel: "DASK",
    ts: slackTs("11:20"),
    text: "private-approval",
  });
  org.save();
  org.scan("12:00");
  assert.match(org.lastSent()!.message, /Give or decline approval at slack:DASK/);
});

test("an outstanding T3 human request supersedes a machine wait at the same item count", (t) => {
  const org = new Org(t);
  activate(org);
  org.scan("08:30");
  const thread = org.world.t3.threads.find((s) => s.threadId === "t-other")!;
  Object.assign(thread, { status: "waiting", blockedOnThreadWait: true, pendingRequestCount: 0 });
  org.save();
  org.scan("09:00");
  assert.deepEqual(org.sent(), []);
  org.world.t3.context = { "t-other": "Approve A?" };
  thread.pendingRequestCount = 1;
  org.save();
  org.scan("09:15");
  assert.match(org.lastSent()!.message, /Answer the pending request at t3:t-other/);
  org.deliver();
  thread.itemCount++;
  org.save();
  org.scan("09:30");
  assert.equal(org.sent().length, 1);
  org.world.t3.context["t-other"] = "Approve B?";
  thread.itemCount++;
  const broken = { ...thread, threadId: "t-unreadable" };
  org.world.t3.threads.push(broken);
  const cli = join(org.fake, "bin", "t3");
  writeFileSync(
    cli,
    readFileSync(cli, "utf8").replace(
      "exec ",
      'if [ "$2" = show ] && [ "$3" = t-unreadable ]; then exit 1; fi\nexec ',
    ),
  );
  org.save();
  org.scan("09:45");
  assert.equal(org.sent().length, 2);
  assert.match(org.lastSent()!.message, /Answer the pending request at t3:t-other/);
  const health = org.snapshot().health.t3;
  assert.ok(health?.ok);
  assert.match(health.note ?? "", /waiting threads unreadable/);
});

test("a later top-level DM withdraws an earlier approval before delivery", (t) => {
  const org = new Org(t);
  activate(org);
  org.scan("08:30");
  org.world.slack.messages.push(
    { from: "U1", channel: "DASK", ts: slackTs("09:05"), text: "private-approval" },
    { from: "U1", channel: "DASK", ts: slackTs("09:07"), text: "request-withdrawn" },
  );
  org.save();
  org.scan("10:00");
  assert.deepEqual(org.sent(), []);
});

test("an issue-body approval reaches the user while a reassigned ticket stays quiet", (t) => {
  const org = new Org(t);
  activate(org);
  org.scan("08:30");
  org.note("body", "issueMention", "ENG-101", linearTime("09:05"));
  org.note("given", "issueAssignedToYou", "ENG-102", linearTime("09:07"));
  Object.assign(org.world.linear.issues["ENG-101"]!, { description: "private-approval" });
  Object.assign(org.world.linear.issues["ENG-102"]!, {
    assigneeId: "another-person",
    statusType: "started",
  });
  org.save();
  org.scan("10:00");
  const wake = org.lastSent()!.message;
  assert.match(wake, /Give or decline approval at ENG-101/);
  assert.doesNotMatch(wake, /ENG-102|private-approval/);
});

test("a mention is judged with the ticket's latest comments, replies among them", (t) => {
  const org = new Org(t);
  activate(org);
  org.scan("08:30");
  org.note("asked", "issueCommentMention", "ENG-101", linearTime("09:05"));
  const author = { id: "u-sam", name: "Sam Sample" };
  Object.assign(org.world.linear.issues["ENG-101"]!, {
    comments: [
      {
        createdAt: "2026-11-01T08:00:00.000Z",
        body: "request-withdrawn",
        author,
        replies: [{ createdAt: linearTime("09:05"), body: "private-approval", author }],
      },
      ...Array.from({ length: 30 }, (_, n) => ({
        createdAt: `2026-11-02T08:00:${String(n).padStart(2, "0")}.000Z`,
        body: "unrelated",
        author,
        replies: [],
      })),
    ],
  });
  org.save();
  org.scan("10:00");
  assert.match(org.lastSent()!.message, /Give or decline approval at ENG-101/);
  const reads = org.probed().map(({ input }) => JSON.stringify(input.selectByType ?? {}));
  assert.ok(reads.some((select) => select.includes("comments")));
  assert.ok(!reads.some((select) => select.includes("description"))); // only a mention there needs it
});

test("an approval behind a slow private check goes first on the next scan", (t) => {
  const org = new Org(t);
  activate(org);
  org.scan("08:30");
  org.world.slack.messages.push(
    { from: "U1", channel: "DSLOW", ts: slackTs("09:05"), text: "private-failure" },
    { from: "U2", channel: "DASK", ts: slackTs("09:06"), text: "private-approval" },
  );
  org.save();
  // Advance the timer process's clock once the first classifier has spent its budget.
  const clock = join(org.fake, "clock.cjs");
  const marker = join(org.fake, "budget-spent");
  writeFileSync(
    clock,
    `const fs = require("node:fs"); const now = Date.now; Date.now = () => now() + (fs.existsSync(${JSON.stringify(marker)}) ? 121000 : 0);`,
  );
  writeFileSync(
    join(org.fake, "judge"),
    `#!/bin/sh
case "$(cat)" in
  *private-failure*) touch "${marker}"; exit 1 ;;
  *private-approval*) echo APPROVE ;;
esac
`,
  );
  const first = org.cli(["scan"], utc("10:00"), { NODE_OPTIONS: `--require=${clock}` });
  assert.equal(first.code, 1, first.stderr);
  assert.deepEqual(org.sent(), []);
  assert.match(org.pending().gathered[0]!.ref, /DASK/);
  org.scan("10:15", { code: 1 });
  assert.match(org.lastSent()!.message, /Give or decline approval at slack:DASK/);
});

test("personal requests and material news can share a wake; owned red checks and routine updates stay quiet", (t) => {
  const org = new Org(t);
  activate(org, true);
  org.scan("08:30");
  const pr = org.world.github["example/web"]!.mine![0]!;
  pr.isDraft = false;
  pr.statusCheckRollup = [{ name: "pagination", status: "COMPLETED", conclusion: "FAILURE" }];
  org.world.slack.messages.push({
    from: "U1",
    channel: "DROUTINE",
    ts: slackTs("08:35"),
    text: "private-underway: pagination fix is underway",
  });
  org.save();
  org.scan("09:15");
  assert.deepEqual(org.sent(), []);
  assert.equal(org.pending().sent, null);
  const thread = org.world.t3.threads.find((s) => s.threadId === "t-other")!;
  Object.assign(thread, { status: "waiting", pendingRequestCount: 1 });
  org.world.slack.messages.push({
    from: "U2",
    channel: "DNEWS",
    ts: slackTs("09:16"),
    text: "private-impact: booking is down for all customers; the team is mitigating it",
  });
  org.save();
  org.scan("10:00");
  const wake = org.lastSent()!.message;
  assert.match(wake, /mode="attention"/);
  assert.match(wake, /Answer the pending request at t3:t-other/);
  assert.match(wake, /For awareness: Customer-facing service disruption at slack:DNEWS/);
  assert.doesNotMatch(wake, /DROUTINE|example.web#11/);
  assert.doesNotMatch(wake + org.stateText(), /private-impact|booking is down/);
  org.deliver();
  org.scan("10:15");
  assert.equal(org.sent().length, 1);
});

test("an explicitly awaited release can notify without an action and a cleared wait cancels its retry", (t) => {
  const org = new Org(t);
  activate(org, true);
  org.scan("08:30");
  org.ledger(["waits", "example/web#11", "example/api"]);
  org.world.github["example/api"]!.releases!.unshift({
    tagName: "v2",
    isDraft: false,
    publishedAt: utc("09:05"),
  });
  org.save();
  org.scan("09:15");
  assert.match(
    org.lastSent()!.message,
    /For awareness: A release you were waiting for shipped at example\/api@v2/,
  );
  org.ledger(["waits", "example/web#11", "off"]);
  org.scan("10:15");
  assert.equal(org.sent().length, 1);
  assert.equal(org.pending().sent, null);

  // The thread can clear a wait while the timer is still inside a remote source read.
  org.ledger(["waits", "example/web#11", "example/api"]);
  org.world.github["example/api"]!.releases!.unshift({
    tagName: "v3",
    isDraft: false,
    publishedAt: utc("10:30"),
  });
  const gh = join(org.fake, "bin", "gh");
  const clearWait = org.argv(["ledger", "acme", "waits", "example/web#11", "off"]);
  writeFileSync(
    gh,
    readFileSync(gh, "utf8").replace(
      "exec ",
      `if [ "$1" = release ]; then "${process.execPath}" ${clearWait.map((arg) => "'" + arg.replaceAll("'", "'\\''") + "'").join(" ")} >/dev/null || exit 1; fi\nexec `,
    ),
  );
  org.save();
  org.scan("11:00");
  assert.equal(org.sent().length, 1);
});

test("switching policy retires a frozen CI wake and still delivers a later review request", (t) => {
  const org = new Org(t);
  org.startDay();
  const repo = org.world.github["example/web"]!;
  repo.mine![0]!.statusCheckRollup = [
    { name: "pagination", status: "COMPLETED", conclusion: "FAILURE" },
  ];
  org.save();
  org.scan("09:15");
  assert.deepEqual(org.batch(), ["pr.ci_failed example/web#11"]);
  const prior = org.sent().length;
  activate(org, true);
  org.scan("10:15");
  assert.equal(org.sent().length, prior);
  assert.equal(org.pending().sent, null);
  repo.requested = [{ number: 12, updatedAt: utc("10:16") }];
  org.save();
  org.scan("10:30");
  assert.match(org.lastSent()!.message, /Review the pull request at example\/web#12/);
});

test("ending a T3 machine wait releases a personal request without repeating delivered news", (t) => {
  const org = new Org(t);
  activate(org, true);
  org.scan("08:30");
  const thread = org.world.t3.threads.find((s) => s.threadId === "t-other")!;
  Object.assign(thread, { status: "waiting", pendingRequestCount: 0, blockedOnThreadWait: true });
  org.world.t3.context = {
    "t-other": "private-impact: booking is down; another agent is mitigating",
  };
  org.save();
  org.scan("09:00");
  assert.match(org.lastSent()!.message, /For awareness: Customer-facing service disruption/);
  org.deliver();
  thread.blockedOnThreadWait = false;
  thread.itemCount++;
  org.save();
  org.scan("09:15");
  assert.equal(org.sent().length, 1);
  thread.blockedOnThreadWait = true;
  org.world.t3.context["t-other"] = "private-approval: approve this release after verification";
  org.save();
  org.scan("09:30");
  org.scan("09:45");
  assert.equal(org.sent().length, 1);
  thread.blockedOnThreadWait = false;
  org.save();
  org.scan("10:00");
  assert.equal(org.sent().length, 2);
  assert.match(org.lastSent()!.message, /Give or decline approval at t3:t-other/);
  org.deliver();
  org.scan("10:15");
  assert.equal(org.sent().length, 2);
});

test("repeated top-level incident DMs are compared with earlier reports in the same conversation", (t) => {
  const org = new Org(t);
  activate(org, true);
  writeFileSync(
    join(org.fake, "judge"),
    `#!${process.execPath}
const fs = require("node:fs");
const event = JSON.parse(fs.readFileSync(0, "utf8").trim().split("\\n").at(-1));
console.log(event.earlierMessages?.some(m => m.text === event.thread[0].text) ? "QUIET" : "DISRUPTION");
`,
  );
  org.scan("08:30");
  const message = { from: "U1", channel: "DNEWS", text: "Booking has stopped for all customers" };
  org.world.slack.messages.push({ ...message, ts: slackTs("08:35") });
  org.save();
  org.scan("09:15");
  assert.match(org.lastSent()!.message, /For awareness: Customer-facing service disruption/);
  org.deliver();
  org.world.slack.messages.push({ ...message, ts: slackTs("09:20") });
  org.save();
  org.scan("10:00");
  assert.equal(org.sent().length, 1);
});

test("a confirmed change to an assigned deadline in the planning week qualifies for awareness", (t) => {
  const org = new Org(t);
  activate(org, true);
  const ticket = org.world.linear.mine[0]!;
  ticket.dueDate = "2026-12-30";
  org.save();
  org.scan("08:30");
  Object.assign(ticket, { dueDate: "2026-12-01", updatedAt: linearTime("09:01") });
  Object.assign(org.world.linear.issues[ticket.id]!, {
    dueDate: ticket.dueDate,
    statusType: "started",
    assigneeId: ticket.assigneeId,
  });
  org.save();
  org.scan("09:15");
  assert.match(
    org.lastSent()!.message,
    /For awareness: Your assigned ticket's due date changed to 2026-12-01 at ENG-101/,
  );
  Object.assign(org.world.linear.issues[ticket.id]!, { assigneeId: "someone-else" });
  org.save();
  org.scan("10:15");
  assert.equal(org.sent().length, 1);
});
