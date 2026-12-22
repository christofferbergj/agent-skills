import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { test } from "node:test";
import { Org, THU, linearTime, slackTs, utc } from "./helpers.ts";

const project = "00000000-0000-4000-8000-000000000002";
const team = "ENG";

function scoped(
  org: Org,
  action = false,
  linearTools = ["tools.linear.ListIssues", "tools.linear.RetrieveEntities"],
) {
  org.writeProfile((p) => {
    const [linear, slack] = p.sources;
    assert.ok(linear && slack);
    p.sources = [
      { ...linear, teams: [], scope: { team, project }, tools: linearTools },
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
    if (path === "tools.linear.ListIssues") {
      const { view, filter } = input as { view: unknown; filter: Record<string, unknown> };
      assert.deepEqual(view, {
        type: "Team",
        teamId: `uuid-${team}`,
        facet: "all",
        includeSubTeams: false,
      });
      assert.deepEqual(filter.project, { $is: project });
      assert.deepEqual(filter.assignee, { $is: "current" });
    } else if (path === "tools.linear.RetrieveEntities") {
      assert.deepEqual(input.entities, [{ type: "Team", id: team }]);
    } else {
      assert.equal(path, "tools.slack.mcp.slack_search_public_and_private");
      assert.match(String(input.filters), /^in:<#(?:C0DEV|C2DEV)>( |$)/);
    }
  }
});

test("a scoped team leaves its subteams' tickets out", (t) => {
  const org = new Org(t);
  scoped(org, true);
  const ticket = org.world.linear.mine[0]!;
  org.world.linear.subteam = "SUB";
  org.world.linear.mine = [];
  org.save();
  org.scan("08:45");
  for (const id of ["ENG-150", "SUB-1"])
    org.world.linear.mine.push({
      ...ticket,
      id,
      projectId: project,
      updatedAt: linearTime("09:10"),
    });
  org.save();
  org.scan("10:00");
  assert.deepEqual(org.batch(), ["ticket.assigned ENG-150"]);
});

test("a ticket closed while the assigned list is read doesn't make another look new", (t) => {
  const org = new Org(t);
  scoped(org);
  const [first, second] = org.world.linear.mine;
  assert.ok(first && second);
  org.world.linear.mine.push({ ...second, id: "ENG-103" });
  for (const ticket of org.world.linear.mine) ticket.projectId = project;
  org.world.linear.page_size = 2;
  org.save();
  org.scan("08:45");
  const mine = org.world.linear.mine.filter((ticket) => ticket !== first);
  org.world.linear.meanwhile = { after: "assigned", then: { mine } };
  org.save();
  assert.deepEqual(org.found("10:00"), {});
  assert.deepEqual(org.found("11:00"), {});
});

test("a ticket that takes a closed one's place while the list is read hides no other", (t) => {
  const org = new Org(t);
  scoped(org);
  const [first, second] = org.world.linear.mine;
  assert.ok(first && second);
  org.world.linear.mine.push({ ...second, id: "ENG-103" });
  for (const ticket of org.world.linear.mine) ticket.projectId = project;
  org.world.linear.page_size = 2;
  org.save();
  org.scan("08:45");
  const mine = org.world.linear.mine.filter((ticket) => ticket !== first);
  mine.push({ ...second, id: "ENG-104", updatedAt: linearTime("10:00") });
  org.world.linear.meanwhile = { after: "assigned", then: { mine } };
  org.save();
  assert.deepEqual(org.found("10:00"), { "ticket.assigned": 1 });
  assert.deepEqual(org.found("11:00"), {});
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

test("frozen scoped assignments require current membership on ordinary retry and inline scans", (t) => {
  const org = new Org(t);
  scoped(org);
  org.startDay();
  const ticket = org.world.linear.mine[0]!;
  Object.assign(ticket, { projectId: project, updatedAt: linearTime("09:10") });
  org.save();
  org.scan("09:15");
  const frozen = org.pending().sent!;
  assert.ok(frozen.items.some((i) => i.ref === ticket.id));
  org.world.fail = { linear: "temporarily unavailable" };
  org.save();
  const inline = org.report("10:15", { flags: ["--inline"] });
  assert.equal(inline.in_flight, null);
  assert.ok(!inline.items.some((i) => i.ref === ticket.id));
  assert.equal(org.cli(["batch", "acme", frozen.id]).code, 1);
  org.world.fail = {};
  org.save();
  org.scan("10:30");
  const retry = org.pending().sent!;
  assert.notEqual(retry.id, frozen.id);
  assert.ok(retry.items.some((i) => i.ref === ticket.id));
  Object.assign(ticket, { projectId: "another-project" });
  org.save();
  const sends = org.sent().length;
  org.scan("11:30");
  assert.equal(org.sent().length, sends);
  assert.equal(org.cli(["batch", "acme", retry.id]).code, 1);
});

test("an offer from before narrowing cannot be shown, queued behind, or answered", (t) => {
  const org = new Org(t);
  org.ledger(["call", "set", "Review OTHER-999"]);
  scoped(org);
  org.scan("09:00");
  assert.match(org.ledger(["call", "show"]), /no open call/);
  const added = org.ledger(["call", "set", "Review ENG-123"]);
  assert.match(added, /open call c2/);
  assert.doesNotMatch(org.ledger(["call", "queue", "Review ENG-456"]), /OTHER/);
  assert.match(org.ledger(["call", "clear", "c1"]), /open call c2/);
});

test("closely spaced scoped Slack scans preserve their original baseline", (t) => {
  const org = new Org(t);
  scoped(org);
  org.world.slack.messages.push({
    channel: "C2DEV",
    from: "U1",
    mentions: ["U0ME"],
    ts: slackTs("08:58"),
  });
  org.save();
  org.scan("09:00");
  org.scan("09:01");
  const result = org.report("09:15", { flags: ["--inline"] });
  assert.deepEqual(result.items, []);
  assert.doesNotMatch(org.stateText(), new RegExp(slackTs("08:58")));
});

test("an org-wide profile gives every scoped Slack channel a turn at the shared allowance", (t) => {
  const org = new Org(t);
  org.writeProfile((p) => {
    const source = p.sources[1]!;
    p.sources = Array.from({ length: 15 }, (_, i) => ({
      ...source,
      name: "project-" + i,
      channels: [],
      scope: { channel: "C" + i },
    }));
  });
  org.scan("08:30");
  org.scan("08:45");
  org.scan("09:00");
  org.scan("09:15");
  const reads = new Set(
    org
      .probed()
      .filter((call) => call.input.keywords)
      .map((call) => call.input.filters),
  );
  for (let i = 0; i < 15; i++) assert.ok(reads.has("in:<#C" + i + ">"));
});

for (const legacy of [false, true]) {
  test(`scoped Slack preserves the baseline across ${legacy ? "legacy upgrades" : "fractional seconds"}`, (t) => {
    const org = new Org(t);
    scoped(org);
    const second = slackTs("09:00").split(".")[0];
    const before = second + ".899999";
    const after = legacy ? slackTs("09:01") : second + ".900001";
    for (const ts of [slackTs("08:58"), before, after]) {
      org.world.slack.messages.push({ channel: "C2DEV", from: "U1", mentions: ["U0ME"], ts });
    }
    org.save();
    const run = org.cli(["scan", "acme"], utc("09:00").replace("Z", ".900Z"));
    assert.equal(run.code, 0, run.stderr);
    if (legacy) {
      const file = org.statePath("snapshot.json");
      const snapshot = JSON.parse(readFileSync(file, "utf8"));
      delete snapshot.sources.second.baseline_ms;
      writeFileSync(file, JSON.stringify(snapshot));
    }
    org.scan("09:01");
    org.scan("09:15");
    const result = org.report("10:00", { flags: ["--inline"] });
    const pending = [org.pending().sent, org.pending().inline].flatMap((b) => b?.items ?? []);
    assert.deepEqual(
      pending.filter((i) => i.kind === "slack.waiting").map((i) => i.ref),
      ["slack:C2DEV:" + after],
    );
    assert.ok(!result.failed.length);
  });
}

test("a scoped Slack source retains its requested lookback after a failed first read", (t) => {
  const org = new Org(t);
  scoped(org);
  org.world.fail = { slack: "auth" };
  const ts = slackTs("08:50");
  org.world.slack.messages.push({ channel: "C2DEV", from: "U1", mentions: ["U0ME"], ts });
  org.save();
  org.scan("09:00", { flags: ["--since", "1h"] });
  delete org.world.fail;
  org.save();
  org.scan("09:15");
  org.report("10:00", { flags: ["--inline"] });
  const pending = [org.pending().sent, org.pending().inline].flatMap((b) => b?.items ?? []);
  assert.ok(pending.some((i) => i.kind === "slack.waiting" && i.ref === "slack:C2DEV:" + ts));
});

for (const lookback of [false, true]) {
  test(`scoped Linear recovery retains the first scan's ${lookback ? "requested lookback" : "quiet baseline"}`, (t) => {
    const org = new Org(t);
    scoped(org, true);
    Object.assign(org.world.linear.mine[0]!, { projectId: project, dueDate: THU });
    org.world.fail = { linear: "auth" };
    org.save();
    org.scan(lookback ? "09:00" : "08:00", { flags: lookback ? ["--since", "1h"] : [] });
    delete org.world.fail;
    org.save();
    const recovery = org.report("09:15");
    assert.equal(recovery.found["deadline.soon"] ?? 0, lookback ? 1 : 0);
    assert.equal(org.sent().length, lookback ? 1 : 0);
  });
}

test("status flags a radar written under another scope, and a scoped profile's line stays put", (t) => {
  const org = new Org(t);
  const scopeLine = () => org.status("09:00").match(/^scope: .+$/m)?.[0];
  const otherScope = () => /^Radar: from another scope/m.test(org.status("09:00"));
  const radar = (first: string) => {
    mkdirSync(dirname(org.statePath("radar.md")), { recursive: true });
    writeFileSync(org.statePath("radar.md"), `${first}\nENG-1 open\n`);
  };

  radar("# Radar");
  assert.equal(scopeLine(), undefined);
  assert.equal(otherScope(), false, "an unscoped profile keeps its radar");

  scoped(org);
  const line = scopeLine();
  assert.ok(line);
  assert.equal(scopeLine(), line, "the line is the same on every run");
  assert.equal(otherScope(), true, "a radar from before the scope is not this scope's");
  radar(line);
  assert.equal(otherScope(), false);

  scoped(org, false, ["tools.linear.ListIssues"]);
  assert.notEqual(scopeLine(), line, "a source edit starts a new scope");
  assert.equal(otherScope(), true);

  org.writeProfile();
  assert.equal(otherScope(), true, "leaving scoped operation drops the scoped radar");
});
