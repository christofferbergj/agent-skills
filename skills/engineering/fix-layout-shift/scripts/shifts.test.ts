import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import {
  chmodSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";

const SCRIPT = join(import.meta.dirname, "shifts.cjs");
const { artifactNames, cls } = createRequire(import.meta.url)(SCRIPT);

// A project folder with the given files, where the script runs as an agent copies it.
function project(files: Record<string, string> = {}) {
  const dir = mkdtempSync(join(tmpdir(), "layout-shift-"));
  for (const [file, text] of Object.entries(files)) {
    mkdirSync(dirname(join(dir, file)), { recursive: true });
    writeFileSync(join(dir, file), text);
  }
  return dir;
}

function cli(dir: string, args: string[], env: Record<string, string> = {}) {
  return spawnSync(process.execPath, [SCRIPT, ...args], {
    cwd: dir,
    encoding: "utf8",
    env: { PATH: dirname(process.execPath), ...env },
  });
}

// Stands in for Homebrew's ffmpeg: writes the output file its last argument names.
function fakeFfmpeg(dir: string) {
  const bin = join(dir, "bin");
  mkdirSync(bin);
  writeFileSync(
    join(bin, "ffmpeg"),
    `#!${process.execPath}\nrequire("fs").writeFileSync(process.argv.at(-1), "mp4");\n`,
  );
  chmodSync(join(bin, "ffmpeg"), 0o755);
  return `${bin}:${dirname(process.execPath)}`;
}

const CONFIG = 'module.exports = { baseURL: "http://localhost:3000", routes: ["/"] };';

test("keeps tiny shifts in the score instead of rounding each to zero", () => {
  const shifts = Array.from({ length: 10 }, (_, i) => ({ t: i * 30, value: 0.00004 }));
  assert.equal(cls(shifts), 0.0004);
});

test("starts a new scoring window at 1 s between shifts and at 5 s of window", () => {
  assert.equal(cls([0, 1000].map((t) => ({ t, value: 0.1 }))), 0.1);
  assert.equal(cls([0, 900, 1800, 2700, 3600, 4500, 5000].map((t) => ({ t, value: 0.1 }))), 0.6);
});

test("never joins shifts from two documents into one window", () => {
  const shifts = [
    { t: 900, value: 0.1, doc: 1 },
    { t: 950, value: 0.1, doc: 2 },
  ];
  assert.equal(cls(shifts), 0.1);
});

test("leaves out shifts the user's input caused", () => {
  assert.equal(cls([{ t: 0, value: 0.3, afterInput: true }]), 0);
});

test("gives routes and flows that slug alike their own stable file names", () => {
  const targets = [
    { kind: "route", name: "/" },
    { kind: "route", name: "/home" },
    { kind: "route", name: "/pricing" },
    { kind: "flow", name: "pricing" },
    { kind: "route", name: "/projects" },
  ];
  const names = artifactNames(targets);
  assert.equal(new Set(names).size, targets.length);
  assert.equal(names[4], "projects");
  assert.deepEqual(artifactNames(targets), names);
});

test("refuses a route listed twice", () => {
  const route = { kind: "route", name: "/pricing" };
  assert.throws(() => artifactNames([route, route]), /listed twice/);
});

test("builds one comparison video per page", () => {
  const dir = project({
    "out/layout-shift/before/home-mobile.webm": "",
    "out/layout-shift/after/home-mobile.webm": "",
  });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(readdirSync(join(dir, "out/layout-shift/compare")), ["home-mobile.mp4"]);
});

test("replaces the last comparison instead of mixing old videos in", () => {
  const dir = project({
    "out/layout-shift/before/home-mobile.webm": "",
    "out/layout-shift/after/home-mobile.webm": "",
    "out/layout-shift/compare/old-mobile.mp4": "old",
  });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(readdirSync(join(dir, "out/layout-shift/compare")), ["home-mobile.mp4"]);
});

test("refuses to compare runs that cover different pages and keeps the last comparison", () => {
  const dir = project({
    "out/layout-shift/before/home-mobile.webm": "",
    "out/layout-shift/before/pricing-mobile.webm": "",
    "out/layout-shift/after/home-mobile.webm": "",
    "out/layout-shift/compare/old-mobile.mp4": "old",
  });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Missing: after\/pricing-mobile\.webm/);
  assert.deepEqual(readdirSync(join(dir, "out/layout-shift/compare")), ["old-mobile.mp4"]);
});

test("says how to get ffmpeg when it isn't on the PATH", () => {
  const dir = project({
    "out/layout-shift/before/home-mobile.webm": "",
    "out/layout-shift/after/home-mobile.webm": "",
  });
  const result = cli(dir, ["compare", "before", "after"]);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /ffmpeg isn't on the PATH/);
});

