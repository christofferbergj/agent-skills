/**
 * The Linear source, through the CLI: how each inbox item and ticket change is classified, and what
 * a read past its cap leaves out and says in the health line.
 */
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { test } from "node:test";

import { LINEAR_TOOLS, Org, THU, linearTime } from "./helpers.ts";

/** The `kind ref` pairs the last scan found, from its gathered list and the batch it froze. */
function caught(org: Org): string[] {
  const { sent, gathered } = org.pending();
  return [...(sent?.items ?? []), ...gathered].map((item) => `${item.kind} ${item.ref}`).sort();
}

test("each inbox item and ticket change is classified", (t) => {
  const org = new Org(t);
  org.startDay();
  const linear = org.world.linear;
  const [mine101, mine102] = linear.mine;
  assert.ok(mine101 && mine102);
  org.note("n1", "issueAssignedToYou", "ENG-103", linearTime("09:30"));
  linear.mine.push({ ...mine102, id: "ENG-103", updatedAt: linearTime("09:30") });
  org.note("n2", "issueCommentMention", "ENG-101", linearTime("09:40"));
  // Someone else moved ENG-101 (the inbox says so); the user moved ENG-102 themselves.
  org.note("n3", "issueStatusChanged", "ENG-101", linearTime("09:45"));
  for (const [ticket, status, clock] of [
    [mine101, "In Review", "09:45"],
    [mine102, "In Progress", "09:50"],
  ] as const) {
    linear.issues[ticket.id]?.stateHistory?.push({
      state: { name: status },
      startedAt: linearTime(clock),
      endedAt: null,
    });
    Object.assign(ticket, { status, updatedAt: linearTime(clock) });
  }
  const [sam] = linear.team.ENG ?? [];
  assert.ok(sam);
  Object.assign(sam, {
    status: "Done",
    statusType: "completed",
    updatedAt: linearTime("09:20"),
    completedAt: linearTime("09:20"),
  });
  linear.team.ENG?.push({
    id: "ENG-300",
    status: "Todo",
    statusType: "unstarted",
    assignee: "Sam Sample",
    assigneeId: "u-sam",
    createdAt: linearTime("09:25"),
    updatedAt: linearTime("09:25"),
    project: "Invented Project",
  });
  Object.assign(linear.issues["ENG-200"] ?? {}, { status: "Done", statusType: "completed" });
  org.save();
  org.scan("10:05");
  assert.deepEqual(org.batch(), [
    "team.pulse ENG-200",
    "ticket.assigned ENG-103",
    "ticket.changed ENG-101",
    "ticket.mention ENG-101",
    "ticket.moved ENG-102",
    "ticket.new_in_project ENG-300",
    "ticket.unblocked ENG-102",
  ]);
  const pulse = org.pending().sent?.items.find((item) => item.kind === "team.pulse");
  assert.deepEqual(pulse?.detail, { team: "ENG", who: "Sam Sample", finished: true });
  const unblocked = org.pending().sent?.items.find((item) => item.kind === "ticket.unblocked");
  assert.deepEqual(unblocked?.detail, { blocker: "ENG-200", to: "Done" });
});

test("a priority or due date change counts as someone else's, and a deadline within 24 hours wakes once", (t) => {
  const org = new Org(t);
  org.startDay();
  const [ticket] = org.world.linear.mine;
  assert.ok(ticket);
  Object.assign(ticket, { priority: { value: 1, name: "Urgent" }, updatedAt: linearTime("09:30") });
  org.save();
  org.scan("10:05");
  assert.deepEqual(org.batch(), ["ticket.changed ENG-101"]);
  assert.deepEqual(org.pending().sent?.items[0]?.detail, {
    field: "priority",
    to: 1,
    by: "unknown",
  });
  org.deliver();
  Object.assign(ticket, { dueDate: THU, updatedAt: linearTime("10:30") });
  org.save();
  org.scan("11:05");
  assert.deepEqual(org.batch(), ["deadline.soon ENG-101", "ticket.changed ENG-101"]);
  org.deliver();
  assert.deepEqual(org.found("12:05"), {});
});

