// Load every route on a slow connection with the cache disabled, at mobile and
// desktop widths, and record every layout shift: when it happened, how big it
// was, and which elements moved from where to where. Each page load is also
// recorded as a video with every moving element outlined in red.
//
//   node shifts.cjs run shifts.config.cjs before   -> out/layout-shift/before/
//   node shifts.cjs run shifts.config.cjs after    -> out/layout-shift/after/
//   node shifts.cjs compare before after           -> out/layout-shift/compare/*.mp4
//   node shifts.cjs login shifts.config.cjs        -> saves config.storageState
//
// Copy this file to a temporary directory outside the project, install
// playwright-core there, and run it from the project root, where out/ goes.
//
// `login` opens a browser at baseURL for the user to sign in themselves, then
// saves the session to the storageState file. The password stays in the
// browser and never passes through this script or the agent running it.
//
// Needs playwright-core, its ffmpeg (`playwright-core install ffmpeg`) for the
// videos, Google Chrome (CHROME_PATH= for another build), and a full ffmpeg on
// the PATH for `compare`: Homebrew's or apt's, since Playwright's own build
// can't encode H.264.
//
// Config (shifts.config.cjs):
//
//   module.exports = {
//     baseURL: "http://localhost:3000",
//     routes: ["/", "/pricing", "/projects"],
//     storageState: "auth.json",          // optional: a signed-in session, beside this config; login needs it
//     indexedDB: true,                    // optional: login saves IndexedDB too, for an app that keeps its login there
//     network: "slow4g",                  // "slow4g" | "3g" | false
//     settle: 3000,                       // ms to keep watching after the load settles
//     widths: { mobile: [390, 844], desktop: [1440, 900] },  // optional
//     flows: {                            // optional: shifts after interaction
//       "invite-member": {
//         route: "/settings/members",
//         steps: async (page) => {
//           await page.getByRole("button", { name: "Invite" }).click();
//           await page.getByLabel("Email").fill("not-an-email");
//           await page.getByRole("button", { name: "Send invite" }).click();
//         },
//       },
//     },
//   };
//
// Env: CHROME_PATH, HEADED=1, NO_OUTLINES=1
const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const ROOT = path.join(process.cwd(), "out", "layout-shift");

// DevTools' presets. Throughput is in bytes per second.
const NETWORK = {
  slow4g: {
    latency: 562.5,
    downloadThroughput: (1.6 * 1024 * 1024 * 0.9) / 8,
    uploadThroughput: (750 * 1024 * 0.9) / 8,
  },
  "3g": {
    latency: 2000,
    downloadThroughput: (500 * 1024 * 0.8) / 8,
    uploadThroughput: (500 * 1024 * 0.8) / 8,
  },
};

const DEFAULT_WIDTHS = { mobile: [390, 844], desktop: [1440, 900] };

const slug = (s) =>
  s
    .replace(/[^a-z0-9]+/gi, "-")
    .replace(/^-|-$/g, "")
    .toLowerCase() || "home";

// A run's folder. compare writes its videos to "compare", so no run can use it.
const runDir = (label) => {
  if (slug(label) === "compare")
    throw new Error("compare writes its videos there; pick another label");
  return path.join(ROOT, slug(label));
};

// What identifies a measurement, in a run's plan and in its report.
const measurementKey = (m) => JSON.stringify([m.kind, m.name, m.width]);

// One video name per target and width. "/" and "/home" both slug to "home",
// and a flow can share a route's name, so names that collide get a number after
// an underscore. slug() never writes one, so a numbered name can't match
// another target's. Names that don't collide stay as upstream names them.
function artifactNames(measurements) {
  const ids = measurements.map(measurementKey);
  const repeated = measurements.find((m, i) => ids.indexOf(ids[i]) !== i);
  if (repeated) throw new Error(`The ${repeated.kind} ${repeated.name} is listed twice`);
  const base = (m) => `${slug(m.name)}-${slug(m.width)}`;
  const count = new Map();
  for (const m of measurements) count.set(base(m), (count.get(base(m)) || 0) + 1);
  const numbered = new Map();
  return measurements.map((m) => {
    if (count.get(base(m)) === 1) return `${base(m)}.webm`;
    numbered.set(base(m), (numbered.get(base(m)) || 0) + 1);
    return `${slug(m.name)}_${numbered.get(base(m))}-${slug(m.width)}.webm`;
  });
}

