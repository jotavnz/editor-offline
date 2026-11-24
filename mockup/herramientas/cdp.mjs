// Minimal Chrome DevTools Protocol helper for Edge headless (Node 22+, no installs).
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";

export async function launch(port = 9333) {
  const dir = mkdtempSync(join(tmpdir(), "bmedge-"));
  const proc = spawn(EDGE, ["--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
    `--remote-debugging-port=${port}`, `--user-data-dir=${dir}`, "about:blank"], { stdio: "ignore" });
  let targets;
  for (let i = 0; i < 60; i++) {
    try { targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); if (targets.length) break; } catch {}
    await new Promise(r => setTimeout(r, 250));
  }
  const page = targets.find(t => t.type === "page");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener("open", r));
  let id = 0; const pend = new Map(); const events = []; const listeners = [];
  ws.addEventListener("message", m => {
    const d = JSON.parse(m.data);
    if (d.id && pend.has(d.id)) { const { res, rej } = pend.get(d.id); pend.delete(d.id); d.error ? rej(new Error(JSON.stringify(d.error))) : res(d.result); }
    else if (d.method) { events.push(d); listeners.forEach(f => f(d)); }
  });
  const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; pend.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
  await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable");
  const errors = [];
  listeners.push(d => {
    if (d.method === "Runtime.exceptionThrown") errors.push("EXC " + (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text));
    if (d.method === "Runtime.consoleAPICalled" && d.params.type === "error") errors.push("console.error " + d.params.args.map(a => a.value ?? a.description).join(" "));
    if (d.method === "Log.entryAdded" && ["error"].includes(d.params.entry.level)) errors.push("log " + d.params.entry.text + " " + (d.params.entry.url || ""));
  });
  const api = {
    errors, send,
    async viewport(w, h) { await send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: false }); },
    async goto(url) { const loaded = new Promise(r => { const f = d => { if (d.method === "Page.loadEventFired") { listeners.splice(listeners.indexOf(f), 1); r(); } }; listeners.push(f); }); await send("Page.navigate", { url }); await loaded; await new Promise(r => setTimeout(r, 300)); },
    async eval(expr) { const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; },
    async shot(file) { const r = await send("Page.captureScreenshot", { format: "png" }); (await import("node:fs")).writeFileSync(file, Buffer.from(r.data, "base64")); },
    async key(key, opts = {}) {
      const map = { " ": ["Space", 32], Enter: ["Enter", 13], Tab: ["Tab", 9], ArrowLeft: ["ArrowLeft", 37], ArrowRight: ["ArrowRight", 39], ArrowUp: ["ArrowUp", 38], ArrowDown: ["ArrowDown", 40], Home: ["Home", 36], End: ["End", 35], Escape: ["Escape", 27] };
      const [code, vk] = map[key] || ["Key" + key.toUpperCase(), key.toUpperCase().charCodeAt(0)];
      const mod = (opts.ctrl ? 2 : 0) | (opts.shift ? 8 : 0);
      const text = key.length === 1 && !opts.ctrl ? key : (key === "Enter" ? "\r" : undefined);
      await send("Input.dispatchKeyEvent", { type: text ? "keyDown" : "rawKeyDown", key, code, windowsVirtualKeyCode: vk, modifiers: mod, text });
      await send("Input.dispatchKeyEvent", { type: "keyUp", key, code, windowsVirtualKeyCode: vk, modifiers: mod });
      await new Promise(r => setTimeout(r, 60));
    },
    async close() { try { ws.close(); } catch {} proc.kill(); await new Promise(r => setTimeout(r, 400)); try { rmSync(dir, { recursive: true, force: true }); } catch {} }
  };
  return api;
}
