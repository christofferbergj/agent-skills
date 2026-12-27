import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  renameSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { test } from "node:test";

const SCRIPT = join(import.meta.dirname, "session-start.ts");
const SESSION = JSON.stringify({
  session_id: "s1",
  hook_event_name: "SessionStart",
  source: "startup",
});

const NO_T3 = join(tmpdir(), "no-t3-state.sqlite");

function stdout(args: string[], stateDb = NO_T3) {
  const result = spawnSync(process.execPath, [SCRIPT, ...args], {
    input: SESSION,
    encoding: "utf8",
    env: { ...process.env, T3_STATE_DB: stateDb },
  });
  assert.equal(result.status, 0, result.stderr);
  return result.stdout;
}

function run(...args: string[]) {
  return JSON.parse(stdout(args));
}

/** A T3 state database whose one provider thread records session s1 under the given thread. */
function t3State(threadId: string) {
  const path = join(mkdtempSync(join(tmpdir(), "t3-state-")), "statev2.sqlite");
  const db = new DatabaseSync(path);
  db.exec(
    "create table orchestration_v2_projection_provider_threads (thread_id text, payload_json text)",
  );
  db.prepare("insert into orchestration_v2_projection_provider_threads values (?, ?)").run(
    threadId,
    JSON.stringify({ nativeThreadRef: { nativeId: "s1" } }),
  );
  db.close();
  return path;
}

test("loads the skill's rules within both hosts' hook limits", () => {
  const output = run();
  const context: string = output.hookSpecificOutput.additionalContext;

  assert.equal(output.hookSpecificOutput.hookEventName, "SessionStart");
  assert.equal(output.systemMessage, undefined);
  assert.match(context, /\*\*Next\*\*/);
  assert.doesNotMatch(context, /^name: next-options/m);
  assert.doesNotMatch(context, /## Setup|references\/setup\.md/);
  assert.ok(context.length <= 8_500, `${context.length} characters`);
});

test("loads reply-shape's rules under its own name and within the same limit", () => {
  const output = run(join(import.meta.dirname, "..", "..", "reply-shape", "SKILL.md"));
  const context: string = output.hookSpecificOutput.additionalContext;

  assert.equal(output.systemMessage, undefined);
  assert.match(context, /^These are the user's reply rules from the reply-shape skill\./);
  assert.match(context, /## Decision card/);
  assert.doesNotMatch(context, /^name: reply-shape/m);
  assert.doesNotMatch(context, /## Setup/);
  assert.ok(context.length <= 8_500, `${context.length} characters`);
});

test("warns only past the hook limit", () => {
  const dir = mkdtempSync(join(tmpdir(), "rules-"));
  const prefix =
    "These are the user's reply rules from the fixture skill. Follow them when replying to the user.\n\n";
  const sized = (length: number) => {
    const path = join(dir, `${length}.md`);
    writeFileSync(path, `---\nname: fixture\n---\n${"x".repeat(length - prefix.length)}\n`);
    return run(path);
  };

  assert.equal(sized(8_500).systemMessage, undefined);
  assert.match(sized(8_501).systemMessage, /over the 8,500-character hook limit/);
});

test("offers each UI chain in Emil Kowalski's order", () => {
  const context: string = run().hookSpecificOutput.additionalContext;
  const chains = {
    "new UI":
      "/prototype or /design-prototype → /emil-design-eng → /break-ui → /improve-animations review → /learn-taste",
    "app motion":
      "/improve-animations remove → audit → find → /emil-design-eng → /improve-animations performance",
    mobile: "/pick-ui-library → /gestures → /mobile-native → /improve-animations performance",
    "app polish":
      "/break-ui → /fix-layout-shift → /mobile-native → /improve-animations review → /emil-design-eng",
  };
  for (const [label, expected] of Object.entries(chains)) {
    // A chain runs from its label to the next semicolon or full stop, and each → starts a step.
    // /improve-animations names a way to use it after the skill, and a bare word is its next way.
    const chain = new RegExp(`${label} (/[^;.]*)`).exec(context)?.[1] ?? "";
    const steps = chain
      .split("→")
      .map(
        (step) =>
          step.match(/\/improve-animations [a-z]+(?![\w-])|\/[a-z][a-z0-9-]*/g)?.join(" or ") ??
          step.trim(),
      );
    assert.equal(steps.join(" → "), expected, label);
  }
});

test("warns instead of failing the session when the rules are missing", () => {
  const output = run(join(import.meta.dirname, "missing.md"));

  assert.match(output.systemMessage, /missing\.md/);
  assert.equal(output.hookSpecificOutput.additionalContext, output.systemMessage);
});

test("skips a T3 delegated task, whose parent reads its report", () => {
  assert.equal(stdout([], t3State("thread:delegated-task:review-1")), "");
});

test("finds T3's state database under T3CODE_HOME when it's set", () => {
  const home = mkdtempSync(join(tmpdir(), "t3-home-"));
  mkdirSync(join(home, "userdata"));
  renameSync(t3State("thread:delegated-task:review-1"), join(home, "userdata", "statev2.sqlite"));
  const result = spawnSync(process.execPath, [SCRIPT], {
    input: SESSION,
    encoding: "utf8",
    env: { ...process.env, T3_STATE_DB: "", T3CODE_HOME: home },
  });
  assert.equal(result.status, 0, result.stderr);
  assert.equal(result.stdout, "");
});

test("loads the rules in a T3 thread the user talks to", () => {
  const output = JSON.parse(stdout([], t3State("a72e6690-e831-4a9c-b2fa-33af8b371226")));

  assert.match(output.hookSpecificOutput.additionalContext, /\*\*Next\*\*/);
});

test("loads the rules when T3's schema has changed", () => {
  const path = join(mkdtempSync(join(tmpdir(), "t3-state-")), "statev2.sqlite");
  new DatabaseSync(path).close();

  assert.match(run().hookSpecificOutput.additionalContext, /\*\*Next\*\*/);
  assert.match(JSON.parse(stdout([], path)).hookSpecificOutput.additionalContext, /\*\*Next\*\*/);
});

test("every skill the rules offer can be loaded by the agent once the user picks it", () => {
  const skills = join(import.meta.dirname, "..", "..", "..");
  const context: string = run().hookSpecificOutput.additionalContext;
  // User-invoked skills the rules mention but never offer.
  const userInvokedReferences = new Set(["reply-shape"]);
  const named = new Set([...context.matchAll(/(?<![\w./-])\/([a-z][a-z0-9-]+)/g)].map((m) => m[1]));
  const offered = [...named].filter((name) => !userInvokedReferences.has(name));
  const userInvoked = offered.filter((name) => {
    const [file] = readdirSync(skills)
      .map((category) => join(skills, category, name, "SKILL.md"))
      .filter((path) => existsSync(path));
    assert.ok(file, `/${name} is not a skill in this library`);
    const frontmatter = readFileSync(file, "utf8").match(/^---\n([\s\S]*?)\n---\n/)?.[1];
    assert.ok(frontmatter, `/${name} has no frontmatter`);
    return /^disable-model-invocation:\s*true\s*$/m.test(frontmatter);
  });
  assert.deepEqual(userInvoked, [], "Claude Code refuses these when the agent loads them");
});
