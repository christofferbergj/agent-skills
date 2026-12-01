import assert from "node:assert/strict";
import { test } from "node:test";
import { Org, utc } from "./helpers.ts";

const tool = 'tools["azure-devops"].workItems.queryByWiql';

function source(org: Org, project: string) {
  return {
    name: "boards",
    kind: "azure-boards",
    repo: org.fake,
    account: "project-account",
    command: [...org.profile().executor!.command.slice(0, 2), "probe", "project"],
    organization: "example",
    project,
    active_states: ["Active"],
    tools: [tool],
  };
}

test("the project route baselines, detects active assignments and confirms retries from a complete scan", (t) => {
  const org = new Org(t);
  org.writeProfile((p) => {
    p.action_only = { codex: "unused", model: "fixture" };
    p.sources = [source(org, "My Project")];
    delete p.executor;
  });
  const timer = (when: string, code = 0) => {
    const run = org.cli(["scan"], utc(when));
    assert.equal(run.code, code, run.stderr);
  };
  org.world.boards = [7];
  org.save();
  timer("08:30");
  timer("09:00");
  assert.deepEqual(org.sent(), []);
  assert.deepEqual(org.probed()[0], {
    path: tool,
    input: {
      organization: "example",
      project: "My Project",
      wiql: "SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project AND [System.AssignedTo] = @Me AND [System.State] IN ('Active') ORDER BY [System.Id]",
      top: 251,
    },
  });
  org.world.boards.push(8);
  org.save();
  timer("09:15");
  assert.match(
    org.lastSent()!.message,
    /Triage your active assignment at azure:example\/My%20Project#8 <https:\/\/dev\.azure\.com\/example\/My%20Project\/_workitems\/edit\/8>/,
  );
  const last = org.snapshot().sources.boards;
  org.world.boards = Array.from({ length: 251 }, (_, i) => i + 1);
  org.save();
  timer("10:15", 1);
  assert.deepEqual(org.snapshot().sources.boards, last);
  assert.equal(org.sent().length, 1);
  org.world.boards = [7];
  org.save();
  timer("10:30");
  assert.equal(org.pending().sent, null);
  assert.equal(org.sent().length, 1);
  org.world.boards.push(8);
  org.save();
  timer("10:45");
  assert.equal(org.sent().length, 2);
  assert.doesNotMatch(org.stateText() + JSON.stringify(org.sent()), /private-url/);
});

test("adding Boards to an existing profile and changing its project both start quietly", (t) => {
  const org = new Org(t);
  org.scan("08:00");
  const addBoards = (project: string) =>
    org.writeProfile((p) => {
      p.sources.push(source(org, project));
    });
  addBoards("First");
  org.world.boards = [19];
  org.save();
  assert.deepEqual(org.found("08:15"), {});
  org.world.boards.push(20);
  org.save();
  assert.deepEqual(org.found("08:30"), { "boards.assigned": 1 });
  assert.equal(org.pending().gathered.length, 1);
  addBoards("Second");
  org.world.boards = [20, 21];
  org.save();
  assert.deepEqual(org.found("08:45"), {});
  assert.equal(org.pending().gathered.length, 0);
});

for (const transition of ["account change", "reassignment"] as const) {
  test(`a frozen Boards wake expires on ${transition}`, (t) => {
    const org = new Org(t);
    const configure = (account: string) =>
      org.writeProfile((p) => {
        p.action_only = { codex: "unused", model: "fixture" };
        p.sources = [{ ...source(org, "Project"), account }];
      });
    configure("A");
    org.world.boards = [];
    org.save();
    org.scan("09:00");
    org.world.boards = [8];
    org.save();
    org.scan("09:15");
    assert.equal(org.sent().length, 1);
    const original = org.pending().sent!.id;
    if (transition === "account change") configure("B");
    else {
      org.world.boards = [];
      org.save();
      org.scan("09:30");
      org.world.boards = [8];
      org.save();
    }
    org.scan("09:45");
    org.scan("10:15");
    assert.equal(org.cli(["batch", "acme", original]).code, 1);
    org.scan("10:30");
    assert.equal(org.sent().length, transition === "account change" ? 1 : 2);
  });
}

test("switching Boards projects immediately retires the old batch from every posting path", (t) => {
  const org = new Org(t);
  const configure = (project: string) =>
    org.writeProfile((p) => {
      p.action_only = { codex: "unused", model: "fixture" };
      p.sources = [source(org, project)];
    });
  configure("First");
  org.world.boards = [];
  org.save();
  org.scan("09:00");
  org.world.boards = [8];
  org.save();
  org.scan("09:15");
  const frozen = org.pending().sent!;
  assert.match(org.cli(["batch", "acme", frozen.id]).stdout, /First#8/);
  org.ledger(["call", "set", "Review First#8"]);
  configure("Second");
  assert.match(org.ledger(["call", "show"]), /no open call/);
  assert.equal(org.cli(["batch", "acme", frozen.id]).code, 1);
  org.scan("09:30");
  assert.equal(org.cli(["batch", "acme", frozen.id]).code, 1);
  assert.equal(org.report("09:45", { flags: ["--inline"] }).in_flight, null);
  assert.equal(org.sent().length, 1);
});

test("an inline scan retires an action-only Boards batch when its assignment ends", (t) => {
  const org = new Org(t);
  org.writeProfile((p) => {
    p.action_only = { codex: "unused", model: "fixture" };
    p.sources = [source(org, "First")];
  });
  org.world.boards = [];
  org.save();
  org.scan("09:00");
  org.world.boards = [8];
  org.save();
  org.scan("09:15");
  const frozen = org.pending().sent!;
  org.world.boards = [];
  org.save();
  const report = org.report("09:30", { flags: ["--inline"] });
  assert.equal(report.in_flight, null);
  assert.deepEqual(report.items, []);
  assert.equal(org.cli(["batch", "acme", frozen.id]).code, 1);
});