test("a blocker of the user's ticket that moves is a batched dependency change, kept while unreadable", (t) => {
  const org = new Org(t);
  org.startDay();
  Object.assign(org.world.linear.issues["ENG-200"] ?? {}, {
    status: "In Review",
    updatedAt: linearTime("09:30"),
  });
  org.save();
  assert.deepEqual(org.found("10:05"), { "dependency.changed": 1 });
  const change = org.pending().gathered[0];
  assert.deepEqual(change?.detail, {
    blocks: "ENG-102",
    before: "In Progress",
    to: "In Review",
    owner: "Sam Sample",
  });
  org.world.unreadable = ["ENG-200"];
  org.save();
  org.scan("11:05");
  assert.equal(org.snapshot().health.linear?.ok, true); // one ticket it can't load doesn't stop the source
  delete org.world.unreadable;
  org.save();
  assert.deepEqual(org.found("12:05"), {}); // the last state it read stood in meanwhile
});

test("a snapshot from before the scan kept tickets that left is read, and the scan goes on", (t) => {
  const org = new Org(t);
  org.startDay();
  const file = org.statePath("snapshot.json");
  const snapshot = JSON.parse(readFileSync(file, "utf8"));
  delete snapshot.sources.linear.left;
  writeFileSync(file, JSON.stringify(snapshot));
  org.note("n1", "issueCommentMention", "ENG-101", linearTime("09:30"));
  org.save();
  assert.deepEqual(org.found("10:05"), { "ticket.mention": 1 });
});

test("a ticket someone closed or took since the last scan still counts as the user's", (t) => {
  const org = new Org(t);
  org.startDay();
  org.note("n1", "issueStatusChanged", "ENG-101", linearTime("09:30"));
  Object.assign(org.world.linear.mine[0] ?? {}, { status: "Canceled", statusType: "canceled" });
  org.save();
  assert.deepEqual(org.found("10:05"), { "ticket.changed": 1 });
});

test("a comment on someone else's ticket is pulse, not news", (t) => {
  const org = new Org(t);
  org.startDay();
  org.note("n1", "issueNewComment", "ENG-999", linearTime("09:30"));
  org.save();
  assert.deepEqual(org.found("10:05"), { "linear.other": 1 });
  assert.equal(org.sent().length, 1);
});

test("an item under a newer one of another category on its ticket is still read, once", (t) => {
  const org = new Org(t);
  org.startDay();
  org.note("n1", "issueCommentMention", "ENG-101", linearTime("09:30"));
  org.note("n2", "issueAssignedToYou", "ENG-101", linearTime("09:31"));
  org.note("n3", "issueNewComment", "ENG-101", linearTime("09:32"));
  org.note("n4", "issueStatusChanged", "ENG-101", linearTime("09:33"));
  org.note("n5", "issueSubscribed", "ENG-101", linearTime("09:40"));
  org.save();
  assert.deepEqual(org.found("10:05"), {
    "linear.other": 1,
    "ticket.assigned": 1,
    "ticket.changed": 1,
    "ticket.comment": 1,
    "ticket.mention": 1,
  });
  assert.deepEqual(org.found("11:05"), {});
});

/** `clock` plus `seconds`, as Linear writes the time. */
const later = (clock: string, seconds: number) =>
  new Date(Date.parse(linearTime(clock)) + seconds * 1000).toISOString();

const inbox = (id: string, type: string, ticket: string, at: string) => ({
  id,
  type,
  url: `https://linear.app/example/issue/${ticket}/x`,
  createdAt: at,
});

