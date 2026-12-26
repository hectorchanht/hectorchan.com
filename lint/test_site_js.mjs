// Behaviour of sw.js, blog/lang.js and app.js, run unmodified against small fakes (no dependencies).
// Run: node --test lint/test_site_js.mjs
import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";

const src = (p) => readFileSync(new URL("../" + p, import.meta.url), "utf8");
const tick = () => new Promise((r) => setImmediate(r));

/* ---------- sw.js ---------- */
const ORIGIN = "https://hectorchan.com";
function worker({ cached = {}, keys = ["hectorchan-v1"], fetch }) {
  const on = {}, puts = [], deleted = [];
  const abs = (k) => new URL(typeof k === "string" ? k : k.url, ORIGIN).href;
  const store = new Map(Object.entries(cached).map(([k, v]) => [abs(k), v]));
  const self = { addEventListener: (t, f) => (on[t] = f), skipWaiting() {}, location: { origin: ORIGIN },
    clients: { claim: () => (self.claimed = true) } };
  const caches = {
    keys: async () => keys, delete: async (k) => deleted.push(k), match: async (k) => store.get(abs(k)),
    open: async (name) => ({ put: async (k, v) => { puts.push([name, abs(k), v]); } }),
  };
  vm.runInNewContext(src("sw.js"), { self, caches, fetch, URL, Promise });
  const request = async (path, over = {}) => {
    let answer;
    on.fetch({ request: { url: new URL(path, ORIGIN).href, method: "GET", mode: "no-cors", ...over }, respondWith: (p) => (answer = p) });
    const res = await answer;
    await tick();
    return { handled: answer !== undefined, res };
  };
  return { on, puts, deleted, self, request };
}
const ok = (body) => ({ ok: true, body, clone: () => body + ":clone" });
const offline = async () => { throw new TypeError("offline"); };
const nav = { mode: "navigate" };

test("sw: activate drops only old caches, then claims clients", async () => {
  const w = worker({ keys: ["hectorchan-v0", "hectorchan-v1"], fetch: offline });
  let done;
  w.on.activate({ waitUntil: (p) => (done = p) });
  await done;
  assert.deepEqual(w.deleted, ["hectorchan-v0"]);
  assert.equal(w.self.claimed, true);
});

test("sw: leaves non-GET and cross-origin requests alone", async () => {
  const w = worker({ fetch: offline });
  assert.equal((await w.request("/x", { method: "POST" })).handled, false);
  assert.equal((await w.request("https://example.com/a.js")).handled, false);
});

test("sw: navigation is network-first and refreshes the cache", async () => {
  const w = worker({ cached: { "/blog/": "old" }, fetch: async () => ok("new") });
  assert.equal((await w.request("/blog/", nav)).res.body, "new");
  assert.deepEqual(w.puts, [["hectorchan-v1", ORIGIN + "/blog/", "new:clone"]]);
});

test("sw: offline navigation uses the cached page, else the home page", async () => {
  const w = worker({ cached: { "/": "home", "/blog/": "blog" }, fetch: offline });
  assert.equal((await w.request("/blog/", nav)).res, "blog");
  assert.equal((await w.request("/never-seen", nav)).res, "home");
});

test("sw: asset is served from cache while the cache is refreshed", async () => {
  const w = worker({ cached: { "/styles.css": "old" }, fetch: async () => ok("new") });
  assert.equal((await w.request("/styles.css")).res, "old");
  assert.equal(w.puts.length, 1);
});

test("sw: uncached asset comes from the network; error responses are never cached", async () => {
  const w = worker({ fetch: async () => ({ ok: false, status: 500 }) });
  assert.equal((await w.request("/app.js")).res.status, 500);
  assert.equal((await w.request("/", nav)).res.status, 500);
  assert.deepEqual(w.puts, []);
});

/* ---------- fakes for page scripts ---------- */
function el(attrs = {}) {
  const on = {}, cls = new Set();
  return {
    on, hidden: false, style: {}, textContent: "", tagName: "DIV",
    getAttribute: (k) => attrs[k] ?? null, setAttribute: (k, v) => (attrs[k] = v),
    addEventListener: (t, f) => (on[t] = f), focus() { this.focused = true; },
    classList: { add: (c) => cls.add(c), remove: (c) => cls.delete(c), contains: (c) => cls.has(c),
      toggle: (c, force = !cls.has(c)) => (force ? cls.add(c) : cls.delete(c), force) },
  };
}

