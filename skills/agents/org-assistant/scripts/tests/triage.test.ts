import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { Org, linearTime, slackTs, utc } from "./helpers.ts";

function activate(org: Org) {
  const cmd = join(org.fake, "judge");
  writeFileSync(
    cmd,
    `#!/bin/sh
input=$(cat)
case "$input" in
  *request-withdrawn*) echo QUIET ;;
  *private-approval*) echo APPROVE ;;
  *private-build-error*) echo PROVIDE ;;
  *private-failure*) echo broken >&2; exit 1 ;;
  *private-underway*) echo QUIET ;;
  *) exit 2 ;;
esac
`,
    { mode: 0o700 },
  );
  org.writeProfile((p) => {
    p.action_only = { codex: cmd, model: "fixture" };
    const linear = p.sources.find((s) => s.kind === "linear");
    (linear?.tools as string[]).push("tools.linear.list_comments");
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
