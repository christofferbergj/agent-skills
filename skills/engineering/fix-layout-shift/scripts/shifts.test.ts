import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import {
  chmodSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, test } from "node:test";

const SCRIPT = join(import.meta.dirname, "shifts.cjs");
const { artifactNames, cls } = createRequire(import.meta.url)(SCRIPT);

const FAKE_BROWSER = readFileSync(join(import.meta.dirname, "fake-playwright.cjs"), "utf8");
const dirs: string[] = [];
after(() => {
  for (const dir of dirs) rmSync(dir, { recursive: true, force: true });
});

// A project folder with the given files and the fake browser, where the script runs as an agent copies it.
function project(files: Record<string, string> = {}) {
  const dir = mkdtempSync(join(tmpdir(), "layout-shift-"));
  dirs.push(dir);
  const all = { "node_modules/playwright-core/index.js": FAKE_BROWSER, ...files };
  for (const [file, text] of Object.entries(all)) {
    mkdirSync(dirname(join(dir, file)), { recursive: true });
    writeFileSync(join(dir, file), text);
  }
  return dir;
}

// What the fake browser and its pages do; fake-playwright.cjs lists the fields.
const fake = (spec: object) => ({ FAKE: JSON.stringify(spec) });

// The script runs with only the project's bin folder on the PATH, where
// fakeFfmpeg puts its ffmpeg, so a real ffmpeg on the machine never answers.
function cli(dir: string, args: string[], env: Record<string, string> = {}, input = "") {
  return spawnSync(process.execPath, [SCRIPT, ...args], {
    cwd: dir,
    encoding: "utf8",
    input,
    env: { PATH: join(dir, "bin"), NODE_PATH: join(dir, "node_modules"), ...env },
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

// Stands in for Homebrew's ffmpeg: writes the output file its last argument
// names and exits with the given code.
function fakeFfmpeg(dir: string, code = 0) {
  const bin = join(dir, "bin");
  mkdirSync(bin);
  writeFileSync(
    join(bin, "ffmpeg"),
    `#!${process.execPath}\nrequire("fs").writeFileSync(process.argv.at(-1), "mp4");\nprocess.exit(${code});\n`,
  );
  chmodSync(join(bin, "ffmpeg"), 0o755);
}

const HOME = { kind: "route", name: "/", width: "mobile", video: "home-mobile.webm" };
const LAST_RUN = { "out/layout-shift/before/report.md": "last good run" };
const OLD_COMPARISON = { "out/layout-shift/compare/old-mobile.mp4": "old" };
const lastRun = (dir: string) =>
  readFileSync(join(dir, "out/layout-shift/before/report.md"), "utf8");
const report = (dir: string, label = "before") =>
  readFileSync(join(dir, `out/layout-shift/${label}/report.md`), "utf8");
const comparison = (dir: string) => readdirSync(join(dir, "out/layout-shift/compare")).sort();
const flowTo = (path: string) =>
  `flows: { next: { route: "/", steps: (page) => page.goto("http://localhost:3000${path}") } }`;

// Runs a config that can't be measured in full: run exits 1, and the last
// complete run stays in place.
function failedRun(fields: string, spec: object = {}) {
  const dir = project({ "shifts.config.cjs": config(fields), ...LAST_RUN });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], fake(spec));
  assert.equal(result.status, 1, result.stdout);
  assert.equal(lastRun(dir), "last good run");
  return { dir, result };
}

// Compares the before and after runs with a fake ffmpeg that exits with code.
function compareRuns(dir: string, code = 0) {
  fakeFfmpeg(dir, code);
  return cli(dir, ["compare", "before", "after"]);
}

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

test("gives every target and width its own video name, and keeps names that don't collide", () => {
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
});

test("never numbers a colliding name into another route's name", () => {
  const routes = ["/", "/home", "/home-1"];
  const names = artifactNames(routes.map((name) => ({ kind: "route", name, width: "mobile" })));
  assert.equal(new Set(names).size, routes.length);
});

test("refuses a route listed twice", () => {
  const route = { kind: "route", name: "/pricing", width: "mobile" };
  assert.throws(() => artifactNames([route, route]), /listed twice/);
});

test("builds one comparison video per page in place of the last comparison", () => {
  const dir = project({
    ...recorded("before", [HOME]),
    ...recorded("after", [HOME]),
    ...OLD_COMPARISON,
  });
  const result = compareRuns(dir);
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(comparison(dir), ["home-mobile.mp4"]);
});

test("refuses to compare runs that cover different pages and keeps the last comparison", () => {
  const pricing = { ...HOME, name: "/pricing", video: "pricing-mobile.webm" };
  const dir = project({
    ...recorded("before", [HOME, pricing]),
    ...recorded("after", [HOME]),
    ...OLD_COMPARISON,
  });
  const result = compareRuns(dir);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Missing: route \/pricing \(mobile\) in after\. Rerun after/);
  assert.deepEqual(comparison(dir), ["old-mobile.mp4"]);
});