test("a mention that arrives while the inbox is read comes with the next scan", (t) => {
  const org = new Org(t);
  org.startDay();
  org.world.linear.meanwhile = {
    after: "mentions",
    then: {
      notifications: [
        ...org.world.linear.notifications,
        inbox("n1", "issueCommentMention", "ENG-998", linearTime("10:01")),
        inbox("n2", "issueAssignedToYou", "ENG-999", linearTime("10:02")),
      ],
    },
  };
  org.save();
  assert.deepEqual(org.found("10:05"), {});
  assert.deepEqual(org.found("11:05"), { "ticket.assigned": 1, "ticket.mention": 1 });
  assert.deepEqual(org.found("12:05"), {});
});

test("a ticket commented on and closed while the inbox is read is still the user's next scan", (t) => {
  const org = new Org(t);
  org.startDay();
  const { mine, notifications } = org.world.linear;
  org.world.linear.meanwhile = {
    after: "mentions",
    then: {
      mine: mine.filter((ticket) => ticket.id !== "ENG-101"),
      notifications: [
        ...notifications,
        inbox("n1", "issueNewComment", "ENG-101", later("10:05", 0.01)),
        inbox("n2", "issueStatusChanged", "ENG-101", later("10:05", 0.02)),
      ],
    },
  };
  org.save();
  assert.deepEqual(org.found("10:05"), {});
  assert.deepEqual(org.found("11:05"), { "ticket.changed": 1, "ticket.comment": 1 });
  assert.deepEqual(org.found("12:05"), {});
});

test("a ticket assigned, commented on and closed between two scans was still the user's", (t) => {
  const org = new Org(t);
  org.startDay();
  org.note("n1", "issueAssignedToYou", "ENG-103", linearTime("09:30"));
  org.save();
  assert.deepEqual(org.found("10:05"), { "ticket.assigned": 1 });
  org.deliver();
  org.note("n2", "issueNewComment", "ENG-103", linearTime("10:30"));
  org.note("n3", "issueStatusChanged", "ENG-103", linearTime("10:31"));
  org.save();
  assert.deepEqual(org.found("11:05"), { "ticket.changed": 1, "ticket.comment": 1 });
  org.deliver();
  org.note("n4", "issueNewComment", "ENG-103", linearTime("11:30"));
  org.save();
  assert.deepEqual(org.found("12:05"), { "linear.other": 1 });
});

/** `count` tickets a second apart, the newest update first and the last one new since the last scan. */
function teamRows(org: Org, count: number) {
  const [sam] = org.world.linear.team.ENG ?? [];
  assert.ok(sam);
  return Array.from({ length: count }, (_, n) => ({
    ...sam,
    id: `ENG-${601 + n}`,
    createdAt: linearTime(n === count - 1 ? "09:30" : "08:00"),
    updatedAt: later("09:30", count - n),
  }));
}

/** The team's list changes to `then` once its first page was read, three tickets a page. */
function movesTo(org: Org, rows: ReturnType<typeof teamRows>, then: ReturnType<typeof teamRows>) {
  const team = org.world.linear.team;
  org.world.linear.page_size = 3;
  org.world.linear.team = { ...team, ENG: rows };
  org.world.linear.meanwhile = { after: "team", then: { team: { ...team, ENG: then } } };
  org.save();
}

test("a new ticket updated to the top of a team's list while it is read still counts", (t) => {
  const org = new Org(t);
  org.startDay();
  const rows = teamRows(org, 4);
  movesTo(org, rows, rows.with(3, { ...rows[3]!, updatedAt: later("10:05", 1) }));
  assert.deepEqual(org.found("10:05"), { "team.pulse": 1 });
});

test("a list that moved around the ticket a page starts at is read again", (t) => {
  const org = new Org(t);
  org.startDay();
  // All but the first are updated, the last one latest: the third stays where the next page starts.
  const rows = teamRows(org, 4);
  const at = [null, 2, 1, 3];
  movesTo(
    org,
    rows,
    rows.map((row, n) => (at[n] ? { ...row, updatedAt: later("10:05", at[n]) } : row)),
  );
  assert.deepEqual(org.found("10:05"), { "team.pulse": 1 });
});