test("keeps the last complete run when the browser can't start", () => {
  const dir = project({
    "shifts.config.cjs": CONFIG,
    "out/layout-shift/before/report.md": "last good run",
    "node_modules/playwright-core/index.js":
      'module.exports = { chromium: { launch: async () => { throw new Error("Chrome unavailable") } } };',
  });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], {
    NODE_PATH: join(dir, "node_modules"),
  });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Chrome unavailable/);
  assert.equal(
    readFileSync(join(dir, "out/layout-shift/before/report.md"), "utf8"),
    "last good run",
  );
});

test("reports a page that answers 404 as failed and keeps the last complete run", () => {
  const browser = `
    const page = {
      addInitScript: async () => {},
      goto: async () => ({ ok: () => false, status: () => 404 }),
      waitForLoadState: async () => {},
      waitForTimeout: async () => {},
      video: () => null,
    };
    const ctx = {
      exposeBinding: async () => {},
      newPage: async () => page,
      newCDPSession: async () => ({ send: async () => {} }),
      close: async () => {},
    };
    module.exports = { chromium: { launch: async () => ({ newContext: async () => ctx, close: async () => {} }) } };`;
  const dir = project({
    "shifts.config.cjs": CONFIG,
    "out/layout-shift/before/report.md": "last good run",
    "node_modules/playwright-core/index.js": browser,
  });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], {
    NODE_PATH: join(dir, "node_modules"),
  });
  assert.equal(result.status, 1);
  assert.match(result.stdout, /! \/ mobile: 0 shifts, CLS 0 \(HTTP 404 from \/\)/);
  assert.match(result.stderr, /2 of 2 measurements failed/);
  assert.equal(
    readFileSync(join(dir, "out/layout-shift/before/report.md"), "utf8"),
    "last good run",
  );
  const report = readFileSync(join(dir, "out/layout-shift/before.incomplete/report.md"), "utf8");
  assert.match(report, /\| \/ \| mobile \| failed \|/);
});

test("login asks for storageState before it opens a browser", () => {
  const dir = project({
    "shifts.config.cjs": 'module.exports = { baseURL: "http://localhost:3000" };',
    "node_modules/playwright-core/index.js":
      'require("fs").writeFileSync("launched", ""); module.exports = {};',
  });
  const result = cli(dir, ["login", "shifts.config.cjs"], { NODE_PATH: join(dir, "node_modules") });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Set storageState in the config/);
  assert.equal(existsSync(join(dir, "launched")), false);
});

test("login saves the session readable by its owner only", () => {
  const browser = `
    const ctx = {
      newPage: async () => ({ goto: async () => {} }),
      storageState: async () => ({ cookies: [], origins: [] }),
    };
    module.exports = { chromium: { launch: async () => ({ newContext: async () => ctx, close: async () => {} }) } };`;
  const dir = project({
    "shifts.config.cjs":
      'module.exports = { baseURL: "http://localhost:3000", storageState: "auth.json" };',
    "auth.json": "{}",
    "node_modules/playwright-core/index.js": browser,
  });
  chmodSync(join(dir, "auth.json"), 0o644);
  const result = spawnSync(process.execPath, [SCRIPT, "login", "shifts.config.cjs"], {
    cwd: dir,
    encoding: "utf8",
    input: "\n",
    env: { PATH: dirname(process.execPath), NODE_PATH: join(dir, "node_modules") },
  });
  assert.equal(result.status, 0, result.stderr);
  assert.equal(statSync(join(dir, "auth.json")).mode & 0o777, 0o600);
});

test("a page script calling the recorder can't break the report", () => {
  // The fake browser plays a page that calls the exposed binding itself with hostile values.
  const browser = `
    let record;
    const page = {
      addInitScript: async () => {},
      goto: async () => {
        record(null, { doc: "a" });
        record(null, null);
        record(null, { doc: "a", t: "soon", value: 0.1, sources: [{ node: "x\`\\n## Injected", from: "nowhere" }] });
        return { ok: () => true, status: () => 200 };
      },
      waitForLoadState: async () => {},
      waitForTimeout: async () => {},
      video: () => null,
    };
    const ctx = {
      exposeBinding: async (_name, fn) => { record = fn; },
      newPage: async () => page,
      newCDPSession: async () => ({ send: async () => {} }),
      close: async () => {},
    };
    module.exports = { chromium: { launch: async () => ({ newContext: async () => ctx, close: async () => {} }) } };`;
  const dir = project({
    "shifts.config.cjs": CONFIG,
    "out/layout-shift/before/report.md": "last good run",
    "node_modules/playwright-core/index.js": browser,
  });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], {
    NODE_PATH: join(dir, "node_modules"),
  });
  assert.equal(result.status, 0, result.stderr);
  const report = readFileSync(join(dir, "out/layout-shift/before/report.md"), "utf8");
  assert.doesNotMatch(report, /^## Injected/m);
  assert.match(report, /- \*\*0ms\*\*, score 0\.1 \(load\)/);
  assert.match(report, /  - `x## Injected` $/m);
});