test("refuses to pair two different pages that share a video name", () => {
  const dir = project({
    ...recorded("before", [HOME]),
    ...recorded("after", [{ ...HOME, name: "/home" }]),
  });
  const result = compareRuns(dir);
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
  const result = compareRuns(dir);
  assert.equal(result.status, 0, result.stderr);
  assert.equal(comparison(dir).length, 2);
});

test("compares pages whose names and widths only join up alike", () => {
  const rows = [
    ["checkout", "small (phone", "a"],
    ["checkout (small", "phone", "b"],
  ].map(([name, width, video]) => ({ kind: "flow", name, width, video: `${video}.webm` }));
  const dir = project({ ...recorded("before", rows), ...recorded("after", rows) });
  const result = compareRuns(dir);
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(comparison(dir), ["a.mp4", "b.mp4"]);
});

test("refuses to replace the last comparison with an empty one", () => {
  const dir = project({ ...recorded("before", []), ...recorded("after", []), ...OLD_COMPARISON });
  const result = compareRuns(dir);
  assert.equal(result.status, 1);
  assert.match(
    result.stderr,
    /no pages to compare\. Record before again, only from the code before the fixes\. Rerun after\./,
  );
  assert.deepEqual(comparison(dir), ["old-mobile.mp4"]);
});

test("names a lost video and how to replace it without re-recording the baseline on fixed code", () => {
  const dir = project({ ...recorded("before", [HOME]), ...recorded("after", [HOME]) });
  rmSync(join(dir, "out/layout-shift/before/home-mobile.webm"));
  const result = compareRuns(dir);
  assert.equal(result.status, 1);
  assert.match(
    result.stderr,
    /videos that aren't there: out\/layout-shift\/before\/home-mobile\.webm\. Record before again, only from the code before the fixes\./,
  );
});

test("asks for a page the baseline lacks to be recorded from the code before the fixes", () => {
  const flow = { kind: "flow", name: "checkout", width: "mobile", video: "checkout-mobile.webm" };
  const dir = project({ ...recorded("before", [HOME]), ...recorded("after", [HOME, flow]) });
  const result = compareRuns(dir);
  assert.equal(result.status, 1);
  assert.match(
    result.stderr,
    /Missing: flow checkout \(mobile\) in before\. Record before again, only from the code before the fixes\.$/m,
  );
});

test("keeps the last comparison when ffmpeg fails", () => {
  const dir = project({
    ...recorded("before", [HOME]),
    ...recorded("after", [HOME]),
    ...OLD_COMPARISON,
  });
  const result = compareRuns(dir, 1);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /ffmpeg failed on route \/ \(mobile\)/);
  assert.deepEqual(comparison(dir), ["old-mobile.mp4"]);
});

test("says how to get ffmpeg when it isn't on the PATH", () => {
  const dir = project({ ...recorded("before", [HOME]), ...recorded("after", [HOME]) });
  const result = cli(dir, ["compare", "before", "after"]);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /ffmpeg isn't on the PATH/);
});

test("refuses to compare against an after run whose last attempt failed, even on its config", () => {
  const dir = project({
    "shifts.config.cjs": config('routes: ["/"]'),
    "typo.config.cjs": 'throw new Error("typo in the config");',
  });
  for (const label of ["before", "after"])
    assert.equal(cli(dir, ["run", "shifts.config.cjs", label]).status, 0);
  assert.equal(cli(dir, ["run", "typo.config.cjs", "after"]).status, 1);
  const result = compareRuns(dir);
  assert.equal(result.status, 1);
  assert.match(
    result.stderr,
    /The last run of out\/layout-shift\/after didn't finish[^]*Rerun after\./,
  );
  assert.equal(existsSync(join(dir, "out/layout-shift/compare")), false);
});

test("prints a refusal as its message, not a stack trace", () => {
  const result = cli(project(), ["compare", "before", "after"]);
  assert.equal(result.status, 1);
  assert.equal(
    result.stderr,
    "No complete run at out/layout-shift/before. Record before again, only from the code before the fixes.\n",
  );
});

