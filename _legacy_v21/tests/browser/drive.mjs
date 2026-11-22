#!/usr/bin/env node
// Drives a local headless Chrome through a list of steps (JSON file) and prints one line per step.
//
//   tests/browser/run.sh flows | languages | pseudo     builds a fresh throwaway sandbox, serves it, runs that steps file
//
// or by hand:
//   python3 -m adlab demo --dir /tmp/adlab-check --end 2026-11-16
//   python3 -m adlab --home /tmp/adlab-check serve --port 58767 &
//   node tests/browser/drive.mjs tests/browser/flows.json http://127.0.0.1:58767
//
// Always run it against a throwaway sandbox like the one above, never against a workspace people use:
// the flows record decisions, notes, uploads and forecasts.
import { spawn } from 'node:child_process';
import fs from 'node:fs/promises';
import path from 'node:path';

const base = (process.argv[3] || 'http://127.0.0.1:58767').replace(/\/$/, '');
const steps = JSON.parse((await fs.readFile(process.argv[2], 'utf8')).replaceAll('{BASE}', base));
const work = path.dirname(path.resolve(process.argv[2]));
const profile = await fs.mkdtemp(path.join(work, 'profile-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars', '--force-color-profile=srgb',
  '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const port = await new Promise((resolve, reject) => {
  let buf = '';
  const t = setTimeout(() => reject(new Error('Chrome did not start: ' + buf.slice(-400))), 20000);
  chrome.stderr.on('data', d => { buf += d; const m = buf.match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)\//); if (m) { clearTimeout(t); resolve(m[1]); } });
});
let failed = 0;
try {
  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const ws = new WebSocket(targets.find(t => t.type === 'page').webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let seq = 0; const pending = new Map(); const waiters = []; const logs = [];
  ws.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { const { res, rej } = pending.get(m.id); pending.delete(m.id); m.error ? rej(new Error(m.error.message)) : res(m.result); }
    else if (m.method === 'Runtime.exceptionThrown') logs.push('EXCEPTION ' + (m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text));
    else if (m.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(m.params.type)) logs.push(m.params.type.toUpperCase() + ' ' + m.params.args.map(a => a.value ?? a.description).join(' '));
    else if (m.method) for (const w of waiters.splice(0)) (w.method === m.method ? w.res(m.params) : waiters.push(w));
  };
  const send = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pending.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params })); });
  const event = (method, ms = 15000) => Promise.race([new Promise(res => waiters.push({ method, res })), new Promise(res => setTimeout(res, ms))]);
  const run = async (expression) => {
    const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true, userGesture: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  await send('Page.enable'); await send('Runtime.enable');
  let size = [1440, 900];
  const setSize = async (w, h) => { size = [w, h]; await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 600 }); };
  await setSize(...size);
  for (const s of steps) {
    try {
      if (s.goto) { const loaded = event('Page.loadEventFired'); const nav = await send('Page.navigate', { url: s.goto }); if (nav.loaderId) await loaded; await sleep(s.settle ?? 350); console.log('goto', s.goto); }
      else if (s.viewport) { await setSize(...s.viewport); await sleep(200); console.log('viewport', s.viewport.join('x')); }
      else if (s.wait) await sleep(s.wait);
      else if (s.click) {
        const ok = await run(`(()=>{const e=document.querySelector(${JSON.stringify(s.click)});if(!e)return false;e.scrollIntoView({block:'center'});e.click();return true})()`);
        if (!ok) throw new Error('nothing matches ' + s.click);
        await sleep(s.settle ?? 250); console.log('click', s.click);
      }
      else if (s.fill) {
        const [sel, text] = s.fill;
        const ok = await run(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return false;e.focus();const d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value');d.set.call(e,${JSON.stringify(text)});e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return true})()`);
        if (!ok) throw new Error('nothing matches ' + sel);
        await sleep(150); console.log('fill', sel);
      }
      else if (s.key) {
        const codes = { Enter: 13, Escape: 27, Tab: 9, ArrowDown: 40, ArrowUp: 38, ArrowRight: 39, ArrowLeft: 37 };
        const base = { key: s.key, code: s.key, windowsVirtualKeyCode: codes[s.key] ?? s.key.toUpperCase().charCodeAt(0), modifiers: s.shift ? 8 : 0 };
        const text = s.key.length === 1 ? s.key : (s.key === 'Enter' ? '\r' : undefined);
        await send('Input.dispatchKeyEvent', { type: 'keyDown', ...base, text }); await send('Input.dispatchKeyEvent', { type: 'keyUp', ...base });
        await sleep(s.settle ?? 250); console.log('key', s.key);
      }
      else if (s.eval) console.log('eval', s.note || '', '→', JSON.stringify(await run(s.eval)));
      else if (s.expect) { const v = await run(s.expect); if (v !== true) { failed++; console.log('FAIL  ', s.note || s.expect, '→', JSON.stringify(v)); } else console.log('pass  ', s.note || s.expect); }
      else if (s.shot) {
        let clip;
        if (s.full) { const h = await run('Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)'); clip = { x: 0, y: 0, width: size[0], height: Math.min(h, s.maxHeight ?? 6000), scale: 1 }; }
        const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: !!s.full, ...(clip ? { clip } : {}) });
        const file = path.resolve(work, s.shot); await fs.mkdir(path.dirname(file), { recursive: true }); await fs.writeFile(file, Buffer.from(r.data, 'base64'));
        console.log('shot', file);
      }
    } catch (e) { failed++; console.log('FAIL  ', JSON.stringify(s).slice(0, 120), '→', e.message.split('\n')[0]); }
    for (const l of logs.splice(0)) { failed++; console.log('PAGE  ', l.slice(0, 300)); }
  }
  ws.close();
} finally {
  chrome.kill();
  await new Promise(r => setTimeout(r, 300));
  await fs.rm(profile, { recursive: true, force: true }).catch(() => {});
}
console.log(failed ? `${failed} problem(s)` : 'no problems');
process.exitCode = failed ? 1 : 0;