// Runs in the page before any of its scripts. Each entry goes straight to the
// script through the exposed binding, so a navigation, which starts a new
// document and runs this again, can't lose the entries already recorded.
function observeShifts(outline) {
  // A browser without layout-shift entries accepts observe() and records nothing.
  if (!PerformanceObserver.supportedEntryTypes?.includes("layout-shift")) return;
  const doc = Math.random().toString(36).slice(2);
  const send = (message) => Promise.resolve(window.__layoutShiftRecord(message)).catch(() => {});
  const selector = (el) => {
    let s = el.tagName.toLowerCase();
    if (el.id) s += "#" + el.id;
    const cls =
      typeof el.className === "string"
        ? el.className.trim().split(/\s+/).filter(Boolean).slice(0, 3)
        : [];
    if (cls.length) s += "." + cls.join(".");
    const testId = el.getAttribute("data-testid");
    if (testId) s += `[data-testid=${JSON.stringify(testId)}]`;
    return s;
  };
  // Elements are named by selector only, never by their text: a page can render
  // anyone's content, and the report is read by an agent. The selector path is
  // enough to find the element in the code; the video shows what it says.
  const describe = (node) => {
    if (!node) return "(removed)";
    let el = node.nodeType === 1 ? node : node.parentElement;
    if (!el) return node.nodeName;
    const parts = [];
    for (let i = 0; el && i < 3; i++, el = el.parentElement) {
      parts.unshift(selector(el));
      if (el === document.body) break;
    }
    return parts.join(" > ");
  };
  const rect = (r) =>
    r && {
      x: Math.round(r.x),
      y: Math.round(r.y),
      w: Math.round(r.width),
      h: Math.round(r.height),
    };
  const flash = (r) => {
    if (!outline || !r || !document.documentElement) return;
    const box = document.createElement("div");
    box.style.cssText =
      `position:fixed;left:${r.x}px;top:${r.y}px;width:${r.width}px;height:${r.height}px;` +
      "outline:3px solid #ff2d2d;background:rgba(255,45,45,.15);pointer-events:none;z-index:2147483647;transition:opacity .4s .5s";
    document.documentElement.appendChild(box);
    requestAnimationFrame(() => requestAnimationFrame(() => (box.style.opacity = "0")));
    setTimeout(() => box.remove(), 1200);
  };
  new PerformanceObserver((list) => {
    for (const e of list.getEntries()) {
      send({
        doc,
        t: e.startTime,
        value: e.value,
        afterInput: e.hadRecentInput,
        sources: (e.sources || []).map((src) => {
          const el = src.node && (src.node.nodeType === 1 ? src.node : src.node.parentElement);
          flash(src.currentRect);
          return {
            node: describe(src.node),
            interactive: !!(
              el &&
              el.closest("a,button,input,select,textarea,[role=button],[role=tab],[role=link]")
            ),
            from: rect(src.previousRect),
            to: rect(src.currentRect),
          };
        }),
      });
    }
  }).observe({ type: "layout-shift", buffered: true });
  // Lets the script check that the page a measurement ends on was observed.
  window.__layoutShiftDoc = doc;
  send({ doc });
}

// The page's own scripts can call the binding too, so every field is coerced
// before it reaches the report, and element names lose the characters that
// could break out of their code span.
const finite = (v) => (Number.isFinite(v) ? v : 0);
const box = (r) =>
  r && typeof r === "object"
    ? { x: finite(r.x), y: finite(r.y), w: finite(r.w), h: finite(r.h) }
    : undefined;