test("compares against the last complete baseline when a later attempt at it failed", () => {
  const dir = project({
    ...recorded("before", [HOME]),
    ...recorded("after", [HOME]),
    "out/layout-shift/before.incomplete/report.md": "a failed attempt",
  });
  const result = compareRuns(dir);
  assert.equal(result.status, 0, result.stderr);
});

test("asks for a missing after run to be rerun, keeping the baseline", () => {
  const result = cli(project(recorded("before", [HOME])), ["compare", "before", "after"]);
  assert.equal(result.status, 1);
  assert.equal(result.stderr, "No complete run at out/layout-shift/after. Rerun after.\n");
});

test("refuses to compare a run with itself", () => {
  const dir = project({ ...recorded("before", [HOME]) });
  const result = cli(dir, ["compare", "Before", "before"]);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Compare two different runs/);
});

test("publishes a complete run in place of the last one", () => {
  const dir = project({
    "shifts.config.cjs": config('routes: ["/"]'),
    ...LAST_RUN,
    "out/layout-shift/before.incomplete/stale-mobile.webm": "stale",
  });
  const result = cli(dir, ["run", "shifts.config.cjs", "before"]);
  assert.equal(result.status, 0, result.stderr);
  assert.match(report(dir), /\| \/ \| mobile \| 0 \| 0 \|/);
  assert.deepEqual(readdirSync(join(dir, "out/layout-shift/before")).sort(), [
    "home-mobile.webm",
    "report.json",
    "report.md",
  ]);
  assert.equal(readFileSync(join(dir, "out/layout-shift/before/home-mobile.webm"), "utf8"), "webm");
  assert.equal(existsSync(join(dir, "out/layout-shift/before.incomplete")), false);
});

test("keeps a flow's shifts from before and after it loads another page", () => {
  const dir = project({ "shifts.config.cjs": config(flowTo("/next")) });
  const spec = { pages: { "*": { shifts: [{ t: 100, value: 0.1 }] } } };
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], fake(spec));
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /× next mobile: 2 shifts, CLS 0\.1/);
  assert.match(
    report(dir),
    /- \*\*100ms\*\*, score 0\.1 \(load\)\n[^]*- \*\*100ms\*\*, score 0\.1 \(flow, page 2\)/,
  );
});

for (const status of [400, 422]) {
  test(`measures a form a flow submits that comes back with its validation errors (${status})`, () => {
    const dir = project({ "shifts.config.cjs": config(flowTo("/invite")) });
    const spec = { pages: { "/invite": { status, method: "POST" } } };
    const result = cli(dir, ["run", "shifts.config.cjs", "before"], fake(spec));
    assert.equal(result.status, 0, result.stdout);
  });
}

test("fails a flow whose form post lands on a server error", () => {
  const { result } = failedRun(flowTo("/invite"), {
    pages: { "/invite": { status: 500, method: "POST" } },
  });
  assert.match(result.stdout, /HTTP 500 from \/invite/);
});

test("refuses the label compare, where compare writes its videos", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]') });
  for (const args of [
    ["run", "shifts.config.cjs", "compare"],
    ["compare", "before", "Compare"],
    ["compare", "compare", "after"],
  ]) {
    const refused = cli(dir, args);
    assert.equal(refused.status, 1);
    assert.match(refused.stderr, /pick another label/);
  }
  assert.equal(existsSync(join(dir, "out")), false);
});

test("keeps the last complete run when the browser can't start", () => {
  const { result } = failedRun('routes: ["/"]', { chrome: false });
  assert.match(result.stderr, /Chrome unavailable/);
});

for (const [flow, fields] of [
  ["without steps", '{ route: "/cart", step: async () => {} }'],
  ["without a route", '{ path: "/cart", steps: async () => {} }'],
]) {
  test(`refuses a flow ${flow} before it measures anything`, () => {
    const { result } = failedRun(`flows: { checkout: ${fields} }`);
    assert.match(result.stderr, /The flow checkout needs a route and steps/);
  });
}

test("refuses a config with nothing to measure", () => {
  const { result } = failedRun("routes: []");
  assert.match(result.stderr, /no routes, flows, or widths/);
});

test("reports a page that answers 404 as failed", () => {
  const { dir, result } = failedRun('routes: ["/", "/404"]', {
    pages: { "/404": { status: 404 } },
  });
  assert.match(result.stdout, /! \/404 mobile: 0 shifts, CLS 0 \(HTTP 404 from \/404\)/);
  assert.match(result.stderr, /1 of 2 measurements failed/);
  assert.match(report(dir, "before.incomplete"), /\| \/404 \| mobile \| failed \|/);
});

