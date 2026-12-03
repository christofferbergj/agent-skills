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

// Stands in for playwright-core. Each FAKE scenario plays a page that does what
// a real one can: answer with an HTTP status, call the recorder from the main
// frame or an iframe, load an iframe or image that answers 404, or fail to
// start the observer.
const FAKE_BROWSER = `
const scenario = process.env.FAKE;
let record, onResponse, init;
const main = {}, iframe = {};
const respond = (url, status, frame, navigation) => onResponse && onResponse({ status: () => status,
  url: () => url, frame: () => frame, request: () => ({ isNavigationRequest: () => navigation }) });
const page = {
  mainFrame: () => main,
  on: (_event, fn) => { onResponse = fn; },
  addInitScript: async (fn) => { init = fn; },
  goto: async (url) => {
    const from = (frame, message) => record && record({ frame, page }, message);
    if (scenario === "no-observer") {
      global.window = { __layoutShiftRecord: (m) => from(main, m) };
      global.PerformanceObserver = class { observe() { throw new Error("unsupported"); } };
      try { init(false); } catch {}
    } else {
      from(main, { doc: "a" });
    }
    if (scenario === "hostile") {
      from(main, null);
      from(main, { doc: "a", t: "soon", value: 0.1, sources: [{ node: "x\`\\n## Injected", from: "nowhere" }] });
    }
    if (scenario === "iframe") {
      from(main, { doc: "a", t: 0, value: 0.1 });
      from(iframe, { doc: "b" });
      from(iframe, { doc: "b", t: 10, value: 0.05 });
      from(main, { doc: "a", t: 20, value: 0.1 });
    }
    if (scenario === "iframe") {
      respond("http://localhost:3000/ad", 404, iframe, true);
      respond("http://localhost:3000/logo.png", 404, main, false);
    }
    respond(url, url.endsWith("/404") ? 404 : 200, main, true);
  },
  evaluate: async () => {},
  waitForLoadState: async () => {},
  waitForTimeout: async () => {},
  video: () => null,
};
const ctx = {
  exposeBinding: async (_name, fn) => { record = fn; },
  newPage: async () => page,
  newCDPSession: async () => ({ send: async () => {} }),
  close: async () => {},
  storageState: async () => ({ cookies: [], origins: [] }),
};
module.exports = { chromium: { launch: async () => {
  if (scenario === "no-chrome") throw new Error("Chrome unavailable");
  return {
    newContext: async () => { if (scenario === "setup") throw new Error("storageState file missing"); return ctx; },
    close: async () => {},
  };
} } };`;

// A project folder with the given files and the fake browser, where the script runs as an agent copies it.
function project(files: Record<string, string> = {}) {
  const dir = mkdtempSync(join(tmpdir(), "layout-shift-"));
  const all = { "node_modules/playwright-core/index.js": FAKE_BROWSER, ...files };
  for (const [file, text] of Object.entries(all)) {
    mkdirSync(dirname(join(dir, file)), { recursive: true });
    writeFileSync(join(dir, file), text);
  }
  return dir;
}

function cli(dir: string, args: string[], env: Record<string, string> = {}, input = "") {
  return spawnSync(process.execPath, [SCRIPT, ...args], {
    cwd: dir,
    encoding: "utf8",
    input,
    env: { PATH: dirname(process.execPath), NODE_PATH: join(dir, "node_modules"), ...env },
  });
}

function config(fields: string) {
  return `module.exports = { baseURL: "http://localhost:3000", widths: { mobile: [390, 844] }, ${fields} };`;
}

// A complete run as run publishes it: a report and one video per row.
function recorded(label: string, rows: { name: string; width: string; video: string }[]) {
  const files: Record<string, string> = {
    [`out/layout-shift/${label}/report.json`]: JSON.stringify(rows),
  };
  for (const row of rows) files[`out/layout-shift/${label}/${row.video}`] = "";
  return files;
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

const HOME = { name: "/", width: "mobile", video: "home-mobile.webm" };
const LAST_RUN = { "out/layout-shift/before/report.md": "last good run" };
const lastRun = (dir: string) =>
  readFileSync(join(dir, "out/layout-shift/before/report.md"), "utf8");
const report = (dir: string, label = "before") =>
  readFileSync(join(dir, `out/layout-shift/${label}/report.md`), "utf8");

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

test("gives every target and width its own stable video name", () => {
  const measurements = [
    { kind: "route", name: "/", width: "mobile" },
    { kind: "route", name: "/home", width: "mobile" },
    { kind: "route", name: "/pricing", width: "mobile" },
    { kind: "flow", name: "pricing", width: "mobile" },
    { kind: "route", name: "/projects", width: "mobile" },
    { kind: "route", name: "/projects", width: "Mobile!" },
    { kind: "route", name: "/about", width: "desktop" },
  ];
  const names = artifactNames(measurements);
  assert.equal(new Set(names).size, measurements.length);
  assert.equal(names[6], "about-desktop.webm");
  assert.deepEqual(artifactNames(measurements), names);
});

test("refuses a route listed twice", () => {
  const route = { kind: "route", name: "/pricing", width: "mobile" };
  assert.throws(() => artifactNames([route, route]), /listed twice/);
});

test("builds one comparison video per page", () => {
  const dir = project({ ...recorded("before", [HOME]), ...recorded("after", [HOME]) });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(readdirSync(join(dir, "out/layout-shift/compare")), ["home-mobile.mp4"]);
});

test("replaces the last comparison instead of mixing old videos in", () => {
  const dir = project({
    ...recorded("before", [HOME]),
    ...recorded("after", [HOME]),
    "out/layout-shift/compare/old-mobile.mp4": "old",
  });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(readdirSync(join(dir, "out/layout-shift/compare")), ["home-mobile.mp4"]);
});

test("refuses to compare runs that cover different pages and keeps the last comparison", () => {
  const pricing = { name: "/pricing", width: "mobile", video: "pricing-mobile.webm" };
  const dir = project({
    ...recorded("before", [HOME, pricing]),
    ...recorded("after", [HOME]),
    "out/layout-shift/compare/old-mobile.mp4": "old",
  });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Missing: \/pricing \(mobile\) in after/);
  assert.deepEqual(readdirSync(join(dir, "out/layout-shift/compare")), ["old-mobile.mp4"]);
});