const toShift = (m, phase, doc) => ({
  t: finite(m.t),
  doc,
  phase,
  value: finite(m.value),
  afterInput: m.afterInput === true,
  sources: (Array.isArray(m.sources) ? m.sources : []).map((x) => ({
    node: String(x && x.node)
      .replace(/[\u0000-\u001f\u007f`]/g, "")
      .slice(0, 200),
    interactive: !!(x && x.interactive === true),
    from: box(x && x.from),
    to: box(x && x.to),
  })),
});

// CLS as Chrome scores it: the largest session window of shifts without recent
// input, where shifts are under 1s apart and the window is under 5s long. A
// window never spans two documents, whose times start from different origins.
function cls(shifts) {
  let best = 0,
    sum = 0,
    start = -Infinity,
    last = -Infinity,
    doc;
  for (const s of shifts.filter((s) => !s.afterInput)) {
    if (s.doc !== doc || s.t - last >= 1000 || s.t - start >= 5000) {
      sum = 0;
      start = s.t;
      doc = s.doc;
    }
    sum += s.value;
    last = s.t;
    best = Math.max(best, sum);
  }
  return Number(best.toFixed(4));
}

// Collects the page's shifts in this script rather than in the page, so a flow
// step that loads a new document can't lose the ones already recorded. Each
// document gets a number, and each shift the phase it happened in.
async function recordShifts(page) {
  const shifts = [];
  const docs = new Map();
  let phase = "load";
  // The init script also runs in every iframe, whose shifts aren't the page's.
  await page.exposeBinding("__layoutShiftRecord", (source, m) => {
    if (source.frame !== page.mainFrame() || !m || typeof m !== "object") return;
    const doc = String(m.doc);
    if (!docs.has(doc)) docs.set(doc, docs.size + 1);
    if (m.t !== undefined) shifts.push(toShift(m, phase, docs.get(doc)));
  });
  // A browser without layout-shift entries, or a page whose observer didn't
  // start, records nothing and would pass as a page without shifts.
  const assertObserved = async (where) => {
    const doc = await page.evaluate(() => window.__layoutShiftDoc);
    if (typeof doc !== "string" || !docs.has(doc))
      throw new Error(`The layout-shift observer didn't start on ${where}`);
  };
  return {
    shifts,
    async startFlow() {
      // Let the load's last entries arrive before the flow's begin.
      await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 0)));
      await assertObserved("the page the flow started on");
      phase = "flow";
    },
    assertObserved: () => assertObserved("the page this measurement ended on"),
  };
}

// Any page the measurement lands on, at load or later in a flow, must load
// without an HTTP error, or its shifts belong to an error page. The exception is
// a form a flow submits that comes back with its validation errors.
function watchLoads(page) {
  let failed = null;
  page.on("response", (response) => {
    const request = response.request();
    const rejectedForm = request.method() !== "GET" && [400, 422].includes(response.status());
    if (
      response.status() >= 400 &&
      !rejectedForm &&
      request.isNavigationRequest() &&
      response.frame() === page.mainFrame()
    )
      failed ??= `HTTP ${response.status()} from ${new URL(response.url()).pathname}`;
  });
  return () => {
    if (failed) throw new Error(failed);
  };
}

// A sign-in redirect answers 200, so a page that lands anywhere but its own
// route would pass as that route. Queries, anchors, and trailing slashes may
// differ; a hash router's path may not. The message leaves out the query, which
// can hold a token.
function checkLanding(landed, asked) {
  // A hash route is "#/projects" or "#!/projects"; "#/" alone is the router's root.
  const parts = (url) => [
    url.origin === asked.origin ? "" : url.origin,
    url.pathname,
    url.hash.match(/^#!?\/[^?#]+/)?.[0] ?? "",
  ];
  const address = (url) => parts(url).join("");
  const page = (url) =>
    parts(url)
      .map((part) => part.replace(/\/+$/, ""))
      .join("");
  if (page(landed) !== page(asked))
    throw new Error(
      `Landed on ${address(landed)} instead of ${address(asked)}; if that's the page to measure, list it as the route`,
    );
}

// A config names its session file relative to its own folder, so the session
// stays out of the project when the config does.
function loadConfig(configPath) {
  const config = require(path.resolve(configPath));
  if (!config.baseURL) throw new Error("config.baseURL is required");
  const { storageState } = config;
  return {
    ...config,
    storageState: storageState && path.resolve(path.dirname(configPath), storageState),
  };
}

// A failed row's one-line reason. It's never empty, because an empty reason
// would pass the row, and the run, as clean.
const reason = (e) =>
  String((e && e.message) || e || "")
    .trim()
    .split("\n")[0] || "Failed without a message";

// One row of the report, for a measurement that finished or one that failed.
const row = ({ kind, name, route, file }, widthName, error, shifts) => ({
  kind,
  name,
  route,
  width: widthName,
  video: file,
  error,
  cls: cls(shifts.filter((s) => s.phase === "load")),
  shifts,
});

async function measure(browser, config, target, [widthName, [width, height]], dir) {
  const { route, steps, file } = target;
  const mobile = widthName === "mobile";
  const ctx = await browser.newContext({
    viewport: { width, height },
    isMobile: mobile,
    hasTouch: mobile,
    storageState: config.storageState,
    recordVideo: { dir: path.join(dir, ".tmp"), size: { width, height } },
  });
  const page = await ctx.newPage();
  // Init scripts run in the order they're added, so the binding comes first.
  const recorder = await recordShifts(page);
  await page.addInitScript(observeShifts, process.env.NO_OUTLINES !== "1");
  const checkLoads = watchLoads(page);

  const cdp = await ctx.newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
  const network = config.network === undefined ? "slow4g" : config.network;
  if (network)
    await cdp.send("Network.emulateNetworkConditions", { offline: false, ...NETWORK[network] });
  if (mobile) await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });

  const settle = config.settle ?? 3000;
  let error = null;
  try {
    const asked = new URL(route, config.baseURL);
    await page.goto(asked.href, { waitUntil: "load", timeout: 120000 });
    checkLoads();
    await page.waitForLoadState("networkidle", { timeout: 30000 }).catch(() => {});
    await page.waitForTimeout(settle);
    checkLanding(new URL(page.url()), asked);
    if (steps) {
      await recorder.startFlow();
      await steps(page);
      await page.waitForLoadState("networkidle", { timeout: 30000 }).catch(() => {});
      await page.waitForTimeout(settle);
    }
    checkLoads();
    await recorder.assertObserved();
  } catch (e) {
    error = reason(e);
  }
  const shifts = recorder.shifts;
  const video = page.video();
  await ctx.close();
  // A page that failed early may have recorded no frames, so saving fails
  // too; the row keeps the first failure, which says what to fix.
  if (video)
    await video.saveAs(path.join(dir, file)).catch((e) => {
      error ??= reason(e);
    });
  return row(target, widthName, error, shifts);
}

function writeReport(dir, label, results) {
  fs.writeFileSync(path.join(dir, "report.json"), JSON.stringify(results, null, 2));
  const lines = [`# Layout shifts: ${label}`, ""];
  lines.push(
    "| Page | Width | CLS on load | Shifts | Moved an interactive element | After input |",
    "| --- | --- | --- | --- | --- | --- |",
  );
  for (const r of results) {
    const interactive = r.shifts.filter((s) => s.sources.some((x) => x.interactive)).length;
    const afterInput = r.shifts.filter((s) => s.afterInput).length;
    lines.push(
      `| ${r.name} | ${r.width} | ${r.error ? "failed" : r.cls} | ${r.shifts.length} | ${interactive} | ${afterInput} |`,
    );
  }
  for (const r of results) {
    lines.push("", `## ${r.name} (${r.width})`, "", `Route \`${r.route}\` · video \`${r.video}\``);
    if (r.error) lines.push("", `**Error:** ${r.error}`);
    if (!r.shifts.length) {
      lines.push("", "No shifts recorded.");
      continue;
    }
    for (const s of r.shifts) {
      const tags = [
        s.phase,
        s.doc > 1 && `page ${s.doc}`,
        s.afterInput && "after input",
        s.sources.some((x) => x.interactive) && "moved an interactive element",
      ]
        .filter(Boolean)
        .join(", ");
      lines.push("", `- **${Math.round(s.t)}ms**, score ${Number(s.value.toFixed(4))} (${tags})`);
      for (const x of s.sources) {
        const move =
          x.from && x.to
            ? `(${x.from.x},${x.from.y} ${x.from.w}×${x.from.h}) → (${x.to.x},${x.to.y} ${x.to.w}×${x.to.h})`
            : "";
        lines.push(`  - \`${x.node}\` ${move}`);
      }
    }
  }
  fs.writeFileSync(path.join(dir, "report.md"), lines.join("\n") + "\n");
}

async function run(configPath, label) {
  if (!configPath || !label) throw new Error("usage: node shifts.cjs run <config> <label>");
  const dir = runDir(label);
  const staging = path.join(ROOT, `${slug(label)}.incomplete`);
  // The new run is built beside the last complete one and replaces it only
  // once every page was measured, so a failed retry never loses the baseline.
  // Until then the staging folder marks the label's last attempt as failed,
  // which stops compare from using an after run's older videos.
  fs.rmSync(staging, { recursive: true, force: true });
  fs.mkdirSync(staging, { recursive: true });
  const config = loadConfig(configPath);
  const { chromium } = require("playwright-core");

  const targets = [
    ...(config.routes || []).map((route) => ({ kind: "route", name: route, route })),
    ...Object.entries(config.flows || {}).map(([name, f]) => {
      // A flow missing either would measure the wrong page and pass as the flow.
      if (typeof f?.route !== "string" || typeof f.steps !== "function")
        throw new Error(
          `The flow ${name} needs a route and steps: a function that drives the page`,
        );
      return {
        kind: "flow",
        name,
        route: f.route,
        steps: f.steps,
      };
    }),
  ];
  const widths = Object.entries(config.widths || DEFAULT_WIDTHS);
  const plan = targets.flatMap((target) => widths.map((w) => [target, w]));
  const files = artifactNames(plan.map(([target, [width]]) => ({ ...target, width })));
  if (!files.length) throw new Error("The config lists no routes, flows, or widths to measure");
  const browser = await chromium.launch({
    channel: process.env.CHROME_PATH ? undefined : "chrome",
    executablePath: process.env.CHROME_PATH || undefined,
    headless: process.env.HEADED !== "1",
  });

  const results = [];
  for (const [i, [target, w]] of plan.entries()) {
    const measurement = { ...target, file: files[i] };
    // A failure outside the page, such as an unreadable storageState or a video
    // that won't save, still becomes a failed row in the report. Measurements
    // run one at a time, so every context still open is the failed one's.
    const r = await measure(browser, config, measurement, w, staging).catch(async (e) => {
      await Promise.all(browser.contexts().map((c) => c.close().catch(() => {})));
      return row(measurement, w[0], reason(e), []);
    });
    results.push(r);
    console.log(
      `${r.error ? "!" : r.shifts.length ? "×" : "✓"} ${r.name} ${r.width}: ${r.shifts.length} shifts, CLS ${r.cls}${r.error ? ` (${r.error})` : ""}`,
    );
  }
  await browser.close();
  fs.rmSync(path.join(staging, ".tmp"), { recursive: true, force: true });
  writeReport(staging, label, results);
  const failed = results.filter((r) => r.error).length;
  if (failed)
    throw new Error(
      `\n${failed} of ${results.length} measurements failed, so the last complete run stays in place. This run's report: ${path.relative(process.cwd(), path.join(staging, "report.md"))}`,
    );
  fs.rmSync(dir, { recursive: true, force: true });
  fs.renameSync(staging, dir);
  console.log(`\n${path.relative(process.cwd(), path.join(dir, "report.md"))}`);
}

async function login(configPath) {
  if (!configPath) throw new Error("usage: node shifts.cjs login <config>");
  const config = loadConfig(configPath);
  if (!config.storageState)
    throw new Error(
      'Set storageState in the config, such as "auth.json", so run loads the session login saves',
    );
  const file = config.storageState;
  const { chromium } = require("playwright-core");
  const browser = await chromium.launch({
    channel: process.env.CHROME_PATH ? undefined : "chrome",
    executablePath: process.env.CHROME_PATH || undefined,
    headless: false,
  });
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await page.goto(config.baseURL);
  console.log("Sign in in the browser window, then press Enter here.");
  await new Promise((resolve) => process.stdin.once("data", resolve));
  // The session is a credential, so it's written to a new owner-only file in a
  // fresh folder, then moved over any older file, whose permissions may be wider.
  // Playwright throws on a database it can't serialize, so only on request.
  const saved = await ctx.storageState({ indexedDB: config.indexedDB });
  const state = JSON.stringify(saved, null, 2);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const temp = fs.mkdtempSync(path.join(path.dirname(file), ".session-"));
  try {
    fs.writeFileSync(path.join(temp, "state.json"), state, { mode: 0o600 });
    fs.renameSync(path.join(temp, "state.json"), file);
  } finally {
    fs.rmSync(temp, { recursive: true, force: true });
  }
  await browser.close();
  console.log(
    `Saved the session to ${path.relative(process.cwd(), file)}. Keep it out of git, and delete it after the last run.`,
  );
  process.exit(0);
}

function compare(beforeLabel, afterLabel) {
  if (!beforeLabel || !afterLabel)
    throw new Error("usage: node shifts.cjs compare <before> <after>");
  const before = runDir(beforeLabel);
  const after = runDir(afterLabel);
  // One folder for both would compare a recording with itself.
  if (before === after) throw new Error("Compare two different runs, such as before and after");
  const out = path.join(ROOT, "compare");
  // Videos pair by the target and width each run's report recorded them for,
  // not by file name, so a changed config can't pass one page off as another.
  const rel = (file) => path.relative(process.cwd(), file);
  // How to repair each run. The before run is the baseline, so it's only ever
  // recorded again from the code before the fixes.
  const redo = new Map([
    [before, `Record ${slug(beforeLabel)} again, only from the code before the fixes.`],
    [after, `Rerun ${slug(afterLabel)}.`],
  ]);
  const repair = (dirs) => [...new Set(dirs)].map((dir) => redo.get(dir)).join(" ");
  // A failed rerun of the after run leaves the older one in place, filmed
  // before the latest fixes.
  if (fs.existsSync(`${after}.incomplete`))
    throw new Error(
      `The last run of ${rel(after)} didn't finish, so its videos may predate the latest fixes. ${repair([after])}`,
    );
  const videos = (dir) => {
    const report = path.join(dir, "report.json");
    if (!fs.existsSync(report)) throw new Error(`No complete run at ${rel(dir)}. ${repair([dir])}`);
    const rows = JSON.parse(fs.readFileSync(report, "utf8"));
    return new Map(
      rows.map((r) => [
        measurementKey(r),
        { page: `${r.kind} ${r.name} (${r.width})`, dir, video: path.join(dir, r.video) },
      ]),
    );
  };
  const [left, right] = [videos(before), videos(after)];
  // Each page one run has and the other lacks, with the run that lacks it.
  const unmatched = (from, to, dir) =>
    [...from]
      .filter(([key]) => !to.has(key))
      .map(([, v]) => ({ page: `${v.page} in ${path.basename(dir)}`, dir }));
  const missing = [...unmatched(left, right, after), ...unmatched(right, left, before)];
  if (missing.length)
    throw new Error(
      `The two runs don't cover the same pages, and both need one config that lists every page. Missing: ${missing.map((m) => m.page).join(", ")}. ${repair(missing.map((m) => m.dir))}`,
    );
  if (!left.size)
    throw new Error(`The runs recorded no pages to compare. ${repair([before, after])}`);
  const lost = [...left.values(), ...right.values()].filter((v) => !fs.existsSync(v.video));
  if (lost.length)
    throw new Error(
      `A run's report lists videos that aren't there: ${lost.map((v) => rel(v.video)).join(", ")}. ${repair(lost.map((v) => v.dir))}`,
    );
  // The videos are built beside the last comparison and replace it only when
  // every pair encoded, so no stale video is left among the new ones.
  const staging = path.join(ROOT, "compare.incomplete");
  fs.rmSync(staging, { recursive: true, force: true });
  fs.mkdirSync(staging, { recursive: true });
  for (const [key, { page, video }] of left) {
    const dest = path.join(staging, path.basename(video).replace(/\.webm$/, ".mp4"));
    // Before on the left, after on the right, a white gap between. The shorter
    // clip holds its last frame until the longer one ends.
    const r = spawnSync(
      "ffmpeg",
      [
        "-y",
        "-loglevel",
        "error",
        "-i",
        video,
        "-i",
        right.get(key).video,
        "-filter_complex",
        "[0:v]pad=iw+24:ih:0:0:white[l];[l][1:v]hstack=inputs=2,pad=ceil(iw/2)*2:ceil(ih/2)*2",
        "-c:v",
        "libx264",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        dest,
      ],
      { stdio: "inherit" },
    );
    if (r.error && r.error.code === "ENOENT")
      throw new Error(
        "ffmpeg isn't on the PATH. Install a full build from Homebrew or apt; Playwright's own can't encode H.264.",
      );
    if (r.status !== 0) throw new Error(`ffmpeg failed on ${page}`);
  }
  fs.rmSync(out, { recursive: true, force: true });
  fs.renameSync(staging, out);
  for (const file of fs.readdirSync(out)) console.log(rel(path.join(out, file)));
}

module.exports = { artifactNames, cls };

if (require.main === module) {
  const [cmd, a, b] = process.argv.slice(2);
  const usage =
    "usage: node shifts.cjs run <config> <label> | compare <before> <after> | login <config>";
  (cmd === "run"
    ? run(a, b)
    : cmd === "compare"
      ? Promise.resolve().then(() => compare(a, b))
      : cmd === "login"
        ? login(a)
        : Promise.reject(new Error(usage))
  ).catch((e) => {
    console.error(e.message);
    process.exit(1);
  });
}