test("keeps a failed page's reason when its recording has no frames", () => {
  const { result } = failedRun('routes: ["/404"]', {
    pages: { "/404": { status: 404, video: false } },
  });
  assert.match(result.stdout, /! \/404 mobile: 0 shifts, CLS 0 \(HTTP 404 from \/404\)/);
  assert.doesNotMatch(result.stdout, /video frames/);
});

test("fails a page whose recording can't be saved", () => {
  const { result } = failedRun('routes: ["/"]', {
    pages: { "/": { shifts: [{ t: 0, value: 0.1 }], video: false } },
  });
  assert.match(
    result.stdout,
    /! \/ mobile: 1 shifts, CLS 0\.1 \(Page did not produce any video frames\)/,
  );
});

test("fails a flow whose route answers 404 without driving the error page", () => {
  const steps = 'steps: async () => { throw new Error("drove the error page"); }';
  const { result } = failedRun(`flows: { next: { route: "/404", ${steps} } }`, {
    pages: { "/404": { status: 404 } },
  });
  assert.match(result.stdout, /! next mobile: 0 shifts, CLS 0 \(HTTP 404 from \/404\)/);
});

test("fails a flow that lands on an error page", () => {
  const { result } = failedRun(flowTo("/404"), { pages: { "/404": { status: 404 } } });
  assert.match(result.stdout, /HTTP 404 from \/404/);
});