/* ---------- blog/lang.js ---------- */
const LANGS = ["en", "yue", "cmn", "cmns"];
function blog(saved, { storage = true } = {}) {
  const blocks = Object.fromEntries(LANGS.map((l) => [l, el()]));
  const buttons = Object.fromEntries(LANGS.map((l) => [l, el({ "data-lang": l })]));
  const store = { "hector-lang": saved };
  const document = {
    title: "original", documentElement: el({ "data-title-en": "EN title", "data-title-yue": "YUE title" }),
    querySelectorAll: (s) => (s === "[data-lang]" ? Object.values(buttons) : [blocks[s.replace(".i18n-", "")]]),
  };
  const denied = () => { throw new Error("denied"); };
  const localStorage = storage ? { getItem: (k) => store[k] ?? null, setItem: (k, v) => (store[k] = v) } : { getItem: denied, setItem: denied };
  vm.runInNewContext(src("blog/lang.js"), { document, localStorage });
  return { document, buttons, store,
    shown: () => LANGS.filter((l) => !blocks[l].hidden),
    pressed: () => LANGS.filter((l) => buttons[l].getAttribute("aria-pressed") === "true") };
}

test("lang: first visit, unknown value and blocked storage all show English", () => {
  for (const b of [blog(undefined), blog("fr"), blog("en", { storage: false })]) {
    assert.deepEqual(b.shown(), ["en"]);
    assert.equal(b.document.documentElement.lang, "en");
    assert.equal(b.document.title, "EN title");
  }
});

test("lang: legacy 'zh' maps to yue and is saved back", () => {
  const b = blog("zh");
  assert.deepEqual(b.shown(), ["yue"]);
  assert.equal(b.store["hector-lang"], "yue");
});

test("lang: each button shows one language, marks itself pressed, sets <html lang> and saves", () => {
  const b = blog("en");
  const html = { en: "en", yue: "zh-Hant", cmn: "zh-Hant", cmns: "zh-Hans" };
  for (const l of [...LANGS].reverse()) {
    b.buttons[l].on.click();
    assert.deepEqual(b.shown(), [l]);
    assert.deepEqual(b.pressed(), [l]);
    assert.equal(b.document.documentElement.lang, html[l]);
    assert.equal(b.store["hector-lang"], l);
  }
});

/* ---------- app.js ---------- */
function page({ io = true, calm = false, menu = false } = {}) {
  const nodes = { nav: el(), ...(menu && { menuBtn: el(), navLinks: el() }) };
  const reveal = el(), num = el({ "data-count": "1234" }), tag = el(), docOn = {}, observers = [];
  num.textContent = "1234";
  const document = {
    getElementById: (id) => nodes[id] ?? null, createElement: () => el(), body: { prepend() {} },
    addEventListener: (t, f) => (docOn[t] = f), querySelector: () => tag,
    querySelectorAll: (s) => (s === ".reveal" ? [reveal] : s === ".num[data-count]" ? [num] : []),
  };
  class IntersectionObserver {
    constructor(cb) { this.cb = cb; this.seen = new Set(); observers.push(this); }
    observe(e) { this.seen.add(e); }
    unobserve(e) { this.seen.delete(e); }
  }
  let now = 1;
  const window = { matchMedia: () => ({ matches: calm }), location: { href: "/" }, ...(io && { IntersectionObserver }) };
  const registered = [];
  vm.runInNewContext(src("app.js"), { window, document, IntersectionObserver,
    navigator: { serviceWorker: { register: (u) => registered.push(u) } },
    requestAnimationFrame: (f) => f((now += 700)) });
  const enter = (e) => observers.filter((o) => o.seen.has(e)).forEach((o) => o.cb([{ isIntersecting: true, target: e }]));
  return { ...nodes, reveal, num, tag, window, registered, enter, docOn };
}

test("app: without IntersectionObserver content is visible and numbers stay real", () => {
  const p = page({ io: false });
  assert.equal(p.reveal.classList.contains("visible"), true);
  assert.equal(p.num.textContent, "1234");
});

test("app: reveal and counter run on scroll; counter ends on the exact number", () => {
  const p = page();
  assert.equal(p.reveal.classList.contains("visible"), false);
  assert.equal(p.num.textContent, "0");
  p.enter(p.reveal);
  p.enter(p.num);
  assert.equal(p.reveal.classList.contains("visible"), true);
  assert.equal(p.num.textContent, "1,234");
});

test("app: reduced motion never zeroes the numbers", () => {
  assert.equal(page({ calm: true }).num.textContent, "1234");
});

test("app: works without a menu button; registers the service worker; footer shortcut opens /admin/", () => {
  const p = page();
  assert.deepEqual(p.registered, ["/sw.js"]);
  p.tag.on.dblclick();
  assert.equal(p.window.location.href, "/admin/");
  assert.equal(p.tag.getAttribute("data-visible-twin"), 'footer a[href="/admin/"]');
});

test("app: menu toggles, and Escape closes it and returns focus", () => {
  const p = page({ menu: true });
  p.menuBtn.on.click();
  assert.equal(p.menuBtn.getAttribute("aria-expanded"), "true");
  p.docOn.keydown({ key: "Escape" });
  assert.equal(p.navLinks.classList.contains("open"), false);
  assert.equal(p.menuBtn.getAttribute("aria-expanded"), "false");
  assert.equal(p.menuBtn.focused, true);
});
