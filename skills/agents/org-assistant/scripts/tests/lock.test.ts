/**
 * The locks: one scan of an organisation at a time, and one ledger command at a time, held by the
 * kernel so nothing a dead process left keeps a later run out; and a scan of every organisation,
 * which runs each in a process of its own.
 */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { chmodSync, existsSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";

import { FLOCK, Org, utc } from "./helpers.ts";

const SKIPPED = /acme: another scan holds the lock; skipping this one/;

test("a scan skips while another holds the lock, and writes nothing", (t) => {
  const org = new Org(t);
  org.hold(t, ".lock");
  const done = org.cli(["scan", "acme"], utc("08:30"));
  assert.equal(done.code, 0);
  assert.match(done.stderr, SKIPPED);
  assert.equal(existsSync(org.statePath("snapshot.json")), false);
});

test("a lock file a dead scan left, even one naming a live process, keeps no scan out", (t) => {
  const org = new Org(t);
  mkdirSync(org.statePath(""), { recursive: true });
  const holder = { pid: process.pid, started: "2026-11-26T07:00:00.000Z" };
  writeFileSync(org.statePath(".lock"), JSON.stringify(holder));
  org.scan("08:30");
  assert.ok(org.snapshot().last_scan);
});

test("a scan killed while it holds the lock leaves the next one free to run", async (t) => {
  // Only a kernel lock ends with its process. A plain-file one stays, and the test of a run without
  // flock covers one left behind.
  if (!FLOCK) return t.skip("needs flock(1)");
  const org = new Org(t);
  org.world.t3.show_ms = 20_000;
  org.save();
  const scan = spawn(process.execPath, org.argv(["scan", "acme"], utc("08:30")), {
    env: org.env(),
    stdio: "ignore",
  });
  t.after(() => scan.kill("SIGKILL"));
  // Wait until the scan is inside its run, at its slow `thread show`, before probing the lock.
  // A deadline, not a count of tries: a slow runner can take seconds to start Node.
  const deadline = Date.now() + 60_000;
  while (org.shown().length === 0) {
    assert.ok(Date.now() < deadline, "the scan never reached its thread show");
    await delay(50);
  }
  assert.ok(org.locked(".lock"), "the scan holds no lock while it runs");
  scan.kill("SIGKILL");
  await once(scan, "exit");
  delete org.world.t3.show_ms;
  org.save();
  assert.doesNotMatch(org.scan("08:30").stderr, SKIPPED);
  assert.ok(org.snapshot().last_scan);
});

test("a scan that fails its unit still lets go of its lock", (t) => {
  const org = new Org(t);
  org.world.t3.assistant = null;
  org.save();
  for (const clock of ["08:30", "09:05"]) org.scan(clock);
  org.scan("10:05", { code: 1 });
  assert.equal(org.locked(".lock"), false);
  assert.doesNotMatch(org.scan("11:05", { code: 1 }).stderr, SKIPPED);
});

test("a dry run takes no lock, so it reads even while a scan runs", (t) => {
  const org = new Org(t);
  org.hold(t, ".lock");
  const report = org.report("08:30", { flags: ["--dry-run"] });
  assert.equal(report.first, true);
  assert.equal(existsSync(org.statePath("snapshot.json")), false);
});

/** A run on a machine without flock(1). */
const NO_FLOCK = { ORG_ASSISTANT_FLOCK: "/invented/no/flock" };
/** Where util-linux installs flock(1), for a run whose PATH lacks it. */
const installed = ["/usr/bin/flock", "/bin/flock"].some((place) => existsSync(place));

test("without flock the lock is a plain file: the scan says so, and one left behind keeps the next out", (t) => {
  const org = new Org(t);
  const done = org.cli(["scan", "acme"], utc("08:30"), NO_FLOCK);
  assert.equal(done.code, 0, done.stderr);
  assert.match(done.stderr, /locks here are plain files, as .*\.lock-backend records/);
  assert.ok(org.snapshot().last_scan);
  assert.equal(existsSync(org.statePath(".lock.held")), false);
  writeFileSync(org.statePath(".lock.held"), "");
  assert.match(org.cli(["scan", "acme"], utc("09:05"), NO_FLOCK).stderr, SKIPPED);
  // A run that has flock takes the plain-file lock the folder records too.
  assert.match(org.cli(["scan", "acme"], utc("09:05")).stderr, SKIPPED);
});

test(
  "a run without flock on its PATH finds it by path, so it takes the same lock",
  { skip: !installed },
  (t) => {
    const org = new Org(t);
    org.scan("08:30");
    org.hold(t, ".lock");
    const done = org.cli(["scan", "acme"], utc("09:05"), { PATH: join(org.fake, "bin") });
    assert.equal(done.code, 0, done.stderr);
    assert.match(done.stderr, SKIPPED);
    assert.equal(org.sent().length, 0);
  },
);

test("a folder that records plain-file locks never runs flock", (t) => {
  const org = new Org(t);
  mkdirSync(org.statePath(""), { recursive: true });
  writeFileSync(org.statePath(".lock-backend"), "file\n");
  const calls = join(org.fake, "flock-calls");
  const fake = join(org.fake, "flock");
  writeFileSync(fake, `#!/bin/sh\necho "$@" >> "${calls}"\n`);
  chmodSync(fake, 0o755);
  const env = { ORG_ASSISTANT_FLOCK: fake };
  assert.equal(org.cli(["scan", "acme"], utc("08:30"), env).code, 0);
  assert.equal(org.cli(["ledger", "acme", "log", "told", "first"], undefined, env).code, 0);
  assert.equal(existsSync(calls), false);
});

test("a run that can't take the lock the folder records fails its organisation, naming the record", (t) => {
  const org = new Org(t);
  mkdirSync(org.statePath(""), { recursive: true });
  writeFileSync(org.statePath(".lock-backend"), "flock\n");
  const scan = org.cli(["scan", "acme"], utc("09:05"), NO_FLOCK);
  assert.equal(scan.code, 1);
  assert.match(
    scan.stderr,
    /acme\/\.lock-backend: records flock locks, and this run can't find flock/,
  );
  assert.equal(org.sent().length, 0);
  const edit = org.cli(["ledger", "acme", "log", "told", "without flock"], undefined, NO_FLOCK);
  assert.equal(edit.code, 1);
  assert.match(edit.stderr, /\.lock-backend: records flock locks/);
});

test("ledger commands run at once each land", async (t) => {
  const org = new Org(t);
  org.ledger(["log", "told", "first"]);
  const edits = Array.from({ length: 12 }, (_, n) =>
    spawn(process.execPath, org.argv(["ledger", "acme", "log", "told", `edit ${n}`]), {
      env: org.env({ ORG_ASSISTANT_LOCK_WAIT: "30" }),
      stdio: "ignore",
    }),
  );
  const codes = await Promise.all(edits.map(async (edit) => (await once(edit, "exit"))[0]));
  assert.deepEqual(
    codes,
    edits.map(() => 0),
  );
  assert.equal(org.ledgerState().log.length, 13);
});

test("a ledger command waits for the one before it, not for a scan", (t) => {
  const org = new Org(t);
  org.hold(t, ".lock");
  assert.equal(
    org.ledger(["delivered", "acme-20261126-1005-1"]),
    "batch acme-20261126-1005-1 delivered",
  );
  org.hold(t, ".ledger.lock");
  const done = org.cli(["ledger", "acme", "delivered", "acme-20261126-1105-2"]);
  assert.equal(done.code, 1);
  assert.match(done.stderr, /another ledger command holds it; run this again/);
});

test("a ledger command that only reads takes no lock, and creates no file", (t) => {
  const org = new Org(t);
  assert.match(org.ledger(["show"]), /"delivered": \[\]/);
  assert.match(org.ledger(["call", "show"]), /^no open call/);
  assert.equal(existsSync(org.statePath("")), false);
  org.ledger(["log", "told", "first"]);
  org.hold(t, ".ledger.lock");
  assert.match(org.ledger(["show"]), /"text": "first"/);
});

test("a scan of every organisation runs each apart, so one whose state can't be written fails alone", (t) => {
  const org = new Org(t);
  org.writeRaw("aaa", JSON.stringify({ ...org.profile(), org: "aaa" }));
  mkdirSync(join(org.root, "state"), { recursive: true });
  writeFileSync(join(org.root, "state", "aaa"), "a file where aaa's state folder belongs");
  const done = org.cli(["scan"], utc("08:30"));
  assert.equal(done.code, 1);
  assert.match(done.stderr, /state\/aaa\/\.lock: can't be locked/);
  assert.ok(org.snapshot().last_scan);
});
