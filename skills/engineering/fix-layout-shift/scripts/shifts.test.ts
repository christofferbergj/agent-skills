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

// Stands in for playwright-core. Every navigation runs the real init script in
// a fake window. Each FAKE scenario plays a page or browser that does what a
// real one can: shift, answer with an HTTP status, call the recorder from the
// main frame or an iframe, load an iframe or image that answers 404, lack
// layout-shift entries, or fail to start the observer or to set up.
const FAKE_BROWSER = `
const fs = require("fs");
const scenario = process.env.FAKE;
let record, onResponse, init, observed;
const main = {}, iframe = {}, contexts = [];
const respond = (url, status, frame, navigation) => onResponse && onResponse({ status: () => status,
  url: () => url, frame: () => frame, request: () => ({ isNavigationRequest: () => navigation }) });
const page = {
  mainFrame: () => main,
  on: (_event, fn) => { onResponse = fn; },
  addInitScript: async (fn) => { init = fn; },
  goto: async (url) => {
    const from = (frame, message) => record && record({ frame, page }, message);
    global.window = { __layoutShiftRecord: (m) => from(main, m) };
    observed = undefined;
    global.PerformanceObserver = class {
      static supportedEntryTypes = scenario === "unsupported" ? [] : ["layout-shift"];
      constructor(callback) { observed = callback; }
      observe() {
        if (scenario === "no-observer" || (scenario === "next-unobserved" && url.endsWith("/next")))
          throw new Error("unsupported");
      }
    };
    try { if (init) init(false); } catch {}
    const doc = window.__layoutShiftDoc;
    if (scenario === "shifting" && observed)
      observed({ getEntries: () => [{ startTime: 100, value: 0.1, hadRecentInput: false, sources: [] }] });
    if (scenario === "hostile") {
      from(main, null);
      from(main, { doc, t: "soon", value: 0.1, sources: [{ node: "x\`\\n## Injected", from: "nowhere" }] });
    }
    if (scenario === "iframe") {
      from(main, { doc, t: 0, value: 0.1 });
      from(iframe, { doc: "b" });
      from(iframe, { doc: "b", t: 10, value: 0.05 });
      from(main, { doc, t: 20, value: 0.1 });
      respond("http://localhost:3000/ad", 404, iframe, true);
      respond("http://localhost:3000/logo.png", 404, main, false);
    }
    respond(url, url.endsWith("/404") ? 404 : 200, main, true);
  },
  evaluate: async (fn) => fn(),
  waitForLoadState: async () => {},
  waitForTimeout: async () => {},
  video: () => ({ saveAs: async (file) => fs.writeFileSync(file, "webm") }),
};
module.exports = { chromium: { launch: async () => {
  if (scenario === "no-chrome") throw new Error("Chrome unavailable");
  return {
    newContext: async () => {
      if (scenario === "setup") throw new Error("storageState file missing");
      const ctx = {
        exposeBinding: async (_name, fn) => { record = fn; },
        newPage: async () => { if (scenario === "page-setup") throw new Error("page setup failed"); return page; },
        newCDPSession: async () => ({ send: async () => {} }),
        close: async () => { const i = contexts.indexOf(ctx); if (i >= 0) contexts.splice(i, 1); },
        storageState: async () => ({ cookies: [{ name: "session", value: "signed-in" }], origins: [] }),
      };
      contexts.push(ctx);
      return ctx;
    },
    contexts: () => [...contexts],
    close: async () => console.log("contexts open at close:", contexts.length),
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
function recorded(
  label: string,
  rows: { kind: string; name: string; width: string; video: string }[],
) {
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

const HOME = { kind: "route", name: "/", width: "mobile", video: "home-mobile.webm" };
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
  const pricing = {
    kind: "route",
    name: "/pricing",
    width: "mobile",
    video: "pricing-mobile.webm",
  };
  const dir = project({
    ...recorded("before", [HOME, pricing]),
    ...recorded("after", [HOME]),
    "out/layout-shift/compare/old-mobile.mp4": "old",
  });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Missing: route \/pricing \(mobile\) in after/);
  assert.deepEqual(readdirSync(join(dir, "out/layout-shift/compare")), ["old-mobile.mp4"]);
});

test("refuses to pair two different pages that share a video name", () => {
  const dir = project({
    ...recorded("before", [HOME]),
    ...recorded("after", [{ ...HOME, name: "/home" }]),
  });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 1);
  assert.match(
    result.stderr,
    /Missing: route \/ \(mobile\) in after, route \/home \(mobile\) in before/,
  );
});

test("records and compares a route and a flow that share a name separately", () => {
  const steps = 'flows: { checkout: { route: "/", steps: async () => {} } }';
  const dir = project({ "shifts.config.cjs": config(`routes: ["checkout"], ${steps}`) });
  for (const label of ["before", "after"])
    assert.equal(cli(dir, ["run", "shifts.config.cjs", label]).status, 0);
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 0, result.stderr);
  assert.equal(readdirSync(join(dir, "out/layout-shift/compare")).length, 2);
});

test("compares pages whose names and widths only join up alike", () => {
  const rows = [
    ["checkout", "small (phone", "a"],
    ["checkout (small", "phone", "b"],
  ].map(([name, width, video]) => ({ kind: "flow", name, width, video: `${video}.webm` }));
  const dir = project({ ...recorded("before", rows), ...recorded("after", rows) });
  const result = cli(dir, ["compare", "before", "after"], { PATH: fakeFfmpeg(dir) });
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(readdirSync(join(dir, "out/layout-shift/compare")).sort(), ["a.mp4", "b.mp4"]);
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
  assert.equal(readFileSync(join(dir, "out/layout-shift/before/home-mobile.webm"), "utf8"), "webm");
  assert.equal(existsSync(join(dir, "out/layout-shift/before.incomplete")), false);
});

test("keeps a flow's shifts from before and after it loads another page", () => {
  const flow =
    'flows: { next: { route: "/", steps: (page) => page.goto("http://localhost:3000/next") } }';
  const dir = project({ "shifts.config.cjs": config(flow) });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: "shifting" });
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /× next mobile: 2 shifts, CLS 0\.1/);
  assert.match(
    report(dir),
    /- \*\*100ms\*\*, score 0\.1 \(load\)\n[^]*- \*\*100ms\*\*, score 0\.1 \(flow, page 2\)/,
  );
});

test("keeps the last complete run when the browser can't start", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]'), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: "no-chrome" });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Chrome unavailable/);
  assert.equal(lastRun(dir), "last good run");
});

test("refuses a flow without steps before it measures anything", () => {
  const flow = 'flows: { checkout: { route: "/cart", step: async () => {} } }';
  const dir = project({ "shifts.config.cjs": config(flow), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"]);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /The flow checkout needs steps/);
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

for (const [scenario, browser] of [
  ["no-observer", "whose layout-shift observer can't start"],
  ["unsupported", "in a browser without layout-shift entries"],
]) {
  test(`fails a page ${browser}`, () => {
    const dir = project({ "shifts.config.cjs": config('routes: ["/"]'), ...LAST_RUN });
    const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: scenario });
    assert.equal(result.status, 1);
    assert.match(result.stdout, /observer didn't start/);
    assert.equal(lastRun(dir), "last good run");
  });
}

test("fails a flow that ends on a page the observer didn't start on", () => {
  const flow =
    'flows: { next: { route: "/", steps: (page) => page.goto("http://localhost:3000/next") } }';
  const dir = project({ "shifts.config.cjs": config(flow), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: "next-unobserved" });
  assert.equal(result.status, 1);
  assert.match(result.stdout, /observer didn't start/);
  assert.equal(lastRun(dir), "last good run");
});

for (const [thrown, shown] of [
  ["new Error()", "Error"],
  ["undefined", "Failed without a message"],
]) {
  test(`fails a flow that throws ${thrown}, which has no message`, () => {
    const flow = `flows: { next: { route: "/", steps: async () => { throw ${thrown}; } } }`;
    const dir = project({ "shifts.config.cjs": config(flow), ...LAST_RUN });
    const result = cli(dir, ["run", "shifts.config.cjs", "before"]);
    assert.equal(result.status, 1);
    assert.match(result.stdout, new RegExp(`! next mobile: 0 shifts, CLS 0 \\(${shown}\\)`));
    assert.equal(lastRun(dir), "last good run");
  });
}

test("turns a failure outside the page into a failed row of the report", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]'), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: "setup" });
  assert.equal(result.status, 1);
  assert.match(report(dir, "before.incomplete"), /\*\*Error:\*\* storageState file missing/);
  assert.equal(lastRun(dir), "last good run");
});

test("closes the browser context of each measurement that failed to set up", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/a", "/b"]') });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], { FAKE: "page-setup" });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /2 of 2 measurements failed/);
  assert.match(result.stdout, /contexts open at close: 0/);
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
  const saved = JSON.parse(readFileSync(join(dir, "auth.json"), "utf8"));
  assert.deepEqual(saved.cookies, [{ name: "session", value: "signed-in" }]);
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