test("a ticket whose history can't be read keeps its change for the next scan", (t) => {
  const org = new Org(t);
  org.startDay();
  const [ticket] = org.world.linear.mine;
  assert.ok(ticket);
  org.world.linear.issues[ticket.id]?.stateHistory?.push({
    state: { name: "In Review" },
    startedAt: linearTime("09:30"),
    endedAt: null,
  });
  Object.assign(ticket, { status: "In Review", updatedAt: linearTime("09:30") });
  org.world.unreadable = [ticket.id];
  org.save();
  assert.deepEqual(org.found("10:05"), {});
  delete org.world.unreadable;
  org.save();
  assert.deepEqual(org.found("11:05"), { "ticket.moved": 1 });
});

test("a user with no open ticket is still known by a closed one", (t) => {
  const org = new Org(t);
  for (const ticket of org.world.linear.mine)
    Object.assign(ticket, { status: "Done", statusType: "completed" });
  org.save();
  org.startDay();
  org.teamFinish("ENG-301", "09:30").assigneeId = "u-me";
  org.save();
  assert.deepEqual(org.found("10:05"), {});
});

test("a team key Linear doesn't know fails the source, naming only its place", (t) => {
  const org = new Org(t);
  org.startDay();
  org.writeProfile((profile) => {
    const [linear] = profile.sources;
    assert.ok(linear);
    linear.teams = ["GONE"];
  });
  org.scan("10:05");
  const state = org.snapshot().health.linear;
  assert.equal(state?.ok === false && state.message, "teams[0]: no such team");
});

test("inbox times in another format still compare in order", (t) => {
  const org = new Org(t);
  org.startDay();
  org.note("n1", "issueAssignedToYou", "ENG-103", `${THU}T08:30:00Z`);
  org.save();
  org.scan("10:05");
  org.deliver();
  org.note("n2", "issueAssignedToYou", "ENG-104", `${THU}T08:30:00.500Z`);
  org.save();
  assert.deepEqual(org.found("11:05"), { "ticket.assigned": 1 });
});

test("the scan calls only the tools its profile lists", (t) => {
  const org = new Org(t);
  org.writeProfile((profile) => {
    const [linear] = profile.sources;
    assert.ok(linear);
    linear.tools = LINEAR_TOOLS.filter((tool) => !tool.endsWith("RetrieveEntities"));
  });
  org.scan("08:30");
  assert.ok(org.probed().every((call) => call.path !== "tools.linear.RetrieveEntities"));
  const health = org.snapshot().health.linear;
  assert.equal(
    health?.ok === false && health.message,
    "tools.linear.RetrieveEntities is not in this source's tools",
  );
});

test("a team finish after a crash still counts", (t) => {
  const org = new Org(t);
  org.startDay();
  org.threadIs("running");
  org.teamFinish("ENG-201", "09:30");
  org.crashAfterPending("10:05");
  org.teamFinish("ENG-202", "10:30");
  org.scan("11:05");
  assert.deepEqual(caught(org), ["team.pulse ENG-201", "team.pulse ENG-202"]);
});

test("a finish edited before crash recovery counts once", (t) => {
  const org = new Org(t);
  org.startDay();
  org.threadIs("running");
  const ticket = org.teamFinish("ENG-201", "09:30");
  org.crashAfterPending("10:05");
  ticket.updatedAt = linearTime("10:30");
  org.save();
  org.scan("11:05");
  assert.deepEqual(caught(org), ["team.pulse ENG-201"]);
});

/** The health line's entry for Linear, from what `status` prints. */
const health = (org: Org, clock: string) =>
  /^Health: .*?\blinear ([^·]*)/m.exec(org.status(clock))?.[1]?.trim();