test("refuses to pair two different pages that share a video name", () => {
  const dir = project({
    ...recorded("before", [HOME]),
    ...recorded("after", [{ name: "/home", width: "mobile", video: "home-mobile.webm" }]),
  });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Missing: \/ \(mobile\) in after, \/home \(mobile\) in before/);
});

test("refuses to replace the last comparison with an empty one", () => {
  const dir = project({
    ...recorded("before", []),
    ...recorded("after", []),
    "out/layout-shift/compare/old-mobile.mp4": "old",
  });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /no pages to compare/);
  assert.deepEqual(readdirSync(join(dir, "out/layout-shift/compare")), ["old-mobile.mp4"]);
});

test("says how to get ffmpeg when it isn't on the PATH", () => {
  const dir = project({ ...recorded("before", [HOME]), ...recorded("after", [HOME]) });
  const result = cli(dir, ["compare", "before", "after"]);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /ffmpeg isn't on the PATH/);
});

test("publishes a complete run in place of the last one", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]'), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"]);
  assert.equal(result.status, 0, result.stderr);
  assert.match(report(dir), /\| \/ \| mobile \| 0 \| 0 \|/);
  assert.equal(existsSync(join(dir, "out/layout-shift/before.incomplete")), false);
});

test("keeps the last complete run when the browser can't start", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]'), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: "no-chrome" });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Chrome unavailable/);
  assert.equal(lastRun(dir), "last good run");
});

test("refuses a config with nothing to measure and keeps the last complete run", () => {
  const dir = project({ "shifts.config.cjs": config("routes: []"), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"]);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /no routes, flows, or widths/);
  assert.equal(lastRun(dir), "last good run");
});

test("reports a page that answers 404 as failed and keeps the last complete run", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/", "/404"]'), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"]);
  assert.equal(result.status, 1);
  assert.match(result.stdout, /! \/404 mobile: 0 shifts, CLS 0 \(HTTP 404 from \/404\)/);
  assert.match(result.stderr, /1 of 2 measurements failed/);
  assert.equal(lastRun(dir), "last good run");
  assert.match(report(dir, "before.incomplete"), /\| \/404 \| mobile \| failed \|/);
});

test("fails a flow that lands on an error page", () => {
  const flow =
    'flows: { next: { route: "/", steps: (page) => page.goto("http://localhost:3000/404") } }';
  const dir = project({ "shifts.config.cjs": config(flow), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"]);
  assert.equal(result.status, 1);
  assert.match(result.stdout, /HTTP 404 from \/404/);
  assert.equal(lastRun(dir), "last good run");
});

test("fails a page whose layout-shift observer can't start", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]'), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: "no-observer" });
  assert.equal(result.status, 1);
  assert.match(result.stdout, /observer never started/);
  assert.equal(lastRun(dir), "last good run");
});

test("turns a failure outside the page into a failed row of the report", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]'), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: "setup" });
  assert.equal(result.status, 1);
  assert.match(report(dir, "before.incomplete"), /\*\*Error:\*\* storageState file missing/);
  assert.equal(lastRun(dir), "last good run");
});

test("judges the page by its own shifts and load, not its iframes' or images'", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]') });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: "iframe" });
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /× \/ mobile: 2 shifts, CLS 0\.2/);
  assert.doesNotMatch(report(dir), /page 2/);
});

test("a page script calling the recorder can't break the report", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]') });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: "hostile" });
  assert.equal(result.status, 0, result.stderr);
  assert.doesNotMatch(report(dir), /^## Injected/m);
  assert.match(report(dir), /- \*\*0ms\*\*, score 0\.1 \(load\)/);
  assert.match(report(dir), /^ {2}- `x## Injected` $/m);
});

test("login asks for storageState before it opens a browser", () => {
  const dir = project({
    "shifts.config.cjs": 'module.exports = { baseURL: "http://localhost:3000" };',
    "node_modules/playwright-core/index.js":
      'require("fs").writeFileSync("launched", ""); module.exports = {};',
  });
  const result = cli(dir, ["login", "shifts.config.cjs"]);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Set storageState in the config/);
  assert.equal(existsSync(join(dir, "launched")), false);
});

test("login replaces an older session with one only its owner can read", () => {
  const dir = project({
    "shifts.config.cjs": config('storageState: "auth.json"'),
    "auth.json": "{}",
  });
  chmodSync(join(dir, "auth.json"), 0o644);
  const result = cli(dir, ["login", "shifts.config.cjs"], {}, "\n");
  assert.equal(result.status, 0, result.stderr);
  assert.equal(statSync(join(dir, "auth.json")).mode & 0o777, 0o600);
  assert.deepEqual(readdirSync(dir).sort(), ["auth.json", "node_modules", "shifts.config.cjs"]);
});

test("login creates the folders its storageState path names", () => {
  const dir = project({
    "shifts.config.cjs": config('storageState: "playwright/.auth/user.json"'),
  });
  const result = cli(dir, ["login", "shifts.config.cjs"], {}, "\n");
  assert.equal(result.status, 0, result.stderr);
  assert.equal(statSync(join(dir, "playwright/.auth/user.json")).mode & 0o777, 0o600);
});