for (const [browser, spec] of [
  ["whose layout-shift observer can't start", { pages: { "*": { observer: false } } }],
  ["in a browser without layout-shift entries", { supported: false }],
] as const) {
  test(`fails a page ${browser}`, () => {
    const { result } = failedRun('routes: ["/"]', spec);
    assert.match(result.stdout, /observer didn't start/);
  });
}

test("fails a flow that starts on a page the observer didn't start on", () => {
  const { result } = failedRun(flowTo("/next"), { pages: { "/": { observer: false } } });
  assert.match(result.stdout, /observer didn't start on the page the flow started on/);
});

test("fails a flow that ends on a page the observer didn't start on", () => {
  const { result } = failedRun(flowTo("/next"), { pages: { "/next": { observer: false } } });
  assert.match(result.stdout, /observer didn't start/);
});

for (const [thrown, shown] of [
  ["new Error()", "Error"],
  ["undefined", "Failed without a message"],
]) {
  test(`fails a flow that throws ${thrown}, which has no message`, () => {
    const { result } = failedRun(
      `flows: { next: { route: "/", steps: async () => { throw ${thrown}; } } }`,
    );
    assert.match(result.stdout, new RegExp(`! next mobile: 0 shifts, CLS 0 \\(${shown}\\)`));
  });
}

test("fails a page that lands somewhere else, such as a sign-in page, and leaves its query out", () => {
  const { result } = failedRun('routes: ["/projects"]', {
    pages: { "/projects": { landsOn: "/login?token=secret" } },
  });
  assert.match(
    result.stdout,
    /! \/projects mobile: .*\(Landed on \S+\/login instead of \S+\/projects;/,
  );
  assert.doesNotMatch(result.stdout, /secret/);
});

// The message tells the agent to list the address it names, so that address has
// to lead back to the page from any route.
for (const [route, landsOn, named] of [
  ["/", "https://id.example.com/", "https://id.example.com/"],
  ["https://app.example.com/", "/dashboard", "https://app.example.com/dashboard"],
  ["/", "/app/#!/projects/?tab=all#top", "http://localhost:3000/app/#!/projects/"],
]) {
  test(`fails ${route} when it lands on ${landsOn}, and names ${named}`, () => {
    const { result } = failedRun(`routes: ["${route}"]`, { pages: { "*": { landsOn } } });
    assert.ok(result.stdout.includes(`Landed on ${named} instead of `), result.stdout);
  });
}

for (const [route, login] of [
  ["/#/projects", "/#/login"],
  ["/", "/#/login"],
  ["/#!/projects", "/#!/login"],
  ["/", "/#!/login"],
]) {
  test(`fails ${route} when a hash router lands it on ${login}`, () => {
    const { result } = failedRun(`routes: ["${route}"]`, {
      pages: { "/": { landsOn: `${login}?token=secret` } },
    });
    const app = "http://localhost:3000";
    const message = `Landed on ${app}${login} instead of ${app}${route};`;
    assert.ok(result.stdout.includes(message), result.stdout);
    assert.doesNotMatch(result.stdout, /secret/);
  });
}

test("fails a flow whose route lands on the sign-in page without driving it", () => {
  const steps = 'steps: async () => { throw new Error("drove the sign-in page"); }';
  const { result } = failedRun(`flows: { invite: { route: "/projects", ${steps} } }`, {
    pages: { "/projects": { landsOn: "/login" } },
  });
  assert.match(result.stdout, /Landed on \S+\/login instead of \S+\/projects;/);
});

for (const [route, landsOn] of [
  ["/projects", "/projects/?tab=all#top"],
  ["/", "/#/?tab=all"],
  ["/", "/#/#top"],
  ["/", "/#!/"],
  ["/#/projects", "/#/projects/"],
  ["/#/projects", "/#/projects#top"],
  ["/#!/projects", "/#!/projects/?tab=all#top"],
]) {
  test(`measures ${route} when it lands on ${landsOn}, the same page`, () => {
    const dir = project({ "shifts.config.cjs": config(`routes: ["${route}"]`) });
    const pages = { "*": { landsOn } };
    const result = cli(dir, ["run", "shifts.config.cjs", "before"], fake({ pages }));
    assert.equal(result.status, 0, result.stdout + result.stderr);
  });
}

test("turns a failure outside the page into a failed row of the report", () => {
  const { dir } = failedRun('routes: ["/"]', { failAt: "newContext" });
  assert.match(report(dir, "before.incomplete"), /\*\*Error:\*\* newContext failed/);
});

test("closes the browser context of each measurement that failed to set up", () => {
  const { result } = failedRun('routes: ["/a", "/b"]', { failAt: "newPage" });
  assert.match(result.stderr, /2 of 2 measurements failed/);
  assert.match(result.stdout, /contexts open at close: 0/);
});

test("judges the page by its own shifts and load, not its iframes' or images'", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]') });
  const page = {
    shifts: [
      { t: 0, value: 0.1 },
      { t: 20, value: 0.1 },
    ],
    iframeShifts: [{ t: 10, value: 0.05 }],
    responses: [
      { path: "/ad", status: 404, frame: "iframe", navigation: true },
      { path: "/logo.png", status: 404, navigation: false },
    ],
  };
  const result = cli(dir, ["run", "shifts.config.cjs", "before"], fake({ pages: { "/": page } }));
  assert.equal(result.status, 0, result.stdout);
  assert.match(result.stdout, /× \/ mobile: 2 shifts, CLS 0\.2/);
  assert.doesNotMatch(report(dir), /page 2/);
});

test("a page script calling the recorder can't break the report", () => {
  const dir = project({ "shifts.config.cjs": config('routes: ["/"]') });
  const calls = [
    null,
    { doc: "$doc", t: "soon", value: 0.1, sources: [{ node: "x`\n## Injected", from: "nowhere" }] },
  ];
  const result = cli(
    dir,
    ["run", "shifts.config.cjs", "before"],
    fake({ pages: { "/": { calls } } }),
  );
  assert.equal(result.status, 0, result.stdout);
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

test("keeps the session beside the config, not in the project the script runs from", () => {
  const dir = project({
    "outside/shifts.config.cjs": config('storageState: "auth.json", routes: ["/"]'),
  });
  const file = join(dir, "outside/auth.json");
  const login = cli(dir, ["login", "outside/shifts.config.cjs"], {}, "\n");
  assert.equal(login.status, 0, login.stderr);
  assert.equal(existsSync(file), true);
  assert.equal(existsSync(join(dir, "auth.json")), false);
  const run = cli(dir, ["run", "outside/shifts.config.cjs", "before"]);
  assert.equal(run.status, 0, run.stderr);
  assert.ok(run.stdout.includes(`session loaded from ${file}`), run.stdout);
  assert.equal(existsSync(join(dir, "out/layout-shift/before/report.md")), true);
});

for (const [fields, saved] of [
  ['storageState: "auth.json"', false],
  ['storageState: "auth.json", indexedDB: true', true],
] as const) {
  test(`login ${saved ? "saves" : "leaves out"} IndexedDB with { ${fields} }`, () => {
    const dir = project({ "shifts.config.cjs": config(fields) });
    const result = cli(dir, ["login", "shifts.config.cjs"], {}, "\n");
    assert.equal(result.status, 0, result.stderr);
    assert.equal(JSON.parse(readFileSync(join(dir, "auth.json"), "utf8")).indexedDB, saved);
  });
}

test("login creates the folders its storageState path names", () => {
  const dir = project({
    "shifts.config.cjs": config('storageState: "playwright/.auth/user.json"'),
  });
  const result = cli(dir, ["login", "shifts.config.cjs"], {}, "\n");
  assert.equal(result.status, 0, result.stderr);
  assert.equal(statSync(join(dir, "playwright/.auth/user.json")).mode & 0o777, 0o600);
});