test("an inbox read past the cap reads the newest items, says so, and next time reads only newer ones", (t) => {
  const org = new Org(t);
  org.startDay();
  org.world.linear.page_size = 2; // twenty pages, each starting at the last item read, then hold 21
  // 22 items a second apart: the read past the cap takes the 21 newest, and the oldest stays unread.
  for (let n = 0; n < 22; n++)
    org.note(`n${n}`, "issueSubscribed", `ENG-${900 + n}`, later("09:10", n));
  org.save();
  assert.deepEqual(org.found("10:05"), { "linear.other": 21 });
  assert.equal(health(org, "10:10"), "ok, inbox capped at 1,000: older items unread");
  org.note("n-new", "issueAssignedToYou", "ENG-103", linearTime("10:30"));
  org.save();
  assert.deepEqual(org.found("11:05"), { "ticket.assigned": 1 });
  assert.equal(health(org, "11:10"), "ok");
  assert.deepEqual(org.found("12:05"), {});
});

test("a list read again from its start still reads up to its cap", (t) => {
  const org = new Org(t);
  org.startDay();
  org.world.linear.page_size = 2;
  for (let n = 0; n < 19; n++)
    org.note(`n${n}`, "issueSubscribed", `ENG-${900 + n}`, later("09:10", n));
  const { notifications } = org.world.linear;
  const added = inbox("n-new", "issueSubscribed", "ENG-950", linearTime("09:40"));
  org.world.linear.meanwhile = {
    after: "inbox",
    then: { notifications: [...notifications, added] },
  };
  org.save();
  assert.deepEqual(org.found("10:05"), { "linear.other": 20 });
  assert.equal(health(org, "10:10"), "ok");
});

test("a list that changes on every try fails the source, and its items come with the next scan", (t) => {
  const org = new Org(t);
  org.startDay();
  const linear = org.world.linear;
  linear.page_size = 2;
  const start = linear.notifications;
  const items = Array.from({ length: 10 }, (_, n) =>
    inbox(`n${n}`, "issueAssignedToYou", `ENG-${900 + n}`, later("09:10", n)),
  );
  // One more item arrives after each inbox page, so each of the four tries finds its second moved.
  let meanwhile: typeof linear.meanwhile;
  for (let count = 10; count > 3; count--)
    meanwhile = {
      after: "inbox",
      then: { notifications: [...start, ...items.slice(0, count)], meanwhile },
    };
  linear.notifications = [...start, ...items.slice(0, 3)];
  linear.meanwhile = meanwhile;
  org.save();
  const before = org.snapshot().sources.linear;
  assert.deepEqual(org.found("10:05"), {});
  const failed = org.snapshot();
  assert.equal(
    failed.health.linear?.ok === false && failed.health.linear.message,
    "tools.linear.ListInboxNotifications: the list kept changing",
  );
  assert.deepEqual(failed.sources.linear, before);
  assert.deepEqual(org.found("11:05"), { "ticket.assigned": 10 });
  org.deliver();
  assert.deepEqual(org.found("12:05"), {});
});

test("an inbox read past the cap at one time reads the items at that time again, once each", (t) => {
  const org = new Org(t);
  org.startDay();
  org.world.linear.page_size = 2;
  for (let n = 0; n < 22; n++)
    org.note(`n${n}`, "issueSubscribed", `ENG-${900 + n}`, linearTime("09:10"));
  org.save();
  assert.deepEqual(org.found("10:05"), { "linear.other": 21 });
  org.world.linear.page_size = 50;
  org.save();
  assert.deepEqual(org.found("11:05"), { "linear.other": 1 });
  assert.equal(health(org, "11:10"), "ok");
  assert.deepEqual(org.found("12:05"), {});
});

