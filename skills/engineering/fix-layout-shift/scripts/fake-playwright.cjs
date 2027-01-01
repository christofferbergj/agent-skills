// Stands in for playwright-core in shifts.test.ts. Every navigation runs the
// page's bindings and init scripts in a fake window, in the order they were
// added, as Playwright does, so shifts reach the script the way a browser
// sends them. The FAKE environment variable, as JSON, says what
// the browser and each page do:
//
//   chrome: false                     the browser can't start
//   failAt: "newContext" | "newPage"  that setup step throws
//   supported: false                  no layout-shift entries
//   pages: { "<path>" or "*": {
//     status, method                  the navigation's response (200, GET)
//     landsOn: "<path>"               the page a redirect, or the app's own router, ends on
//     video: false                    the recording has no frames to save
//     observer: false                 the page's observe() throws
//     shifts: [{ t, value }]          entries the page's observer reports
//     iframeShifts: [{ t, value }]    an iframe that runs the init script and shifts
//     responses: [{ path, status, frame: "main" | "iframe", navigation }]
//     calls: [message]                the page's own scripts call the recorder;
//                                     "$doc" stands for the page's document id
//   } }
const fs = require("fs");

const spec = JSON.parse(process.env.FAKE || "{}");
const frames = { main: {}, iframe: {} };
const contexts = [];

// Runs the page's bindings and init scripts in a new window for the frame, then
// reports the shifts through the observer they started.
function load(page, frame, { observer = true, shifts = [] }) {
  let callback;
  global.window = {};
  global.PerformanceObserver = class {
    static supportedEntryTypes = spec.supported === false ? [] : ["layout-shift"];
    constructor(fn) {
      callback = fn;
    }
    observe() {
      if (!observer) throw new Error("unsupported");
    }
  };
  for (const { name, binding, script } of page.inits) {
    if (binding) window[name] = (m) => binding({ frame, page }, m);
    else
      try {
        script(false);
      } catch {}
  }
  const entries = shifts.map((s) => ({ startTime: s.t, value: s.value, sources: [] }));
  if (callback && entries.length) callback({ getEntries: () => entries });
}

const newPage = () => {
  let onResponse;
  let frameless = false;
  let current = "about:blank";
  const respond = ({ url, status, frame, navigation, method = "GET" }) =>
    onResponse?.({
      status: () => status,
      url: () => url,
      frame: () => frame,
      request: () => ({ isNavigationRequest: () => navigation, method: () => method }),
    });
  const page = {
    inits: [],
    mainFrame: () => frames.main,
    url: () => current,
    on: (_event, fn) => {
      onResponse = fn;
    },
    exposeBinding: async (name, binding) => {
      page.inits.push({ name, binding });
    },
    addInitScript: async (script) => {
      page.inits.push({ script });
    },
    goto: async (url) => {
      const pages = spec.pages || {};
      const p = { ...pages["*"], ...pages[new URL(url).pathname] };
      frameless = p.video === false;
      current = new URL(p.landsOn || url, url).href;
      if (p.iframeShifts) load(page, frames.iframe, { shifts: p.iframeShifts });
      load(page, frames.main, p);
      for (const m of p.calls || [])
        window.__layoutShiftRecord(m?.doc === "$doc" ? { ...m, doc: window.__layoutShiftDoc } : m);
      for (const r of p.responses || [])
        respond({ ...r, url: new URL(r.path, url).href, frame: frames[r.frame || "main"] });
      respond({
        url,
        status: p.status || 200,
        method: p.method,
        frame: frames.main,
        navigation: true,
      });
    },
    evaluate: async (fn) => fn(),
    waitForLoadState: async () => {},
    waitForTimeout: async () => {},
    video: () => ({
      saveAs: async (file) => {
        if (frameless) throw new Error("Page did not produce any video frames");
        fs.writeFileSync(file, "webm");
      },
    }),
  };
  return page;
};

const fail = (step) => {
  if (spec.failAt === step) throw new Error(`${step} failed`);
};

module.exports = {
  chromium: {
    launch: async () => {
      if (spec.chrome === false) throw new Error("Chrome unavailable");
      return {
        newContext: async ({ storageState } = {}) => {
          fail("newContext");
          if (storageState) console.log("session loaded from", storageState);
          const ctx = {
            newPage: async () => (fail("newPage"), newPage()),
            newCDPSession: async () => ({ send: async () => {} }),
            close: async () => {
              if (contexts.includes(ctx)) contexts.splice(contexts.indexOf(ctx), 1);
            },
            storageState: async ({ indexedDB = false } = {}) => ({
              indexedDB,
              cookies: [{ name: "session", value: "signed-in" }],
              origins: [],
            }),
          };
          contexts.push(ctx);
          return ctx;
        },
        contexts: () => [...contexts],
        close: async () => console.log("contexts open at close:", contexts.length),
      };
    },
  },
};
