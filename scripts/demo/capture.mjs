// Demo capture: drives headless Chrome over the DevTools protocol (Node 22 built-in fetch + WebSocket, no npm
// installs) and writes numbered PNG frames + named screenshots. Run by scripts/demo/make_demo.sh; reads only the
// RoboForge web UI. Env: BASE (web URL), OUT (frame dir), ASK=1 to include the Ask RoboForge scene.
import { mkdirSync, writeFileSync } from "node:fs";

const BASE = process.env.BASE ?? "http://web:3000";
const OUT = process.env.OUT ?? "/out";
const ASK = process.env.ASK === "1";
const W = 1280, H = 800;
mkdirSync(`${OUT}/frames`, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const targets = await (await fetch("http://127.0.0.1:9222/json/list")).json();
const page = targets.find((t) => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
let nextId = 1;
const pending = new Map();
ws.addEventListener("message", (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) {
    const { res, rej } = pending.get(m.id);
    pending.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  }
});
const cdp = (method, params = {}) =>
  new Promise((res, rej) => {
    const id = nextId++;
    pending.set(id, { res, rej });
    ws.send(JSON.stringify({ id, method, params }));
  });
const js = async (expr) => (await cdp("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result.value;

await cdp("Page.enable");
await cdp("Runtime.enable");
await cdp("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 1, mobile: false });
await cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: "light" }] });

let frame = 0;
const log = [];
async function shot(hold = 1, name = null) {
  const { data } = await cdp("Page.captureScreenshot", { format: "png" });
  const buf = Buffer.from(data, "base64");
  for (let i = 0; i < hold; i++) writeFileSync(`${OUT}/frames/${String(frame++).padStart(4, "0")}.png`, buf);
  if (name) writeFileSync(`${OUT}/${name}.png`, buf);
}
async function waitFor(expr, ms = 20000) {
  const t0 = Date.now();
  while (Date.now() - t0 < ms) {
    if (await js(`!!(${expr})`)) return true;
    await sleep(250);
  }
  return false;
}
async function go(path, ready = "document.readyState === 'complete'") {
  await cdp("Page.navigate", { url: BASE + path });
  await sleep(500);
  const ok = await waitFor(ready);
  await sleep(1200); // charts / client components settle
  log.push(`${path}: ${ok ? "ok" : "TIMEOUT"}`);
  return ok;
}
async function scrollTo(y) {
  await js(`window.scrollTo({top: ${y}, behavior: "instant"})`);
  await sleep(300);
}
async function type(selector, text, everyN = 4) {
  await js(`(() => { const e = document.querySelector(${JSON.stringify(selector)}); e.focus(); e.select && e.select(); })()`);
  for (let i = 0; i < text.length; i += everyN) {
    await cdp("Input.insertText", { text: text.slice(i, i + everyN) });
    await shot(1);
  }
}

// 1. dashboard with charts
await go("/");
await shot(10, "01_dashboard");
await scrollTo(650);
await shot(8, "01b_dashboard_charts");

// 2. a project page
await go("/projects/gurdy4");
await shot(10, "02_project_gurdy4");

// 3. incident search + similar incidents
await go("/incidents");
await scrollTo(0);
await type('input[name="q"]', "box slipped from the claw");
await js(`document.querySelector('form.searchbar').submit()`);
await sleep(800);
await waitFor("document.readyState === 'complete' && location.search.includes('q=')");
await sleep(1500);
await js(`(() => { const f = document.querySelector('form.searchbar'); f && f.scrollIntoView(); })()`);
await shot(10, "03_incident_search");
const inc = await js(`(() => { const a = [...document.querySelectorAll('a[href^="/incidents/"]')]
  .find(a => /^\\/incidents\\/[^/?#]+$/.test(a.getAttribute('href')) && !a.getAttribute('href').endsWith('/groups'));
  return a ? a.getAttribute('href') : null; })()`);
log.push(`first incident: ${inc}`);
if (inc) {
  await go(inc);
  await shot(6, "04_incident_detail");
  const y = await js(`(() => { const h = [...document.querySelectorAll('h2,h3')].find(h => /similar/i.test(h.textContent));
    return h ? h.getBoundingClientRect().top + window.scrollY - 20 : null; })()`);
  log.push(`similar heading at: ${y}`);
  if (y !== null) {
    await scrollTo(y);
    await shot(10, "04b_similar_incidents");
  }
}

// 4. What-if: first run link on the What-if page, change the first editable threshold, re-score
await go("/whatif");
// WHATIF_RUN (e.g. /whatif/A3/857) + WHATIF_FROM / WHATIF_TO pick the run and the threshold to change; default: the
// first run link and the first editable threshold scaled by 1.5
const wf = process.env.WHATIF_RUN || await js(`(() => { const a = [...document.querySelectorAll('a[href^="/whatif/"]')][0]; return a ? a.getAttribute('href') : null; })()`);
const FROM = process.env.WHATIF_FROM, TO = process.env.WHATIF_TO;
const pick = FROM ? `[...document.querySelectorAll('.threshold-grid input:not([disabled])')].find(e => e.value.replace(/\\s/g, '') === ${JSON.stringify(FROM)})`
  : `document.querySelector('.threshold-grid input:not([disabled])')`;
log.push(`what-if run: ${wf}`);
if (wf) {
  await go(wf, "document.querySelector('.threshold-grid input:not([disabled])')");
  await shot(6, "05_whatif_baseline");
  const info = await js(`(() => { const e = ${pick}; e.id = 'demo-threshold';
    e.scrollIntoView({block: 'center'}); return [e.getAttribute('aria-label'), e.value]; })()`);
  log.push(`threshold ${info[0]} original ${info[1]}`);
  const orig = JSON.parse(info[1]);
  const changed = TO ? TO : Array.isArray(orig) ? JSON.stringify(orig.map((v) => +(v * 1.5).toFixed(4))) :
    typeof orig === "number" ? String(+(orig * 1.5).toFixed(4)) : String(!orig);
  log.push(`changed to ${changed}`);
  await sleep(300);
  await type("#demo-threshold", changed, 2);
  await shot(3);
  await js(`[...document.querySelectorAll('button')].find(b => /Re-score/.test(b.textContent)).click()`);
  const ok = await waitFor("document.querySelector('.whatif-result') || document.querySelector('[role=alert]')", 30000);
  log.push(`what-if result: ${ok}`);
  await sleep(500);
  await js(`(() => { const r = document.querySelector('.whatif-result'); r && r.scrollIntoView({block: 'start'}); window.scrollBy(0, -260); })()`);
  await shot(14, "05b_whatif_result");
}

// 5. Ask RoboForge (only when the GPU lock was free and the bridge runs)
if (ASK) {
  await go("/ask", "document.querySelector('#ask-q')");
  await type("#ask-q", process.env.ASK_Q || "Why did Gurdy 4.0's first flight run die before launching anything?", 5);
  await js(`document.querySelector('.ask-form button[type=submit]').click()`);
  await sleep(1500);
  await shot(4, "06_ask_waiting");
  const ok = await waitFor("!document.querySelector('.ask-form button[type=submit]').disabled", 240000);
  log.push(`ask answered: ${ok}`);
  await sleep(800);
  await shot(16, "06_ask_answer");
  log.push(`ask text: ${await js("document.querySelector('main') ? document.querySelector('main').innerText.slice(0, 1500) : ''")}`);
}

writeFileSync(`${OUT}/capture_log.txt`, log.join("\n") + "\n");
console.log(log.join("\n"));
ws.close();
