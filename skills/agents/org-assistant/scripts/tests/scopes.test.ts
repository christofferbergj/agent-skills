import assert from "node:assert/strict";
import { test } from "node:test";
import { Org, linearTime, slackTs } from "./helpers.ts";

const project = "00000000-0000-4000-8000-000000000002";
const team = "ENG";

function scoped(org: Org, action = false) {
  org.writeProfile((p) => {
    const [linear, slack] = p.sources;
    assert.ok(linear && slack);
    p.sources = [
      { ...linear, teams: [], scope: { team, project }, tools: ["tools.linear.list_issues"] },
      { ...slack, scope: { channel: "C0DEV" } },
      { ...slack, name: "second", channels: [], scope: { channel: "C2DEV" } },
    ];
    if (action) p.action_only = { codex: "unused", model: "fixture" };
  });
}

test("scoped assignment wakes through the filtered list and each channel has only scoped searches", (t) => {
  const org = new Org(t);
  scoped(org, true);
  org.scan("08:45");
  const ticket = org.world.linear.mine[0]!;
  Object.assign(ticket, { projectId: project, updatedAt: linearTime("09:10") });
  org.world.slack.messages.push({
    from: "U1",
    channel: "DOTHER",
    mentions: ["U0ME"],
    ts: slackTs("09:10"),
  });
  org.save();
  org.scan("10:00");
  assert.match(org.lastSent()!.message, new RegExp(ticket.id));
  assert.doesNotMatch(org.stateText(), /DOTHER/);
  const calls = org.probed();
  assert.ok(calls.some((c) => c.input.filters === "in:<#C2DEV>"));
  for (const { path, input } of calls) {
    if (path === "tools.linear.list_issues") {
      assert.equal(input.project, project);
      assert.equal(input.team, team);
      assert.equal(input.assignee, "me");
      assert.equal(input.includeSubTeams, false);
    } else {
      assert.equal(path, "tools.slack.mcp.slack_search_public_and_private");
      assert.match(String(input.filters), /^in:<#(?:C0DEV|C2DEV)>( |$)/);
    }
  }
});

test("narrowing retires a frozen batch before batch lookup, inline, or ordinary retry", (t) => {
  const org = new Org(t);
  org.startDay();
  org.note("old", "issueCommentMention", "OLD-999", linearTime("09:30"));
  org.save();
  org.scan("10:00");
  const batch = org.pending().sent!;
  assert.ok(batch.items.some((i) => i.ref === "OLD-999"));
  scoped(org);
  assert.equal(org.cli(["batch", "acme", batch.id]).code, 1);
  org.ledger(["quiet", "2026-11-26T17:00"]);
  const report = org.report("11:00");
  assert.equal(report.first, true);
  assert.equal(report.wake, null);
  assert.equal(org.pending().sent, null);
  assert.equal(org.report("11:15", { flags: ["--inline"] }).in_flight, null);
  assert.doesNotMatch(org.stateText(), /OLD-999/);
});

test("scoped Slack reports unanswered channel mentions and reads replies in the same channel", (t) => {
  const org = new Org(t);
  scoped(org);
  org.scan("09:00");
  const ts = slackTs("09:10");
  org.world.slack.messages.push(
    { channel: "C2DEV", from: "U1", mentions: ["U0ME"], ts },
    { channel: "C0DEV", from: "U2", mentions: ["U0ME"], ts },
    { channel: "C0DEV", from: "U0ME", thread: ts, ts: slackTs("09:20") },
  );
  org.save();
  const report = org.report("10:00", { flags: ["--inline"] });
  assert.deepEqual(
    report.items.filter((i) => i.kind === "slack.waiting").map((i) => i.ref),
    [`slack:C2DEV:${ts}`],
  );
});

test("incomplete or unsafe scopes fail before the first upstream read", (t) => {
  const org = new Org(t);
  for (const [kind, scope] of [
    ["slack", { channel: "C0DEV> from:me" }],
    ["linear", {}],
    ["linear", { project: " " }],
  ] as const) {
    org.writeProfile((p) => {
      p.sources = [{ ...p.sources.find((s) => s.kind === kind), scope }];
    });
    org.scan("10:00", { code: 1 });
  }
  assert.deepEqual(org.probed(), []);
});
