/**
 * The scan's ways out: what reaches Executor and the CLIs, and what a failure keeps of its text.
 */
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { Executor, SourceError, failure, runJson } from "../calls.ts";
import { array, number, object, parse, string } from "../parse.ts";

const FAKES = join(dirname(fileURLToPath(import.meta.url)), "fakes.ts");

/** An Executor on the fake probe, for a source listing `listed` and an adapter naming `named`. */
function fakeExecutor(t: { after(fn: () => void): void }, listed: string[], named = listed) {
  const fake = mkdtempSync(join(tmpdir(), "org-assistant-calls-"));
  t.after(() => rmSync(fake, { recursive: true, force: true }));
  const previous = process.env.FAKE;
  process.env.FAKE = fake;
  t.after(() => (previous === undefined ? delete process.env.FAKE : (process.env.FAKE = previous)));
  const executor = new Executor(
    { command: [process.execPath, FAKES, "probe"], account: "acc", tools: listed },
    named,
  );
  return { executor, probed: () => existsSync(join(fake, "probe.jsonl")) };
}

test("the executor refuses a write tool even when the source lists it, and calls nothing", (t) => {
  for (const name of [
    "linear.mark_notification",
    "linear.UpdateInboxNotification",
    "linear.BulkUpdateIssue",
    "linear.EditComment",
    "linear.MergePullRequest",
    "linear.PostComment",
    "linear.ResolveComment",
    "linear.RunAutomation",
    "linear.SubmitPullRequestReview",
    "linear.UpsertProjectUpdateDraft",
    "linear.ShareDocument",
    "linear.PinDocument",
    "linear.EnablePullRequestAutoMerge",
    "linear.PrepareFileUpload",
    "linear.ReportMissingFeature",
    "linear.RerunPullRequestReview",
    "linear.RetryPullRequestCheck",
  ]) {
    const tool = `tools.${name}`;
    const { executor, probed } = fakeExecutor(t, [tool]);
    assert.throws(
      () => executor.call([{ path: tool, input: { id: "n1", read: true } }]),
      (error) => {
        assert.ok(error instanceof SourceError);
        assert.equal(error.message, `${tool} looks like a write, and the scan only reads`);
        return true;
      },
    );
    assert.equal(probed(), false);
  }
});

test("the executor refuses a tool the adapter doesn't name, even when the source lists it", (t) => {
  const { executor, probed } = fakeExecutor(t, ["tools.linear.ListIssues"], []);
  assert.throws(
    () => executor.call([{ path: "tools.linear.ListIssues", input: {} }]),
    /is not in this source's tools/,
  );
  assert.equal(probed(), false);
});

test("calls too big for one command go out in several, with their results in order", (t) => {
  const tool = "tools.linear.RetrieveEntities";
  const { executor } = fakeExecutor(t, [tool]);
  writeFileSync(
    join(process.env.FAKE ?? "", "world.json"),
    JSON.stringify({ linear: { mine: [], issues: {}, team: { A: [], B: [], C: [] } } }),
  );
  // Linux takes 128 KiB in one argument and macOS 1 MiB in all; the padding passes both.
  const pad = "é".repeat(200);
  const keys = Array.from({ length: 3000 }, (_, n) => "ABC"[n % 3] ?? "");
  const calls = keys.map((id) => ({
    path: tool,
    input: { entities: [{ type: "Team", id }], pad },
  }));
  const team = object({ entities: array(object({ key: string })) });
  const read = executor.call(calls).map((value) => parse(team, value).entities[0]?.key);
  assert.deepEqual(read, keys);
});

test("a failure keeps its category and drops its text", () => {
  const cases: [unknown, string, boolean][] = [
    ["UNAUTHORIZED: PRIVATE-CANARY", "x: sign-in expired", true],
    [{ message: "token_revoked for PRIVATE-CANARY" }, "x: sign-in expired", true],
    ["429 Too Many Requests: PRIVATE-CANARY", "x: rate limited", false],
    ["HTTP 502 while reading PRIVATE-CANARY", "x: failed (HTTP 502)", false],
    ["PRIVATE-CANARY", "x: failed", false],
    [undefined, "x: failed", false],
  ];
  for (const [text, message, auth] of cases) {
    const error = failure("x", text);
    assert.equal(error.message, message);
    assert.equal(error.auth, auth);
  }
});

test("a CLI's JSON is read after a warning line, and an unknown shape fails naming the field only", () => {
  const print = (out: string) => [
    process.execPath,
    "-e",
    `process.stdout.write(${JSON.stringify(out)})`,
  ];
  assert.deepEqual(runJson(print("warning: old config\n[1, 2]\n"), "x", array(number)), [1, 2]);
  assert.throws(() => runJson(print('{"a": "PRIVATE-CANARY"}'), "x", object({ a: number })), {
    message: "x: unexpected response at a",
  });
  assert.throws(() => runJson(print("no json here"), "x", string), {
    message: "x: no JSON in its output",
  });
});