test("an inbox item at the watermark's time, paged after one already read, is still read", (t) => {
  const org = new Org(t);
  org.startDay();
  const tie = linearTime("09:30");
  org.note("n-read", "issueSubscribed", "ENG-999", tie);
  org.save();
  assert.deepEqual(org.found("10:05"), { "linear.other": 1 });
  // 49 newer items fill the first page with the read item, so the unread one at its time is next.
  org.world.linear.notifications.unshift({
    id: "n-late",
    type: "issueAssignedToYou",
    url: "https://linear.app/example/issue/ENG-103/x",
    createdAt: tie,
  });
  for (let n = 1; n <= 49; n++)
    org.note(`n${n}`, "issueSubscribed", `ENG-${900 + n}`, later("10:30", n));
  org.save();
  assert.deepEqual(org.found("11:05"), { "linear.other": 49, "ticket.assigned": 1 });
  assert.equal(health(org, "11:10"), "ok");
  assert.deepEqual(org.found("12:05"), {});
});

test("a scan after a read past the cap starts the inbox from its first page", (t) => {
  const org = new Org(t);
  org.startDay();
  org.world.linear.page_size = 2;
  for (let n = 0; n < 25; n++)
    org.note(`n${n}`, "issueSubscribed", `ENG-${900 + n}`, later("09:10", n));
  org.save();
  org.scan("10:05");
  const before = org.probed().length;
  org.scan("11:05");
  const [first] = org
    .probed()
    .slice(before)
    .filter((call) => call.path.endsWith("Notifications"));
  assert.equal(first?.input.limit, 50);
  assert.equal(first.input.skip, undefined);
});

test("a status change whose inbox item is past the cap counts once, as the user's own", (t) => {
  const org = new Org(t);
  org.startDay();
  org.world.linear.page_size = 2;
  const [ticket] = org.world.linear.mine;
  assert.ok(ticket);
  org.world.linear.issues[ticket.id]?.stateHistory?.push({
    state: { name: "In Review" },
    startedAt: linearTime("09:30"),
    endedAt: null,
  });
  Object.assign(ticket, { status: "In Review", updatedAt: linearTime("09:30") });
  org.note("n-status", "issueStatusChanged", ticket.id, linearTime("09:30"));
  for (let n = 0; n < 21; n++)
    org.note(`n${n}`, "issueStatusChanged", `ENG-${900 + n}`, later("09:40", n));
  org.save();
  assert.deepEqual(org.found("10:05"), { "linear.other": 21, "ticket.moved": 1 });
  assert.deepEqual(org.found("11:05"), {});
});

test("an assigned list past the cap says so, and keeps the tickets it didn't reach", (t) => {
  const org = new Org(t);
  org.startDay();
  const [template] = org.world.linear.mine;
  assert.ok(template);
  org.world.linear.page_size = 2;
  const more = Array.from({ length: 200 }, (_, n) => ({ ...template, id: `ENG-${500 + n}` }));
  org.world.linear.mine.unshift(...more);
  org.save();
  org.scan("10:05");
  assert.equal(
    health(org, "10:10"),
    "ok, assigned tickets capped at 5,000: the rest kept as last read",
  );
  org.note("n1", "issueNewComment", "ENG-101", linearTime("10:30"));
  org.save();
  assert.deepEqual(org.found("11:05"), { "ticket.comment": 1 });
});

test("a team read past the cap says so, and the next scan reads on from its time", (t) => {
  const org = new Org(t);
  org.startDay();
  const [sam] = org.world.linear.team.ENG ?? [];
  assert.ok(sam);
  org.world.linear.page_size = 3; // a hundred pages then hold 201
  const created = { createdAt: linearTime("09:30"), updatedAt: linearTime("09:30") };
  const tickets = Array.from({ length: 202 }, (_, n) => ({
    ...sam,
    ...created,
    id: `ENG-${600 + n}`,
  }));
  org.world.linear.team.ENG?.push(...tickets);
  org.save();
  assert.deepEqual(org.found("10:05"), { "team.pulse": 201 });
  assert.equal(health(org, "10:10"), "ok, team ENG capped at 5,000: the rest unread");
  assert.deepEqual(org.found("11:05"), {});
  assert.equal(health(org, "11:10"), "ok");
});
