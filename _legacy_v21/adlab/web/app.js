/* adlab team pages. Everything shown comes from api/data; every change goes back through the API. */
(() => {
'use strict';

const main = document.getElementById('main');
const railEl = document.getElementById('rail');
let D = null, sites = [], CUR = '$';
/* Tables with text in them are functions: the text is looked up when a screen is drawn, in the language of that
   moment, because the visitor can change language without loading the pages again. */
const shortStage = n => [txc('stage', 'Setup'), txc('stage', 'Seeding'), txc('stage', 'Learning'), txc('stage', 'Stabilising'),
  txc('stage', 'Consistent'), txc('stage', 'Scaling')][n];
const tabs = () => [['today', txc('tab', 'Today')], ['budget', tx('Budget plan')], ['tracking', tx('Tracking')], ['funnel', tx('Funnel')],
  ['creatives', tx('Creatives')], ['coaching', tx('Coaching')], ['upload', tx('Upload')]];
const isOk = s => s.status === 'ok';
const siteById = id => sites.find(s => s.buyer.id === id);
const isBuyer = () => D.role === 'buyer';

/* ---------- formatting ---------- */
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const isNum = v => typeof v === 'number' && Number.isFinite(v);
const fmt = (v, d) => v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const money = (v, d) => isNum(v) ? (v < 0 ? '−' : '') + CUR + fmt(Math.abs(v), d ?? (Math.abs(v) >= 1000 ? 0 : 2)) : '–';
const num = (v, d = 0) => isNum(v) ? fmt(v, d) : '–';
const pct = (v, d = 1) => isNum(v) ? fmt(v * 100, d) + '%' : '–';
const ratio = v => isNum(v) ? fmt(v, 2) : '–';

/* ---------- language ----------
   English is written in this file. Another language is a catalogue (lang/<code>.json) from English text to
   translation; a text without an entry stays English. The first argument of these functions is always a
   plain quoted string, so that tools/i18n_check.py can collect the texts.
     tx   plain string (toasts, titles, anything escaped later)    Tx   escaped for HTML, values escaped too
     Hx   escaped template, values are HTML built by the caller    txn / Txn   by number, {n} filled in
     txc / Txc   (use, text): one English word with two meanings, translated per use
   Numbers and money are written the same way in every language, so a figure here matches the brief. */
let LANG = 'en', CAT = {}, LOCALE = 'en-GB';
const CATS = { en: {} };
const MARKED = (() => {
  const plain = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ', marked = [...'àḃćďéḟĝĥíĵķĺḿńóṕɋŕśťúṽẃẍýźÀḂĆĎÉḞĜĤÍĴĶĹḾŃÓṔɊŔŚŤÚṼẂẌÝŹ'];
  return Object.fromEntries([...plain].map((c, i) => [c, marked[i]]));
})();
const mark = s => s.replace(/\{\w+\}|[A-Za-z]/g, x => x.length > 1 ? x : MARKED[x]);   // the test language: see docs/07-languages.md
const lookup = (text, ctx) => { if (LANG === 'xx') return mark(text); const hit = CAT[ctx ? `${ctx}|${text}` : text]; return hit === undefined ? text : hit; };
const fill = (s, p, f) => p ? s.replace(/\{(\w+)\}/g, (m, k) => (k in p ? f(p[k]) : m)) : s;
const tx = (text, p) => fill(lookup(text), p, String);
const Tx = (text, p) => fill(esc(lookup(text)), p, esc);
const Hx = (text, p) => fill(esc(lookup(text)), p, String);
const txn = (one, many, n, p) => tx(n === 1 ? one : many, { n: num(n), ...p });
const Txn = (one, many, n, p) => Tx(n === 1 ? one : many, { n: num(n), ...p });
const txc = (ctx, text, p) => fill(lookup(text, ctx), p, String);
const Txc = (ctx, text, p) => fill(esc(lookup(text, ctx)), p, esc);
const wanted = () => new URLSearchParams(location.search).get('lang') || local.lang || '';
const withLang = path => { const w = wanted(); return w ? `${path}${path.includes('?') ? '&' : '?'}lang=${encodeURIComponent(w)}` : path; };
async function useLanguage(code) {
  if (code !== 'en' && code !== 'xx' && !CATS[code]) {
    try { const r = await fetch(`lang/${encodeURIComponent(code)}.json`, { cache: 'no-cache' }); CATS[code] = r.ok ? await r.json() : {}; } catch (e) { CATS[code] = {}; }
  }
  LANG = code; CAT = CATS[code] || {};
  LOCALE = ((D.languages || []).find(l => l.code === code) || {}).locale || 'en-GB';
  document.documentElement.lang = code === 'xx' ? 'en' : code;
  document.querySelectorAll('[data-t]').forEach(e => { e.textContent = tx(e.dataset.t); });
  document.querySelectorAll('[data-t-label]').forEach(e => { e.setAttribute('aria-label', tx(e.dataset.tLabel)); });
}

const DATES = {};
const dateFmt = long => DATES[LOCALE + long] || (DATES[LOCALE + long] = new Intl.DateTimeFormat(LOCALE, { day: 'numeric', month: 'short', timeZone: 'UTC', ...(long ? { year: 'numeric' } : {}) }));
const asDate = iso => new Date(String(iso).slice(0, 10) + 'T00:00:00Z');
const dated = s => LANG === 'xx' ? mark(s) : s;   // the test language accents the month the browser wrote, so that a date does not pass for untranslated text
const day = iso => iso ? dated(dateFmt('').format(asDate(iso))) : '–';
const dayLong = iso => iso ? dated(dateFmt('y').format(asDate(iso))) : '–';
/* cap1 is for text that arrives without a capital where one is wanted: the server's reasons and messages, and codes
   shown for want of a name. It leaves scripts without capitals as they are. */
const cap1 = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : '';
/* A text as a sentence: the full stop is text too (。 in Chinese), and a text that already ends one is left alone. */
const sentence = t => /[.!?。！？]$/.test(t) ? t : t + tx('.');

/* ---------- icons: one stroke, one weight ---------- */
const PATHS = {
  check: '<path d="M3.5 8.5l3 3 6-7"/>',
  alert: '<path d="M8 2.5l6 10.5H2z"/><path d="M8 6.8v2.9M8 11.6v.2"/>',
  fail: '<circle cx="8" cy="8" r="6"/><path d="M5.8 5.8l4.4 4.4M10.2 5.8l-4.4 4.4"/>',
  up: '<path d="M8 13V3.5M4 7.5l4-4 4 4"/>',
  down: '<path d="M8 3v9.5M4 8.5l4 4 4-4"/>',
  pause: '<path d="M5.5 3.5v9M10.5 3.5v9"/>',
  hold: '<path d="M3.5 8h9"/>',
  merge: '<path d="M3 4h2.5l4 4H13M3 12h2.5l2-2M11 6l2 2-2 2"/>',
  chevron: '<path d="M6 4l4 4-4 4"/>',
  upload: '<path d="M8 10.5V3M5 6l3-3 3 3M3 10.5v2.5h10v-2.5"/>',
  download: '<path d="M8 3v7.5M5 7.5l3 3 3-3M3 10.5v2.5h10v-2.5"/>',
  note: '<path d="M3 13l.7-3 7.2-7.2 2.3 2.3L6 12.3z"/>',
  menu: '<path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11"/>',
  clock: '<circle cx="8" cy="8" r="6"/><path d="M8 4.8V8l2.2 1.4"/>',
  plus: '<path d="M8 3.5v9M3.5 8h9"/>',
};
const icon = (name, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 16 16" aria-hidden="true">${PATHS[name] || ''}</svg>`;

/* ---------- state ----------
   Decisions, notes, uploads and forecasts live on the server. Only two personal things stay in this
   browser: the trainee's draft answer to the case, and the name used for forecasts. */
const KEY = 'adlab-pages-v2';
const local = { caseAnswer: '', caseRevealed: false, caseDate: '', who: '', lang: '' };
try { Object.assign(local, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) { /* private window: keep defaults */ }
const saveLocal = () => { try { localStorage.setItem(KEY, JSON.stringify(local)); } catch (e) { /* not stored */ } };
const ui = { expanded: new Set(), seen: new Set(), rejecting: null, ownerEditing: null, uploads: {}, verdict: 'all', tagType: 'angle',
  focus: null, pickTarget: null, drafts: {}, newSite: null, siteError: null, loadedAt: 0,
  aiBusy: '', aiChats: {}, aiTestResult: null };

async function api(path, body) {
  const r = await fetch(withLang(path), body === undefined ? { cache: 'no-store' }
    : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  let j = null;
  try { j = await r.json(); } catch (e) { /* not JSON */ }
  if (!r.ok || !j) throw Object.assign(new Error((j && j.error) || tx('the server answered {status}', { status: r.status })), { field: j && j.field });
  return j;
}
async function load() {
  D = await api('api/data');
  sites = D.sites; CUR = D.currency || '$'; ui.loadedAt = Date.now();
  await useLanguage(D.lang || 'en');
  document.querySelectorAll('.tag-sandbox').forEach(e => { e.hidden = !D.synthetic; });
  if (local.caseDate !== (D.date || '')) { Object.assign(local, { caseAnswer: '', caseRevealed: false, caseDate: D.date || '' }); saveLocal(); }
}
/* Send one change, then show the server's version of the truth. */
async function change(path, body, { ok, focus } = {}) {
  let done = false;
  try { await api(path, body); done = true; await load(); } catch (e) { if (!done) toast(tx('Not saved: {reason}', { reason: e.message })); }
  if (done && ok) ok();
  if (focus) ui.focus = focus;
  render({ keep: true });
  return done;
}

/* What a gap is about is told by its `kind`. Reports written before gaps had one are recognised by their English wording. */
const isGap = (g, kind, old) => g.kind ? g.kind === kind : old.test(g.what || '');
const recKey = (s, r) => `${s.buyer.id}:${r.id}`;
const decided = r => r.status && r.status !== 'proposed';
const buyerRecs = s => (s.recs || []).filter(r => r.action !== 'owner');
const ownerRecs = s => (s.recs || []).filter(r => r.action === 'owner');
const openCount = (s, prio) => buyerRecs(s).filter(r => (!prio || r.priority === prio) && !decided(r)).length;
const findRec = k => { const [sid, rid] = k.split(':'), s = siteById(sid); return s && s.recs.find(x => String(x.id) === rid); };

/* ---------- small shared pieces ---------- */
const healthState = h => h === 'fail' ? `<span class="state fail">${icon('fail')}${Tx('Fails')}</span>`
  : h === 'warn' ? `<span class="state warn">${icon('alert')}${Tx('Check')}</span>` : `<span class="state ok">${icon('check')}${Tx('Passes')}</span>`;

/* Pieces of running text that follow one another in a paragraph: two sentences, a link after a sentence, a
   label before its text. English puts a space between them, and that gap is text too. The pieces are HTML. */
const flow = (...parts) => parts.filter(Boolean).reduce((a, b) => (a ? Hx('{first} {next}', { first: a, next: b }) : b), '');

/* A rule with the area it belongs to (the first letter of its id): "Tracking T1". */
function areaRule(rule) {
  const p = { rule };
  switch (String(rule)[0]) {
    case 'T': return tx('Tracking {rule}', p);
    case 'L': return tx('Learning phase {rule}', p);
    case 'B': return tx('Budget {rule}', p);
    case 'C': return tx('Creative {rule}', p);
    case 'F': return tx('Funnel {rule}', p);
    case 'D': return tx('Data {rule}', p);
    default: return tx('Rule {rule}', p);
  }
}
const staleChip = days => `<span class="chip warn">${icon('clock')}${Txn('{n} day old', '{n} days old', days)}</span>`;
const decidedText = r => r.decision_note ? Tx('Decided {date}: {note}', { date: day(r.decided_at), note: r.decision_note })
  : Tx('Decided {date}: no note', { date: day(r.decided_at) });

function track(st) {
  const cur = st.stage, rep = Math.max(st.reported_stage ?? cur, cur);
  const segs = D.stages.map(x => `<span class="seg ${x.n <= cur ? `on s${x.n}${x.n === cur ? ' cur' : ''}` : (x.n <= rep ? 'ghost' : '')}"></span>`).join('');
  const label = rep > cur ? Tx('Stage {stage} of 5, {name}. On reported numbers it would be stage {reported}', { stage: cur, name: st.name, reported: rep })
    : Tx('Stage {stage} of 5, {name}', { stage: cur, name: st.name });
  return `<div class="track" role="img" aria-label="${label}">${segs}</div>`;
}
const emptyTrack = () => `<div class="track" role="img" aria-label="${Tx('No stage yet')}">${D.stages.map(() => '<span class="seg"></span>').join('')}</div>`;

function roasCell(s) {
  const v = s.windows.d7.roas, be = s.econ.be_roas;
  if (!isNum(v)) return '–';
  if (s.tracking.health === 'fail') return `<span class="with-chip"><span class="chip warn">${Tx('unverified')}</span>${ratio(v)}</span>`;
  if (v < be) return `<span class="with-chip"><span class="chip fail">${icon('down')}${Tx('below {breakeven}', { breakeven: ratio(be) })}</span>${ratio(v)}</span>`;
  return `${ratio(v)}<span class="sub">${Tx('breakeven {value}', { value: ratio(be) })}</span>`;
}

/* ---------- navigation rail ---------- */
function rail(r) {
  const cur = (page, site) => r.page === page && (!site || r.site === site) ? ' aria-current="page"' : '';
  const waiting = sites.reduce((n, s) => n + ownerRecs(s).filter(x => !decided(x)).length, 0);
  const brand = D.brand || 'Peptides Ad Brain V2.1';
  return `
    <a class="rail-brand" href="#/${isBuyer() ? `site/${esc(sites[0].buyer.id)}/today` : 'team'}" translate="no">${esc(brand)}</a>
    <p class="rail-date">${D.date ? Tx('Analysis of {date}', { date: dayLong(D.date) }) : Tx('No analysis yet')}</p>
    ${isBuyer() ? '' : `<a class="nav-link" href="#/team"${cur('team')}><span class="grow">${Tx('Team')}</span>${waiting ? `<span class="count" title="${Tx('Decisions waiting for the owner')}">${waiting}</span>` : ''}</a>`}
    <p class="rail-group" id="rail-sites">${isBuyer() ? Tx('Your site') : Tx('Sites')}</p>
    <ul aria-labelledby="rail-sites">${sites.map(s => {
      const ok = isOk(s), n = ok ? openCount(s, 1) : 0;
      return `<li><a class="nav-link" href="#/site/${esc(s.buyer.id)}/${ok ? 'today' : 'upload'}"${cur('site', s.buyer.id)}>
        <span class="pip ${ok ? `s${s.stage.stage}` : 'none'}" aria-hidden="true">${ok ? s.stage.stage : '–'}</span>
        <span class="grow">${esc(s.buyer.name)}<span class="sub">${esc(s.buyer.site)}</span></span>
        <span class="vh">${ok ? Tx('Stage {stage}, {name}.', { stage: s.stage.stage, name: s.stage.name }) : Tx('No analysis yet.')}</span>
        ${ok && s.tracking.health === 'fail' ? `${icon('fail', 'flag')}<span class="vh">${Tx('Tracking fails.')}</span>` : ''}
        ${ok ? `<span class="count${n ? '' : ' zero'}" title="${Tx('Open actions for today')}">${n}</span><span class="vh">${Tx('open for today')}</span>` : ''}</a></li>`;
    }).join('')}</ul>
    ${isBuyer() ? '' : `<a class="nav-link add" href="#/sites/new"${cur('newsite')}><span class="pip add" aria-hidden="true">${icon('plus')}</span><span class="grow">${Tx('Add a site')}</span></a>`}
    <p class="rail-group">${isBuyer() ? Txc('menu', 'Learning') : Tx('Learning and feedback')}</p>
    <a class="nav-link" href="#/trainee"${cur('trainee')}><span class="grow">${Tx('Trainee')}</span></a>
    ${isBuyer() ? '' : `<a class="nav-link" href="#/ai"${cur('ai')}><span class="grow">🤖 AI 引擎配置</span><span class="count${D.ai && D.ai.active ? '' : ' zero'}">${D.ai && D.ai.active ? '共享中' : '待配'}</span></a>`}
    ${isBuyer() ? '' : `<a class="nav-link" href="#/feedback"${cur('feedback')}><span class="grow">${Tx('Feedback')}</span>${D.feedback.length ? `<span class="count">${D.feedback.length}</span>` : ''}</a>`}
    ${isBuyer() ? `<div class="rail-foot">🤖 AI 参谋：${D.ai && D.ai.active ? `已就绪 (${esc(D.ai.model)})` : '待超管配置密钥'}</div>` : ''}
    ${D.ui_language_switch && D.languages.length > 1 ? `<div class="rail-lang"><label for="lang">${Tx('Language')}</label>
      <select id="lang" data-fid="lang">${D.languages.map(l => `<option value="${esc(l.code)}" lang="${esc(l.code)}"${l.code === LANG ? ' selected' : ''}>${esc(l.name)}</option>`).join('')}</select></div>` : ''}
    ${D.authenticated ? `<div class="rail-foot"><button class="link-btn" type="button" data-act="logout" style="color:#d6e8e0">退出当前账号登录</button></div>` : ''}
    ${D.synthetic || !isBuyer() ? `<div class="rail-foot">${D.synthetic ? `${flow(`<strong>${Tx('Sandbox.')}</strong>`, Tx('Every site, buyer and number here is invented.'))}<br>` : ''}
      ${isBuyer() ? '' : Hx('{alt} + click anything to leave a note about these pages, or {write_one}.', { alt: `<kbd>${Tx('Alt')}</kbd>`,
        write_one: `<button class="link-btn" type="button" data-act="note-open">${Tx('write one for this screen')}</button>` })}</div>` : ''}`;
}

/* ================= TEAM ================= */
/* The number of sites as the lede says it: a word up to eight, figures after that. */
const numberWord = n => ({ 0: tx('Zero'), 2: tx('Two'), 3: tx('Three'), 4: tx('Four'), 5: tx('Five'), 6: tx('Six'), 7: tx('Seven'), 8: tx('Eight') })[n] || String(n);
/* What the ads are grouped by: a part of the ad name. */
const tagName = type => ({ angle: tx('Angle'), format: tx('Format'), hook: tx('Hook') })[type] || cap1(type);

function teamPage() {
  const ok = sites.filter(isOk);
  const sum = k => ok.reduce((n, s) => n + (s.windows.d7[k] || 0), 0);
  const spend = sum('spend'), pur = sum('purchases'), val = sum('purchase_value');
  const owner = ok.flatMap(s => ownerRecs(s).map(r => ({ s, r })));
  const waiting = owner.filter(x => !decided(x.r)).length;
  const p1 = ok.reduce((n, s) => n + openCount(s, 1), 0);
  const failing = ok.filter(s => s.tracking.health === 'fail');

  const board = sites.map(s => {
    const head = `<th scope="row"><a class="site-link" href="#/site/${esc(s.buyer.id)}/${isOk(s) ? 'today' : 'upload'}">${esc(s.buyer.name)}</a><span class="sub">${esc(s.buyer.site)}</span></th>`;
    if (!isOk(s)) return `<tr>${head}<td class="stage">${emptyTrack()}<span class="stage-name">${Tx('No analysis yet')}</span>
      <span class="blocker">${flow(Tx('Nothing has been analysed for this site.'), `<a href="#/site/${esc(s.buyer.id)}/upload">${Tx('Upload the first exports')}</a>`)}</span></td><td colspan="4"></td></tr>`;
    const st = s.stage, f = st.facts, n = openCount(s, 1);
    return `<tr>${head}
      <td class="stage" data-label="${Tx('Stage')}">${track(st)}<span class="stage-name">${Tx('Stage {stage}: {name}', { stage: st.stage, name: st.name })}</span>
        <span class="blocker">${esc(st.blockers[0] || tx('Nothing in the way: keep it steady.'))}</span></td>
      <td class="n" data-label="${Tx('Purchases, 7 days')}"><span class="v">${num(f.p7)}<span class="sub">${Tx('sales on {days} of 7 days', { days: num(f.sale_days7) })}</span></span></td>
      <td class="n" data-label="${Tx('ROAS, 7 days')}"><span class="v">${roasCell(s)}</span></td>
      <td data-label="${Tx('Tracking')}"><span class="v">${healthState(s.tracking.health)}</span></td>
      <td class="n" data-label="${Tx('To do today')}"><span class="v">${n ? `<a href="#/site/${esc(s.buyer.id)}/today" title="${Txn('{n} action to do today', '{n} actions to do today', n)}">${n}</a>` : '0'}</span></td>
    </tr>`;
  }).join('');

  const decisions = owner.map(({ s, r }) => {
    const k = recKey(s, r), saved = decided(r), editing = ui.ownerEditing === k;
    return `<li class="decision" data-note="${Tx('Owner decision: {title}', { title: r.title })}">
      <div class="decision-head"><h3>${esc(r.title)}</h3>
        <span class="chips"><span class="chip">${esc(s.buyer.name)}</span><span class="chip">${esc(areaRule(r.rule))}</span></span></div>
      <p>${esc(r.why)}</p><p>${esc(r.how)}</p>
      ${editing
        ? `<form data-form="owner" data-id="${esc(k)}" novalidate>
            <label for="own-${esc(k)}">${Tx("Owner's decision")}</label>
            <textarea id="own-${esc(k)}" name="decision" autocomplete="off" rows="2" maxlength="600" placeholder="${Tx('One sentence is enough…')}" data-fid="ownertext-${esc(k)}">${esc(saved ? r.decision_note : '')}</textarea>
            <p class="field-error" role="alert" hidden>${Tx('Write the decision first. One sentence is enough.')}</p>
            <div class="row-end"><button class="btn" type="button" data-act="owner-cancel">${Tx('Cancel')}</button><button class="btn primary" type="submit">${Tx('Record decision')}</button></div>
          </form>`
        : saved
        ? `<p class="saved">${flow(`${icon('check')} ${decidedText(r)}`,
            `<button class="link-btn" type="button" data-act="owner-edit" data-id="${esc(k)}" data-fid="ownerbtn-${esc(k)}">${Txc('button', 'Change')}</button>`)}</p>`
        : `<p style="margin-top:10px"><button class="btn" type="button" data-act="owner-edit" data-id="${esc(k)}" data-fid="ownerbtn-${esc(k)}">${icon('note')}${Tx('Record the decision')}</button></p>`}
    </li>`;
  }).join('');

  const steps = [['ctr', Tx('Click rate'), 2], ['lpv_rate', Tx('Landing rate'), 0], ['atc_rate', Tx('Add to cart'), 1], ['ic_rate', Tx('To checkout'), 0], ['pur_rate', Tx('To purchase'), 0]];
  const rate = (s, k) => (s.funnel.table.find(x => x.key === k) || {}).now;
  const lows = Object.fromEntries(steps.map(([k]) => [k, Math.min(...ok.map(s => rate(s, k)).filter(isNum))]));
  const funnel = ok.map(s => `<tr><th scope="row"><a href="#/site/${esc(s.buyer.id)}/funnel">${esc(s.buyer.name)}</a></th>
    <td class="n">${money(s.funnel.cpm_now)}</td>
    ${steps.map(([k, , d]) => { const v = rate(s, k); return `<td class="n${v === lows[k] ? ' low' : ''}">${pct(v, d)}${v === lows[k] ? `<span class="vh"> ${Tx('lowest')}</span>` : ''}</td>`; }).join('')}
    <td class="n">${money(s.windows.d7.cpa)}</td></tr>`).join('');

  const types = [...new Set(D.tags.map(t => t.type))];
  if (!types.includes(ui.tagType)) ui.tagType = types[0];
  const be = ok.length ? ok.map(s => s.econ.be_roas).sort((a, b) => a - b)[Math.floor(ok.length / 2)] : null;
  const tagRows = D.tags.filter(t => t.type === ui.tagType).sort((a, b) => (b.roas || 0) - (a.roas || 0)).map(t => `<tr>
    <th scope="row">${esc(t.value)}</th><td>${t.buyers.map(b => esc((siteById(b) || { buyer: { name: b } }).buyer.name)).join(Tx(', '))}</td>
    <td class="n">${num(t.ads)}</td><td class="n">${money(t.spend)}</td><td class="n">${pct(t.ctr, 2)}</td><td class="n">${pct(t.cvr, 2)}</td>
    <td class="n">${money(t.cpa)}</td><td class="n"><span class="with-chip">${isNum(t.roas) && isNum(be) && t.roas < be ? `<span class="chip fail">${icon('down')}${Tx('below {breakeven}', { breakeven: ratio(be) })}</span>` : ''}${ratio(t.roas)}</span></td></tr>`).join('');

  const kinds = { meta: tx('ads'), woo: tx('orders'), behavior: tx('site behaviour'), creative: tx('creatives'), note: tx('note') };
  const uploads = sites.map(s => `<tr><th scope="row"><a href="#/site/${esc(s.buyer.id)}/upload">${esc(s.buyer.name)}</a></th>
    <td>${s.upload.ads_to ? day(s.upload.ads_to) : `<span class="muted">${Tx('nothing yet')}</span>`}${s.stale_days ? ` ${staleChip(s.stale_days)}` : ''}</td>
    <td>${s.upload.today.length ? s.upload.today.map(k => esc(kinds[k] || k)).join(Tx(', ')) : `<span class="muted">${Tx('nothing today')}</span>`}</td>
    <td>${(s.gaps || []).length ? s.gaps.map(g => Tx('{label}: {text}', { label: g.what, text: g.detail })).join('<br>') : `<span class="muted">${Tx('Complete')}</span>`}</td></tr>`).join('');

  return `<div class="page">
    <div class="page-head"><h1>${Tx('Team')}</h1>
      <p class="lede">${flow(sites.length === 1 ? Tx('One site on the same road from a new pixel to consistent sales.')
          : Tx('{count} sites on the same road from a new pixel to consistent sales.', { count: numberWord(sites.length) }),
        D.date && Tx('Analysis of {date}.', { date: dayLong(D.date) }),
        D.date && `<a href="${withLang('doc/team')}">${Tx('Open as one document')}</a>`)}</p></div>
    ${!sites.length ? `<div class="panel panel-pad" style="margin-bottom:20px;border-left:4px solid #1a6a4d">
      <h2 style="margin:0 0 8px">🚀 零 Mock 纯净生产态已就绪 · 第一步：创建你的首个真实站点</h2>
      <p style="margin:0 0 12px">所有演示数据已彻底清空。请先添加你的第一个真实独立站与所属投手（系统会自动分配账号 <code>b1</code>，密码 <code>buyer123</code>），随后拖入你手头的历史 CSV 导出表即可跑出首份真实战报。</p>
      <a class="btn primary" href="#/sites/new" style="display:inline-flex;text-decoration:none">➕ 添加第一个真实独立站</a>
    </div>` : ok.length ? `<div class="panel summary-line">
      <span>${waiting ? `<button class="link-btn" type="button" data-act="jump" data-target="owner">${Txn('{n} decision waiting for the owner', '{n} decisions waiting for the owner', waiting)}</button>` : Tx('No decision waiting for the owner')}</span>
      <span>${ok.length === 1 ? Txn('{n} action to do today across 1 site', '{n} actions to do today across 1 site', p1)
        : Txn('{n} action to do today across {sites} sites', '{n} actions to do today across {sites} sites', p1, { sites: num(ok.length) })}</span>
      ${failing.length ? `<span>${icon('fail')} ${Hx('Tracking fails on {sites}', { sites: failing.map(s => `<a href="#/site/${esc(s.buyer.id)}/tracking">${esc(s.buyer.name)}</a>`).join(Tx(', ')) })}</span>` : ''}
      <span class="muted">${Tx('7 days, all sites: {spend} spent, {purchases} purchases, {cost} each, ROAS {roas}',
        { spend: money(spend), purchases: num(pur), cost: money(pur ? spend / pur : null), roas: ratio(spend ? val / spend : null) })}</span>
    </div>` : `<div class="panel empty" style="margin-bottom:20px"><strong>${Tx('No analysis yet.')}</strong>${Tx("Each buyer uploads the day's exports on their site's Upload tab. The first daily run then fills this page.")}</div>`}

    <section aria-labelledby="h-board">
      <h2 id="h-board" class="vh">${Tx('Stage board')}</h2>
      <div class="panel"><div class="scroll-x"><table class="tbl board">
        <thead><tr><th>${Tx('Site')}</th>
          <th class="stage"><div class="track-labels">${D.stages.map(x => `<span title="${esc(x.when)}"><span class="lbl-n">${x.n}</span><span class="lbl-t">${esc(shortStage(x.n))}</span></span>`).join('')}</div>
            <span class="vh">${Tx('Stage, and what stands in the way of the next one')}</span></th>
          <th class="n">${Tx('Purchases, 7 d')}</th><th class="n">${Tx('ROAS, 7 d')}</th><th>${Tx('Tracking')}</th><th class="n">${Txc('column', 'Today')}</th></tr></thead>
        <tbody>${board}</tbody></table></div>
        ${ok.length ? `<p class="legend"><span><span class="seg on s3"></span>${Tx('Stage reached, on numbers that can be trusted')}</span>
          <span><span class="seg ghost"></span>${Tx('Where the reported numbers would put the site if tracking passed')}</span>
          <span>${Tx('Full signal is about 50 purchases a week in one ad set')}</span></p>` : ''}
      </div>
    </section>

    <section class="section" id="owner" aria-labelledby="h-owner" tabindex="-1">
      <h2 id="h-owner">${Tx("Needs the owner's decision")}</h2>
      <p class="hint">${Tx("Caps and margins are the owner's to set. Everything else is decided inside them.")}</p>
      ${owner.length ? `<ul class="panel">${decisions}</ul>` : `<div class="panel empty"><strong>${Tx('Nothing is waiting.')}</strong>${Tx('Questions about caps and margins appear here when the data raises them.')}</div>`}
    </section>

    ${LANG === 'zh' && D.boss_briefing && D.boss_briefing.spend7 ? `<section class="section" aria-labelledby="h-boss-brief">
      <h2 id="h-boss-brief">🏛️ 老板专属：《全局经营决策与 Meta 竞价原理深讲内参》</h2>
      <p class="hint">已扣除冻干粉生产履约成本及三四手高风控通道扣点（7.5% 手续费 + 10% 循环押金占用 + 2.5% 拒付缓冲），按真实净利 POAS 与 B2B 诊所大单校准。</p>
      <div class="panel panel-pad" style="margin-bottom:14px">
        <dl class="kv">
          <div><dt>7日全盘真实贡献净利</dt><dd><strong>${money(D.boss_briefing.net_profit7)}</strong>（循环押金池占用 ${money(D.boss_briefing.rolling_reserve7)}）</dd></div>
          <div><dt>全局真实 POAS (净利÷广告费)</dt><dd><strong>${ratio(D.boss_briefing.global_poas7)}</strong></dd></div>
          <div><dt>B2B 批发/诊所大客户 ($600+)</dt><dd><strong>${num(D.boss_briefing.vip_orders7)} 笔</strong>（营收 ${money(D.boss_briefing.vip_net7)}，占比 ${pct(D.boss_briefing.vip_share7, 1)}）</dd></div>
          <div><dt>全盘卡 Pending 待催付单</dt><dd>${num(D.boss_briefing.pending_orders7)} 笔${(D.boss_briefing.breaker_sites || []).length ? ` <span class="chip fail">熔断保护站点：${esc(D.boss_briefing.breaker_sites.join('、'))}</span>` : ''}</dd></div>
        </dl>
        ${D.boss_briefing.regions && (D.boss_briefing.regions.US || D.boss_briefing.regions.PR) ? `<div class="scroll-x" style="margin-top:14px"><table class="tbl">
          <thead><tr><th>美本 vs 波多黎各流量剪刀差</th><th class="n">7日花费</th><th class="n">CPM</th><th class="n">实付单</th><th class="n">实付净额</th><th class="n">客单价 AOV</th><th class="n">$600+ 大单</th><th class="n">估算 POAS</th></tr></thead>
          <tbody>${['US', 'PR'].filter(k => D.boss_briefing.regions[k]).map(k => {
            const rd = D.boss_briefing.regions[k];
            return `<tr><th scope="row">${k === 'US' ? '美国本土 48 州 (US)' : '波多黎各免清关区 (PR)'}</th><td class="n">${money(rd.spend)}</td><td class="n">${money(rd.cpm)}</td><td class="n">${num(rd.paid)}</td><td class="n">${money(rd.net)}</td><td class="n">${money(rd.aov)}</td><td class="n">${num(rd.vip)}</td><td class="n">${ratio(rd.poas)}</td></tr>`;
          }).join('')}</tbody></table></div>` : ''}
        ${(D.boss_briefing.top_skus || []).length ? `<div class="scroll-x" style="margin-top:14px"><table class="tbl">
          <thead><tr><th>核心多肽 Kit SKU</th><th>规格与定位</th><th class="n">7日售出盒数</th><th class="n">实付营收</th><th class="n">扣通道费后净利</th></tr></thead>
          <tbody>${D.boss_briefing.top_skus.slice(0, 6).map(sk => `<tr><th scope="row"><code>${esc(sk.sku)}</code></th><td>${esc(sk.name)} · <span class="muted">${esc(sk.tier_tag)}</span></td><td class="n">${num(sk.qty)}</td><td class="n">${money(sk.revenue)}</td><td class="n"><strong>${money(sk.net_profit)}</strong></td></tr>`).join('')}</tbody></table></div>` : ''}
      </div>
      ${aiCopilotBox('team', '🤖 老板全局 AI 经营总参谋（跨站全盘数据实时推演）')}
    </section>` : ''}

    ${ok.length >= 2 ? `<section class="section" aria-labelledby="h-funnel">
      <h2 id="h-funnel">${Tx('Funnel side by side, last 7 days')}</h2>
      <p class="hint">${Tx('The lowest rate in each column is marked: that step is where that site loses most, and usually its cheapest improvement.')}</p>
      <div class="panel scroll-x"><table class="tbl">
        <thead><tr><th>${Tx('Site')}</th><th class="n">${Tx('CPM')}</th>${steps.map(x => `<th class="n">${x[1]}</th>`).join('')}<th class="n">${Tx('Cost per purchase')}</th></tr></thead>
        <tbody>${funnel}</tbody></table></div>
    </section>` : ''}

    <section class="section" aria-labelledby="h-tags">
      <h2 id="h-tags">${Tx('Creative patterns across sites, last 14 days')}</h2>
      <p class="hint">${Tx('Read from the ad names. A pattern that pays on one site is the first thing to test on the others.')}</p>
      ${D.tags.length ? `<div class="panel">
        <div class="toolbar"><div class="seg-control" role="group" aria-label="${Tx('Group ads by')}">${types.map(t =>
          `<button type="button" data-act="tag-type" data-id="${esc(t)}" data-fid="tag-${esc(t)}" aria-pressed="${t === ui.tagType}">${esc(tagName(t))}</button>`).join('')}</div></div>
        <div class="scroll-x"><table class="tbl">
          <thead><tr><th>${esc(tagName(ui.tagType))}</th><th>${Tx('Run by')}</th><th class="n">${Tx('Ads')}</th><th class="n">${Tx('Spend')}</th><th class="n">${Tx('Click rate')}</th><th class="n">${Tx('Purchases per click')}</th><th class="n">${Tx('Cost per purchase')}</th><th class="n">${Tx('ROAS')}</th></tr></thead>
          <tbody>${tagRows}</tbody></table></div>
      </div>` : `<div class="panel empty"><strong>${Tx('No patterns yet.')}</strong>${Tx('They appear once ads are named by the convention (code, format, angle, hook, version) and have spent enough to compare.')}</div>`}
    </section>

    <section class="section" aria-labelledby="h-up">
      <h2 id="h-up">${Tx('Uploads')}</h2>
      <div class="panel scroll-x"><table class="tbl"><thead><tr><th>${Tx('Site')}</th><th>${Tx('Ad data to')}</th><th>${Tx('Uploaded today')}</th><th>${Tx('Missing')}</th></tr></thead><tbody>${uploads}</tbody></table></div>
    </section>
  </div>`;
}

/* ================= SITE ================= */
/* The line under the site's name. How experienced the buyer is arrives as a code, and each code has its own sentence;
   a code the pages do not know is shown as it comes. A date that is behind carries its age with it. */
function siteLine(s) {
  const p = { site: `<span translate="no">${esc(s.buyer.site)}</span>`, date: s.stale_days ? `${day(s.as_of)} ${staleChip(s.stale_days)}` : day(s.as_of) };
  const level = s.buyer.experience;
  return level === 'novice' ? Hx('{site}, in training, data through {date}.', p)
    : level === 'intermediate' ? Hx('{site}, intermediate, data through {date}.', p)
    : level === 'senior' ? Hx('{site}, senior, data through {date}.', p)
    : Hx('{site}, {experience}, data through {date}.', { ...p, experience: esc(level) });
}

function sitePage(r) {
  const s = siteById(r.site);
  if (!isOk(s)) return `<div class="page">
    <div class="site-head"><div>
      <h1>${esc(s.buyer.name)}</h1>
      <p class="site-meta"><span translate="no">${esc(s.buyer.site)}</span></p>
      <div class="site-stage">${emptyTrack()}<p class="stage-name">${Tx('No analysis yet')}</p>
        <p class="focus">${Tx('Upload the Meta ads export and the orders export below. The first daily run places this site on the road and writes its first brief.')}</p>
        ${s.removable && !isBuyer() ? `<p class="take-back">${flow(Tx('Added by mistake?'),
          `<button class="link-btn" type="button" data-act="site-remove" data-id="${esc(s.buyer.id)}">${Tx('Remove this site')}</button>`,
          `<span class="muted">${Tx('Possible until something is uploaded or noted for it.')}</span>`)}</p>` : ''}</div>
    </div></div>
    <nav class="tabs" aria-label="${esc(s.buyer.name)}"><a class="tab" href="#/site/${esc(s.buyer.id)}/upload" aria-current="page">${Tx('Upload')}</a></nav>
    ${uploadTab(s)}</div>`;
  const st = s.stage, t = s.plan.totals, w = s.windows.d7, h = s.tracking.health;
  const open1 = openCount(s, 1);
  const tabLinks = tabs().map(([id, label]) => `<a class="tab" href="#/site/${esc(s.buyer.id)}/${id}"${id === r.tab ? ' aria-current="page"' : ''}>${esc(label)}${
    id === 'today' && open1 ? `<span class="count">${open1}</span><span class="vh">${Txc('actions', 'open')}</span>` : ''}${
    id === 'tracking' && h !== 'ok' ? `${icon(h === 'fail' ? 'fail' : 'alert', h)}<span class="vh">${h === 'fail' ? Tx('fails') : Tx('needs a check')}</span>` : ''}</a>`).join('');
  const body = { today: todayTab, budget: budgetTab, tracking: trackingTab, funnel: funnelTab, creatives: creativesTab, coaching: coachingTab, upload: uploadTab }[r.tab](s);
  return `<div class="page">
    <div class="site-head">
      <div>
        <h1>${esc(s.buyer.name)}</h1>
        <p class="site-meta">${flow(siteLine(s), `<a href="${esc(withLang(`doc/${s.buyer.id}`))}">${Tx('Brief as one document')}</a>`)}</p>
        <div class="site-stage">${track(st)}
          <p class="stage-name">${Tx('Stage {stage}: {name}', { stage: st.stage, name: st.name })}</p>
          <p class="focus">${esc(st.focus)}</p></div>
      </div>
      <dl class="facts">
        <div><dt>${Tx('Tracking')}</dt><dd>${healthState(h)}</dd></div>
        <div><dt>${Tx('Budget a day')}</dt><dd>${Hx('{amount} planned', { amount: `<span class="big num">${money(t.proposed, 0)}</span>` })}<span class="sub">${isNum(t.cap)
          ? Tx('cap {cap}, set now {current}', { cap: money(t.cap, 0), current: money(t.current, 0) })
          : Tx('no cap set, set now {current}', { current: money(t.current, 0) })}</span></dd></div>
        <div><dt>${Tx('ROAS, 7 days')}</dt><dd><span class="big num">${ratio(w.roas)}</span><span class="sub">${s.econ.margin_assumed
          ? Tx('breakeven {value} (margin assumed)', { value: ratio(s.econ.be_roas) })
          : Tx('breakeven {value}', { value: ratio(s.econ.be_roas) })}</span></dd></div>
      </dl>
    </div>
    <nav class="tabs" aria-label="${esc(s.buyer.name)}">${tabLinks}</nav>
    ${body}
  </div>`;
}

/* ---------- Today ---------- */
/* What an action is about ("Ad set: name") and how sure the analysis is. Level and confidence are codes from the server. */
const whereText = r => r.level === 'adset' ? Tx('Ad set: {name}', { name: r.entity_name })
  : r.level === 'campaign' ? Tx('Campaign: {name}', { name: r.entity_name })
  : r.level === 'ad' ? Tx('Ad: {name}', { name: r.entity_name })
  : Tx('{label}: {text}', { label: cap1(r.level), text: r.entity_name });
const confidenceText = c => c === 'high' ? Tx('High confidence') : c === 'medium' ? Tx('Medium confidence') : c === 'low' ? Tx('Low confidence')
  : Tx('{level} confidence', { level: cap1(c) });

function actionItem(s, r) {
  const k = recKey(s, r), d = decided(r), open = ui.expanded.has(k), rejecting = ui.rejecting === k;
  const change = isNum(r.current_budget) && isNum(r.proposed_budget) && r.current_budget !== r.proposed_budget
    ? `<span class="change">${Tx('{from} → {to} a day', { from: money(r.current_budget, 0), to: money(r.proposed_budget, 0) })}</span>` : '';
  const where = r.level && r.level !== 'account' && r.entity_name ? `<span>${whereText(r)}</span>` : '';
  const gone = r.live === false;
  return `<li class="action${d ? (r.status === 'rejected' ? ' is-rejected' : ' is-done') : ''}" data-note="${Tx('Action: {title}', { title: r.title })}">
    <div class="action-head">
      <button class="action-toggle" type="button" data-act="toggle" data-id="${esc(k)}" data-fid="tog-${esc(k)}" aria-expanded="${open}" aria-controls="body-${esc(k)}">
        ${icon('chevron')}<span><span class="action-title">${esc(r.title)}</span>
        <span class="action-meta"><span class="chip">${esc(areaRule(r.rule))}</span>${change}${where}<span>${confidenceText(r.confidence)}</span></span></span>
      </button>
      ${d || gone ? '' : `<div class="action-buttons">
        <button class="btn" type="button" data-act="done" data-id="${esc(k)}">${icon('check')}${Txc('button', 'Done')}</button>
        <button class="btn" type="button" data-act="reject-open" data-id="${esc(k)}" data-fid="rej-${esc(k)}" aria-expanded="${rejecting}">${Tx('Not doing')}</button></div>`}
    </div>
    ${gone ? `<p class="outcome">${Tx('A newer analysis replaced this recommendation. It can no longer be answered.')}</p>` : ''}
    ${d ? `<p class="outcome">${flow(r.status === 'rejected' ? Tx('Not doing: “{reason}”', { reason: r.decision_note }) : `${icon('check')} ${Tx('Done {date}.', { date: day(r.decided_at) })}`,
        `<button class="link-btn" type="button" data-act="undo" data-id="${esc(k)}" data-fid="undo-${esc(k)}">${r.status === 'rejected' ? Tx('Reopen') : Tx('Undo')}</button>`)}</p>` : ''}
    ${rejecting ? `<form class="reject-form" data-form="reject" data-id="${esc(k)}" novalidate>
        <label for="why-${esc(k)}">${Tx('Why not?')}</label>
        <textarea id="why-${esc(k)}" name="reason" autocomplete="off" rows="2" maxlength="400" placeholder="${Tx('One line, kept with the recommendation and looked at again in 7 days…')}"></textarea>
        <p class="field-error" role="alert" hidden>${Tx('Give the reason first: in 7 days the outcome is compared with it.')}</p>
        <div class="row-end"><button class="btn" type="button" data-act="reject-cancel" data-id="${esc(k)}">${Tx('Cancel')}</button><button class="btn primary" type="submit">${Tx('Record reason')}</button></div>
      </form>` : ''}
    <div class="action-body" id="body-${esc(k)}"${open ? '' : ' hidden'}>
      <dl class="wdl">
        <dt>${Tx('Why')}</dt><dd>${esc(r.why)}</dd>
        <dt>${Tx('Do')}</dt><dd>${esc(r.how)}</dd>
        <dt>${Tx('Learn')}</dt><dd class="learn"><strong>${esc(r.rule_name)}</strong>${esc(r.learn)}</dd>
      </dl>
    </div>
  </li>`;
}

function todayTab(s) {
  const recs = buyerRecs(s), owner = ownerRecs(s);
  if (!ui.seen.has(s.buyer.id)) {
    ui.seen.add(s.buyer.id);
    const first = recs.find(r => r.priority === 1 && !decided(r)) || recs.find(r => !decided(r));
    if (first) ui.expanded.add(recKey(s, first));
  }
  const handled = recs.filter(decided).length;
  const groups = [[1, Tx('Do today')], [2, Tx('This week')], [3, Tx('When there is time')]].map(([p, title]) => {
    const list = recs.filter(r => r.priority === p);
    if (!list.length) return '';
    const left = list.filter(r => !decided(r)).length;
    return `<h2 class="group-title">${title} <span class="muted">${left ? Tx('{count} open', { count: left }) : Tx('all handled')}</span></h2>
      <ul class="panel actions">${list.map(r => actionItem(s, r)).join('')}</ul>`;
  }).join('');
  const notices = [];
  if (LANG === 'zh' && s.peptides && s.peptides.checkout_breaker && s.peptides.checkout_breaker.active) {
    const cb = s.peptides.checkout_breaker;
    notices.push(`<p class="notice fail">${icon('alert')}<span><strong>🚨 收银台通道异常熔断预警：</strong>发起结账正常（7日 IC=${num(cb.ic)}），但实付暴跌（WooCommerce 卡 Pending=${num(cb.pending)} 笔 / 失败总计=${num(cb.failed)} 笔），高度疑似三四手外部收单通道掉单、风控拦截或异步 Webhook 延迟！已自动冻结相关优质广告组的关停建议，请立即联系通道商排查并启动 WhatsApp 弃单催付！</span></p>`);
  }
  if (s.tracking.health === 'fail') notices.push(`<p class="notice fail">${icon('fail')}<span>${flow(`<strong>${Tx('The pixel and the store disagree.')}</strong>`,
    Tx('Budgets are held and no ad is judged until the checks pass.'), `<a href="#/site/${esc(s.buyer.id)}/tracking">${Tx('Open the tracking checks')}</a>`)}</span></p>`);
  if (s.stale_days) notices.push(`<p class="notice">${icon('clock')}<span>${flow(Txn('The newest ad data is {n} day old.', 'The newest ad data is {n} days old.', s.stale_days),
    `<a href="#/site/${esc(s.buyer.id)}/upload">${Tx("Upload today's export")}</a>`)}</span></p>`);
  const gaps = s.gaps.filter(g => !isGap(g, 'margin', /margin/i));
  if (gaps.length) notices.push(`<p class="notice">${icon('alert')}<span>${flow(
    ...gaps.map(g => flow(`<strong>${Tx('{label}:', { label: g.what })}</strong>`, esc(g.detail)) + Tx('.')),
    `<a href="#/site/${esc(s.buyer.id)}/upload">${Tx('Go to upload')}</a>`)}</span></p>`);

  const W = s.windows, rows = [
    [Tx('Spend'), 'spend', v => money(v), 0], [Tx('Purchases'), 'purchases', v => num(v), 1], [Tx('Cost per purchase'), 'cpa', v => money(v), -1],
    [Tx('ROAS'), 'roas', ratio, 1], [Tx('Store orders'), 'store_orders', v => num(v), 1], [Tx('Blended ROAS'), 'blended_roas', ratio, 1],
    ...(LANG === 'zh' ? [['真实净利 POAS', 'poas', ratio, 1], ['B2B大单 ($600+)', 'vip_orders', v => num(v), 1], ['卡Pending催付单', 'pending_orders', v => num(v), -1]] : []),
    [Tx('Click rate'), 'ctr', v => pct(v, 2), 1], [Tx('Landing rate'), 'lpv_rate', v => pct(v, 0), 1], [Tx('Buy per click'), 'cvr', v => pct(v, 2), 1]];
  const board = rows.map(([label, k, f, dir]) => {
    const a = W.d7[k], b = W.p7[k];
    let delta = '–';
    if (isNum(a) && isNum(b) && b) {
      const x = (a - b) / b, cls = !dir || Math.abs(x) < 0.05 ? '' : (x * dir > 0 ? 'delta-good' : 'delta-bad');
      delta = `<span class="${cls}">${x >= 0 ? '+' : '−'}${Math.abs(Math.round(x * 100))}%</span>`;
    }
    return `<tr><th scope="row">${label}</th><td class="n">${f(W.d1[k])}</td><td class="n opt">${f(W.d3[k])}</td><td class="n">${f(a)}</td><td class="n">${f(b)}</td><td class="n">${delta}</td></tr>`;
  }).join('');
  const e = s.econ, roas = { breakeven: ratio(e.be_roas), margin: pct(e.margin, 0), target: ratio(e.target_roas) };

  return `<div class="cols">
    <div>
      ${notices.join('')}
      <p class="progress"><strong>${Txn('{n} action', '{n} actions', recs.length)}</strong><span>${Tx('{handled} handled, {open} open', { handled, open: recs.length - handled })}</span></p>
      ${groups || `<div class="panel empty"><strong>${Tx('Nothing to change today.')}</strong>${Tx('Leaving a working account alone is a decision too: every edit restarts learning.')}</div>`}
      ${owner.length ? `<h2 class="group-title">${Tx('Waiting for the owner')} <span class="muted">${Tx('{count} open', { count: owner.filter(r => !decided(r)).length })}</span></h2>
        <ul class="panel">${owner.map(r => `<li class="decision"><h3>${esc(r.title)}</h3><p>${esc(r.why)}</p>${
          decided(r) ? `<p class="saved">${icon('check')} ${decidedText(r)}</p>` : ''}</li>`).join('')}
        ${isBuyer() ? '' : `<li class="decision"><a href="#/team">${Tx('Decide these on the Team page')}</a></li>`}</ul>` : ''}
      ${s.analyst_html ? `<h2 class="group-title">${Tx('Analyst notes')}</h2><div class="panel panel-pad prose" data-note="${Tx('Analyst notes')}">${s.analyst_html}</div>` : ''}
      ${aiCopilotBox(s.buyer.id, `🤖 AI 首席操盘参谋 · ${s.buyer.name}`)}
    </div>
    <div class="side">
      <h2>${Tx('Scoreboard')}</h2>
      <div class="panel"><div class="scroll-x"><table class="tbl tight">
        <thead><tr><th><span class="vh">${Tx('Measure')}</span></th><th class="n">${Tx('Yesterday')}</th><th class="n opt">${Tx('3 days')}</th><th class="n">${Tx('7 days')}</th><th class="n">${Tx('Prev. 7')}</th><th class="n">${Txc('column', 'Change')}</th></tr></thead>
        <tbody>${board}</tbody></table></div>
        <p class="refline">${flow(e.margin_assumed
            ? Hx('Breakeven ROAS {breakeven} at a {margin} margin {assumed}, target {target}.', { ...roas, assumed: `<span class="chip warn">${Tx('assumed')}</span>` })
            : Tx('Breakeven ROAS {breakeven} at a {margin} margin, target {target}.', roas),
          Tx('Breakeven cost per purchase {breakeven}, target {target}.', { breakeven: money(e.be_cpa), target: money(e.target_cpa) }),
          Tx('Average order {amount}.', { amount: money(e.aov) }),
          Tx("Purchases and ROAS are Meta's figures; blended ROAS is all store revenue over ad spend."))}</p>
      </div>
      <h2>${Tx('Last {days} days', { days: s.series.length })}</h2>
      <div class="panel">${barChart(s)}${cpaChart(s)}</div>
    </div>
  </div>`;
}

function barChart(s) {
  const data = s.series, n = data.length, max = Math.max(1, ...data.map(d => d.purchases || 0)), W = n * 20, H = 76;
  const bars = data.map((d, i) => {
    const v = d.purchases || 0, h = v ? Math.max(3, v / max * (H - 6)) : 2;
    return `<rect class="bar${v ? '' : ' zero'}" x="${i * 20 + 3}" y="${H - h}" width="14" height="${h}" rx="1.5"><title>${
      Txn('{date}: {n} purchase, {spend} spent', '{date}: {n} purchases, {spend} spent', v, { date: day(d.date), spend: money(d.spend) })}</title></rect>`;
  }).join('');
  const total = data.reduce((a, d) => a + (d.purchases || 0), 0);
  return `<figure class="chart"><figcaption>${Tx('Purchases per day')}<span>${Tx('{total} in {days} days, {best} on the best day', { total: num(total), days: n, best: num(max) })}</span></figcaption>
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${Tx('Purchases per day over {days} days, {total} in total', { days: n, total })}">${bars}</svg>
    <div class="chart-axis"><span>${day(data[0].date)}</span><span>${day(data[n - 1].date)}</span></div></figure>`;
}

function cpaChart(s) {
  const data = s.series, n = data.length, be = s.econ.be_cpa, W = n * 20, H = 76;
  const cpa = data.map(d => d.purchases ? d.spend / d.purchases : null);
  const max = Math.max(be || 0, ...cpa.filter(isNum)) * 1.12 || 1;
  const y = v => H - 4 - (v / max) * (H - 10), x = i => i * 20 + 10;
  let path = '', pen = false;
  cpa.forEach((v, i) => { if (isNum(v)) { path += `${pen ? 'L' : 'M'}${x(i)} ${y(v).toFixed(1)}`; pen = true; } else pen = false; });
  const hits = data.map((d, i) => `<rect x="${i * 20}" y="0" width="20" height="${H}" fill="transparent"><title>${isNum(cpa[i])
    ? Tx('{date}: {cost} per purchase', { date: day(d.date), cost: money(cpa[i]) }) : Tx('{date}: no purchase', { date: day(d.date) })}</title></rect>`).join('');
  const dots = cpa.map((v, i) => isNum(v) ? `<rect class="dot${be && v > be ? ' over' : ''}" x="${x(i) - 1.5}" y="${(y(v) - 2.5).toFixed(1)}" width="3" height="5" rx="1"/>` : '').join('');
  const none = cpa.filter(v => !isNum(v)).length;
  return `<figure class="chart"><figcaption>${Tx('Cost per purchase')}<span>${none
      ? Txn('dashed: breakeven {cost}, {n} day without a sale', 'dashed: breakeven {cost}, {n} days without a sale', none, { cost: money(be) })
      : Tx('dashed: breakeven {cost}', { cost: money(be) })}</span></figcaption>
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${Tx('Cost per purchase per day against the breakeven of {cost}', { cost: money(be) })}">
      ${be ? `<line class="ref" x1="0" x2="${W}" y1="${y(be).toFixed(1)}" y2="${y(be).toFixed(1)}"/>` : ''}<path class="line" d="${path}"/>${dots}${hits}</svg>
    <div class="chart-axis"><span>${day(data[0].date)}</span><span>${day(data[n - 1].date)}</span></div></figure>`;
}

/* ---------- Budget plan ---------- */
/* What the plan does with a line: [label, colour, icon]. A code the pages do not know is shown as it comes. */
const rowAction = action => ({ scale: [Tx('Raise'), 'brand', 'up'], cut: [Tx('Lower'), 'warn', 'down'], pause: [Tx('Pause'), 'fail', 'pause'],
  hold: [Tx('Hold'), '', 'hold'], keep: [Tx('Keep'), '', 'hold'], merge: [Tx('Merge'), '', 'merge'] })[action] || [esc(cap1(action)), '', 'hold'];
/* How a campaign's budget is planned: [name, explanation]. */
const planMode = mode => ({
  normal: [Tx('Each ad set on its own evidence'), ''],
  consolidate: [Tx('Concentrate the budget'), Tx('The budget is spread over more ad sets than it can feed, so none of them collects enough purchases to learn. The plan concentrates it instead of pausing ad sets one at a time.')],
  upstream: [Tx('Fix what comes before the ads'), Tx('Everything is losing at once, which points to the page, the offer or the tracking rather than to any one ad set. Budgets are held while that is fixed.')],
})[mode];
/* Where an ad set is in Meta's learning phase. The server sends a code; anything else is shown as it comes. */
const learningText = state => ({ learning: Txc('ad set', 'Learning'), learning_limited: Tx('Learning limited'), 'out of learning': Tx('Out of learning'),
  'learning (inferred)': Tx('Learning (inferred)'), 'out of learning (inferred)': Tx('Out of learning (inferred)') })[state]
  || esc(cap1(String(state).replace(/_/g, ' ')));

function evidence(row) {
  if (!isNum(row.p_target) && !isNum(row.p_be)) return `<span class="muted">${Tx('Not enough data')}</span>`;
  const t = row.p_target, b = row.p_be;
  return `<div class="evidence">
    <div class="meter"><i class="${t >= 0.8 ? 'good' : ''}" style="width:${Math.round((t || 0) * 100)}%"></i><b style="left:80%"></b></div><span>${Tx('{chance} beats target', { chance: pct(t, 0) })}</span>
    <div class="meter"><i class="${!isNum(b) ? '' : b <= 0.05 ? 'bad' : b <= 0.2 ? 'poor' : ''}" style="width:${Math.max(2, Math.round((b || 0) * 100))}%"></i><b style="left:5%"></b><b style="left:20%"></b></div><span>${Tx('{chance} breaks even', { chance: pct(b, 0) })}</span>
  </div>`;
}

function budgetTab(s) {
  const camps = s.plan.campaigns.map(c => {
    const scale = Math.max(c.cap || 0, c.current_total || 0, c.proposed_total || 0) * 1.06 || 1, over = isNum(c.cap) && c.current_total > c.cap;
    const [modeName, modeText] = planMode(c.mode) || planMode('normal');
    const rows = c.rows.map(row => {
      const [label, cls, ic] = rowAction(row.action);
      const budget = !isNum(row.current) ? `<span class="muted">${Tx('set at campaign level')}</span>`
        : row.proposed !== row.current ? `<span class="plan-change"><span class="was">${money(row.current, 0)}</span> → ${money(row.proposed, 0)}</span>`
        : `<span class="plan-change">${money(row.current, 0)}</span><span class="sub">${Tx('no change')}</span>`;
      return `<tr class="pair" data-note="${Tx('Budget line: {name}', { name: row.name })}">
          <th scope="row">${row.level === 'campaign' ? Tx('Campaign budget') : `<span translate="no">${esc(row.name)}</span>`}${row.learning ? `<span class="sub">${learningText(row.learning)}</span>` : ''}</th>
          <td class="n">${money(row.spend7)}</td><td class="n">${num(row.purchases7)}</td><td class="n">${money(row.cpa7)}</td><td class="n">${ratio(row.roas7)}</td>
          <td>${evidence(row)}</td><td class="n">${budget}</td>
          <td><span class="chip ${cls}">${icon(ic)}${label}</span></td></tr>
        <tr class="why"><td colspan="8">${esc(cap1(row.reason || ''))}</td></tr>`;
    }).join('');
    return `<section class="panel" style="margin-bottom:20px" aria-label="${esc(c.name)}">
      <div class="camp-head"><h2 translate="no">${esc(c.name)}</h2>
        <span class="chips"><span class="chip">${c.type === 'cbo' ? Tx('Campaign budget') : Tx('Budgets per ad set')}</span><span class="chip${c.mode === 'normal' ? '' : ' warn'}">${modeName}</span>${
          c.lifetime ? `<span class="chip">${Tx('Lifetime budget: never raised')}</span>` : ''}</span></div>
      ${modeText ? `<p class="camp-note">${modeText}</p>` : ''}
      <div class="capbar-wrap">
        ${isNum(c.cap) ? `<div class="capbar" role="img" aria-label="${Tx('Plan {plan} a day, cap {cap}, set now {current}', { plan: money(c.proposed_total, 0), cap: money(c.cap, 0), current: money(c.current_total, 0) })}">
            <span class="plan" style="width:${(c.proposed_total / scale * 100).toFixed(1)}%"></span>
            <span class="mark" style="left:${(c.cap / scale * 100).toFixed(1)}%"></span>
            <span class="mark now${over ? ' over' : ''}" style="left:${(c.current_total / scale * 100).toFixed(1)}%"></span></div>
          <p class="cap-legend"><span><i></i>${Hx('Plan {amount} a day', { amount: `<strong>${money(c.proposed_total, 0)}</strong>` })}</span><span><i class="cap"></i>${Hx('Cap {amount}', { amount: `<strong>${money(c.cap, 0)}</strong>` })}</span>
            <span><i class="now${over ? ' over' : ''}"></i>${Hx('Set now {amount}', { amount: `<strong>${money(c.current_total, 0)}</strong>` })}${over ? ` <span class="chip fail">${Tx('{amount} over the cap', { amount: money(c.current_total - c.cap, 0) })}</span>` : ''}</span>
            <span class="muted">${Tx('Spent yesterday {amount}', { amount: money(c.spend_yesterday) })}</span></p>`
        : `<p class="notice">${icon('alert')}<span>${Tx('No cap is set for this campaign, so it is never given a raise. The owner sets caps.')}</span></p>`}
      </div>
      <div class="scroll-x"><table class="tbl">
        <thead><tr><th>${Tx('Ad set')}</th><th class="n">${Tx('Spend, 7 d')}</th><th class="n">${Tx('Purchases')}</th><th class="n">${Tx('Cost per purchase')}</th><th class="n">${Tx('ROAS')}</th><th>${Tx('Evidence')}</th><th class="n">${Tx('Budget a day')}</th><th>${Tx('Plan')}</th></tr></thead>
        <tbody>${rows}</tbody></table></div>
    </section>`;
  }).join('');
  return `${camps || `<div class="panel empty"><strong>${Tx('No campaign with spend in the last 7 days.')}</strong>${Tx('The plan appears once the Meta export contains active ad sets.')}</div>`}
    <p class="hint muted" style="max-width:88ch">${Tx('Evidence is two chances, worked out from spend and purchases so far. A raise needs at least 80% that the true cost per purchase beats target. A budget is lowered when the chance of even breaking even falls to 20%, and stopped at 5%. The ticks on the bars mark those lines. Nothing is changed in the 3 days after an edit. The plan is a proposal: changes are made by a person in Ads Manager.')}</p>`;
}

/* ---------- Tracking ---------- */
function trackingTab(s) {
  const st = s.stage, f = st.facts, t = s.plan.totals;
  const checks = s.tracking.checks.map(c => `<li data-note="${Tx('Tracking check {rule}', { rule: c.rule })}">
    <div>${healthState(c.level)}<span class="sub">${esc(c.rule)}</span></div>
    <div><h3>${esc(c.title)}</h3><p>${esc(c.detail)}</p>${c.fix ? `<p class="fix">${flow(`<strong>${Tx('Fix:')}</strong>`, esc(c.fix))}</p>` : ''}</div></li>`).join('');
  return `<div class="cols">
    <div><h2 style="margin-bottom:8px">${Tx('Does the pixel agree with the store?')}</h2>
      <ul class="panel checks">${checks}</ul></div>
    <div class="side">
      <h2>${Tx('Between this site and stage {stage}', { stage: Math.min(5, st.stage + 1) })}</h2>
      <div class="panel panel-pad">${st.blockers.length ? `<ul class="bullets">${st.blockers.map(b => `<li>${esc(b)}</li>`).join('')}</ul>` : `<p>${Tx('Nothing. Keep it steady.')}</p>`}</div>
      <h2>${Tx('Signal')}</h2>
      <div class="panel panel-pad"><dl class="kv">
        <div><dt>${Tx('Purchases, last 7 days')}</dt><dd>${Tx('{purchases} of about 50', { purchases: num(f.p7) })}</dd></div>
        <div><dt>${Tx('Days with a sale')}</dt><dd>${Tx('{days7} of 7 and {days14} of 14', { days7: num(f.sale_days7), days14: num(f.sale_days14) })}</dd></div>
        <div><dt>${Tx('Day-to-day swing (1× is plain luck)')}</dt><dd>${isNum(f.volatility) ? fmt(f.volatility, 1) + '×' : '–'}</dd></div>
        <div><dt>${Tx('History')}</dt><dd>${Txn('{n} day, {purchases} purchases', '{n} days, {purchases} purchases', f.days_of_data || 0, { purchases: num(f.lifetime_purchases) })}</dd></div>
        <div><dt>${Tx('One ad set needs, to reach 50 a week')}</dt><dd>${Tx('{amount} a day', { amount: money(f.daily_budget_to_exit_learning, 0) })}</dd></div>
        <div><dt>${Tx('Cap, all campaigns')}</dt><dd>${isNum(t.cap) ? Tx('{amount} a day', { amount: money(t.cap, 0) }) : Tx('not set')}</dd></div>
      </dl></div>
    </div>
  </div>`;
}

/* ---------- Funnel ---------- */
function funnelTab(s) {
  const fn = s.funnel, weak = (fn.recs.find(r => r.rule === 'F1') || { evidence: {} }).evidence.step;
  const steps = fn.table.map(x => {
    const max = Math.max(x.now || 0, x.prev || 0, x.peer || 0) * 1.12 || 1, w = v => (Math.max(0, v || 0) / max * 100).toFixed(1);
    const d = x.key === 'ctr' ? 2 : 1;
    return `<div class="funnel-step${x.key === weak ? ' weak' : ''}" data-note="${Tx('Funnel step: {step}', { step: x.label })}">
      <h3>${esc(x.label)}${x.key === weak ? ` <span class="chip warn">${icon('alert')}${Tx('weakest step')}</span>` : ''}</h3>
      <div class="fbar" role="img" aria-label="${Tx('{now} now, {before} the week before, {others} on the other sites', { now: pct(x.now, d), before: pct(x.prev, d), others: pct(x.peer, d) })}">
        <i style="width:${w(x.now)}%"></i>${isNum(x.prev) ? `<b class="prev" style="left:${w(x.prev)}%"></b>` : ''}${isNum(x.peer) ? `<b style="left:${w(x.peer)}%"></b>` : ''}</div>
      <div class="fvals"><strong>${pct(x.now, d)}</strong><span>${Tx('before {rate}', { rate: pct(x.prev, d) })}</span><span>${Tx('others {rate}', { rate: pct(x.peer, d) })}</span></div>
    </div>`;
  }).join('');
  const o = fn.orders7 || {};
  const table = (rows, first) => `<div class="scroll-x"><table class="tbl"><thead><tr><th>${first}</th><th class="n">${Tx('Sessions')}</th><th class="n">${Tx('Left at once')}</th><th class="n">${Tx('Time on page')}</th><th class="n">${Tx('Add to cart')}</th><th class="n">${Tx('Buy')}</th></tr></thead>
    <tbody>${rows.map(p => `<tr><th scope="row">${esc(p.key)}</th><td class="n">${num(p.sessions)}</td><td class="n">${pct(p.bounce, 0)}</td><td class="n">${isNum(p.avg_sec) ? Tx('{seconds} s', { seconds: Math.round(p.avg_sec) }) : '–'}</td><td class="n">${pct(p.atc_rate, 1)}</td><td class="n">${pct(p.cvr, 2)}</td></tr>`).join('')}</tbody></table></div>`;
  return `<div class="cols">
    <div><h2 style="margin-bottom:4px">${Tx('From click to purchase, last 7 days')}</h2>
      <p class="hint muted" style="margin-bottom:12px">${Tx("Bar: this week. Dotted tick: this site the week before. Solid tick: the other sites' middle value.")}</p>
      <div class="panel">${steps}</div>
      <h2 style="margin:24px 0 8px">${Tx('Landing pages, paid traffic')}</h2>
      ${fn.pages && fn.pages.length ? `<div class="panel">${table(fn.pages, Tx('Page'))}</div>
        <h2 style="margin:24px 0 8px">${Tx('Devices')}</h2><div class="panel">${table(fn.devices || [], Tx('Device'))}</div>`
      : `<div class="panel empty"><strong>${Tx('No site behaviour export yet.')}</strong>${flow(Tx('With the weekly landing-page export, this shows which page loses visitors and whether phones convert.'),
          `<a href="#/site/${esc(s.buyer.id)}/upload">${Tx('Upload it')}</a>`)}</div>`}
    </div>
    <div class="side"><h2>${Tx('Store orders, last 7 days')}</h2>
      <div class="panel panel-pad"><dl class="kv">
        <div><dt>${Tx('Checkout attempts')}</dt><dd>${num(o.attempts)}</dd></div>
        <div><dt>${Tx('Paid orders')}</dt><dd>${num(o.paid)}</dd></div>
        <div><dt>${Tx('Failed, pending or cancelled')}</dt><dd>${Tx('{count} ({share})', { count: num(o.failed), share: pct(o.fail_rate, 0) })}${o.fail_rate > 0.2 ? ` <span class="chip fail">${Tx('high')}</span>` : ''}</dd></div>
        <div><dt>${Tx('Average order')}</dt><dd>${money(o.aov)}</dd></div>
        <div><dt>${Tx('Refunded')}</dt><dd>${Tx('{share} of revenue', { share: pct(o.refund_rate, 1) })}</dd></div>
        <div><dt>${Tx('Orders traced to a Meta ad')}</dt><dd>${Tx('{count} of {total}', { count: num(o.meta_with_ad), total: num(o.paid) })}</dd></div>
      </dl></div>
      <p class="hint muted" style="margin-top:10px">${Tx('CPM {now} now, {before} the week before, {others} on the other sites.', { now: money(fn.cpm_now), before: money(fn.cpm_prev), others: money(fn.cpm_peer) })}</p>
    </div>
  </div>`;
}

/* ---------- Creatives ---------- */
const VERDICT = { winner: 'brand', gem: 'brand', clickbait: 'warn', dud: 'fail', average: '', early: '' };
function creativesTab(s) {
  const c = s.creative, classes = [...new Map(c.board.map(a => [a.class, a.label])).entries()];
  if (ui.verdict !== 'all' && !classes.some(([k]) => k === ui.verdict)) ui.verdict = 'all';
  const list = c.board.filter(a => ui.verdict === 'all' || a.class === ui.verdict);
  const rows = list.map(a => {
    const tags = [a.tags && a.tags.angle, a.tags && a.tags.format, a.tags && a.tags.hook].filter(Boolean).join(tx(', '));
    const risky = a.lint && a.lint.length;
    return `<tr${risky ? ' class="pair"' : ''} data-note="${Tx('Ad: {name}', { name: a.name })}">
      <th scope="row"><span class="ad-name" translate="no">${esc(a.name)}</span><span class="sub">${esc(tags || tx('name does not follow the convention'))}</span>
        ${a.fatigue ? `<span class="chip warn" style="margin-top:6px">${icon('down')}${Tx('fading: click rate {change} in 3 days', { change: `−${Math.round(a.fatigue.drop * 100)}%` })}</span>` : ''}</th>
      <td>${esc(a.adset)}</td><td class="n">${Tx('{days} d', { days: num(a.age_days) })}</td><td class="n">${money(a.spend7)}</td><td class="n">${pct(a.ctr, 2)}</td><td class="n">${pct(a.cvr, 2)}</td>
      <td class="n">${num(a.purchases7)}</td><td class="n">${money(a.cpa7)}</td><td class="n">${ratio(a.roas7)}</td>
      <td><span class="chip ${VERDICT[a.class] || ''}">${esc(a.label)}</span></td></tr>
      ${risky ? `<tr class="why"><td colspan="10"><p class="risk-title">${icon('alert')}${Tx("Wording in this ad's copy that risks rejection")}</p>
        <div class="risks">${a.lint.map(l => `<div class="risk"><p>${flow(`<em>${Tx('“{words}”', { words: l.match })}</em>`, esc(l.why))}</p><p>${esc(l.suggest)}</p></div>`).join('')}</div></td></tr>` : ''}`;
  }).join('');
  return `${c.missing_files && c.missing_files.length ? `<p class="notice">${icon('alert')}<span>${flow(`<strong>${Tx('No creative file for:')}</strong>`,
      c.missing_files.map(esc).join(Tx(', ')) + Tx('.'), Tx('Without the file only the numbers can be judged.'),
      `<a href="#/site/${esc(s.buyer.id)}/upload">${Tx('Upload it')}</a>`)}</span></p>` : ''}
    <div class="panel">
      <div class="toolbar"><div class="seg-control" role="group" aria-label="${Tx('Show ads')}">
        <button type="button" data-act="verdict" data-id="all" data-fid="v-all" aria-pressed="${ui.verdict === 'all'}">${Tx('All {count}', { count: c.board.length })}</button>
        ${classes.map(([k, label]) => `<button type="button" data-act="verdict" data-id="${esc(k)}" data-fid="v-${esc(k)}" aria-pressed="${ui.verdict === k}">${Tx('{verdict} {count}', { verdict: label, count: c.board.filter(a => a.class === k).length })}</button>`).join('')}</div>
        <span class="muted">${Txn('Middle of this account: click rate {ctr}, purchases per click {cvr}; {n} new ad in 7 days',
          'Middle of this account: click rate {ctr}, purchases per click {cvr}; {n} new ads in 7 days', c.new_ads_7d || 0, { ctr: pct(c.median_ctr, 2), cvr: pct(c.median_cvr, 2) })}</span></div>
      ${list.length ? `<div class="scroll-x"><table class="tbl">
        <thead><tr><th>${Tx('Ad')}</th><th>${Tx('Ad set')}</th><th class="n">${Tx('Age')}</th><th class="n">${Tx('Spend, 7 d')}</th><th class="n">${Tx('Click rate')}</th><th class="n">${Tx('Purchases per click')}</th><th class="n">${Tx('Purchases')}</th><th class="n">${Tx('Cost per purchase')}</th><th class="n">${Tx('ROAS')}</th><th>${Tx('Verdict')}</th></tr></thead>
        <tbody>${rows}</tbody></table></div>`
      : `<div class="empty"><strong>${Tx('No ads to show.')}</strong>${Tx('Ads appear here once the Meta export contains ads with spend in the last 7 days.')}</div>`}
    </div>`;
}

/* ---------- Coaching ---------- */
function coachingTab(s) {
  const c = s.scorecard, yes = v => v ? Tx('Yes') : Tx('No');
  const q = LANG === 'zh' && s.peptides && s.peptides.buyer_question ? s.peptides.buyer_question : null;
  return `<div class="cols">
    <div><div class="panel">
        <div class="focus-card"><h2>${c.focus_area ? Tx("This week's focus: {area}", { area: c.focus_area }) : Tx("This week's focus: steady work")}</h2><p>${esc(c.focus)}</p></div>
        <div class="panel-pad"><h3 style="margin-bottom:4px">${Tx('Habits, not luck')}</h3><dl class="kv">
          <div><dt>${Tx('Days of data in the last 7')}</dt><dd>${num(c.data_days)}/${num(c.data_days_expected)}</dd></div>
          <div><dt>${Tx('Ad names follow the convention')}</dt><dd>${pct(c.naming_ok, 0)}</dd></div>
          <div><dt>${Tx('Ads without a creative file')}</dt><dd>${num(c.missing_files)}</dd></div>
          <div><dt>${Tx('Orders traceable to ads')}</dt><dd>${yes(c.utm_ok)}</dd></div>
          <div><dt>${Tx('Significant edits in 7 days')}</dt><dd>${Tx('{edits} ({learning} on ad sets still learning)', { edits: num(c.significant_edits_7d), learning: num(c.edits_while_learning_7d) })}</dd></div>
          <div><dt>${Tx('New ads launched in 7 days')}</dt><dd>${num(c.new_ads_7d)}</dd></div>
          <div><dt>${Tx('Recommendations answered, 14 days')}</dt><dd>${Tx('{count} of {total}', { count: num(c.recs_answered_14d), total: num(c.recs_14d) })}</dd></div>
        </dl></div></div>
      ${q ? `<div class="panel panel-pad" style="margin-top:16px">
        <h3>🎯 今日多肽盘感实战思考题（先独立作答再展开核对）</h3>
        <p style="margin:8px 0 12px;line-height:1.65">${esc(q.scenario)}</p>
        <details><summary style="cursor:pointer;font-weight:600;color:#1a6a4d">点击展开标准操盘答案与底层逻辑</summary>
          <p class="box" style="margin-top:10px;line-height:1.65">${esc(q.answer)}</p>
        </details>
      </div>` : ''}
    </div>
    <div class="side"><h2>${Tx('Notes from the buyer')}</h2>${notesList(s)}</div>
  </div>`;
}
const notesList = s => s.notes.length
  ? `<ul class="panel">${s.notes.map(n => `<li class="decision"><p class="muted">${n.author && n.author !== s.buyer.id ? Tx('{date}, {author}', { date: day(n.date), author: n.author }) : day(n.date)}</p><p>${esc(n.text)}</p></li>`).join('')}</ul>`
  : `<div class="panel empty"><strong>${Tx('No notes yet.')}</strong>${flow(Tx("Two lines after each change make next week's numbers readable."),
      `<a href="#/site/${esc(s.buyer.id)}/upload">${Tx("Write today's")}</a>`)}</div>`;

/* ---------- Upload ---------- */
/* What a file was, and the words for each kind having been loaded. The server sends the kind as a code. */
const kindName = kind => ({ meta: tx('Meta ads export'), woo: tx('WooCommerce orders'), behavior: tx('Site behaviour export'), creative: tx('Creative file'),
  note: tx('Note'), unknown: tx('File') })[kind];
const kindLoaded = kind => ({ meta: tx('Meta ads export loaded'), woo: tx('WooCommerce orders loaded'), behavior: tx('Site behaviour export loaded'),
  creative: tx('Creative file loaded'), note: tx('Note loaded') })[kind] || tx('File loaded');
/* The result of an earlier upload when the server kept no words for it. */
const statusName = status => ({ ok: tx('Ok'), warn: tx('Warn'), error: tx('Error'), duplicate: tx('Duplicate') })[status] || cap1(status);
function resultText(x) {
  if (x.status === 'pending') return tx('Uploading…');
  const loaded = kindLoaded(x.kind);
  const head = x.status === 'error' ? tx('Not loaded') : x.status === 'duplicate' ? tx('Already on file')
    : x.date_min ? tx('{loaded}, {from} to {to}', { loaded, from: day(x.date_min), to: day(x.date_max) }) : loaded;
  return [x.message ? tx('{label}: {text}', { label: head, text: x.message }) : head, ...(x.warnings || [])].map(sentence)
    .reduce((a, b) => tx('{first} {next}', { first: a, next: b }));
}
const resultState = status => {
  const states = {
    ok: `<span class="state ok">${icon('check')}${Tx('Loaded')}</span>`, warn: `<span class="state warn">${icon('alert')}${Tx('Check')}</span>`,
    error: `<span class="state fail">${icon('fail')}${Tx('Refused')}</span>`, duplicate: `<span class="state ok">${icon('check')}${Tx('On file')}</span>`,
    pending: `<span class="state ok">${icon('clock')}${Tx('Sending')}</span>` };
  return states[status] || states.warn;
};

async function takeFiles(siteId, files) {
  const list = ui.uploads[siteId] = ui.uploads[siteId] || [];
  for (const f of files) {
    const row = { name: f.name, status: 'pending' };
    list.unshift(row); render({ keep: true });
    try {
      const r = await fetch(withLang(`upload?buyer=${encodeURIComponent(siteId)}&name=${encodeURIComponent(f.name)}`), { method: 'POST', body: f });
      let j = null;
      try { j = await r.json(); } catch (e) { /* not JSON */ }
      if (!r.ok || !j) throw new Error((j && j.error) || (r.status === 413 ? tx('the file is too large for this server') : tx('the server answered {status}', { status: r.status })));
      const results = (j.results || []).map(x => ({ ...x, fresh: true }));
      list.splice(list.indexOf(row), 1, ...(results.length ? results : [{ name: f.name, status: 'warn', message: tx('stored, but nothing was reported back'), fresh: true }]));
      toast(results.some(x => x.status === 'error') ? tx('{file} was not loaded', { file: f.name }) : tx('{file} checked', { file: f.name }));
    } catch (e) {
      Object.assign(row, { status: 'error', message: e.message, fresh: true });
      toast(tx('{file} was not loaded', { file: f.name }));
    }
    render({ keep: true });
    list.forEach(x => { x.fresh = false; });
  }
  try { await load(); } catch (e) { /* the list above already says what happened */ }
  render({ keep: true });
}

function uploadTab(s) {
  const results = ui.uploads[s.buyer.id] || [], up = s.upload, gap = (kind, old) => (s.gaps || []).find(g => isGap(g, kind, old));
  const missing = isOk(s) ? s.creative.missing_files.length : 0;
  const daily = (kind, to) => up.today.includes(kind) ? [true, tx('uploaded today')]
    : [false, to ? tx('on file to {date}, not uploaded today', { date: day(to) }) : tx('nothing uploaded yet')];
  const items = [
    [tx('Meta ads export'), tx('ad level, by day, last 7 days'), ...daily('meta', up.ads_to)],
    [tx('WooCommerce orders export'), tx('last 7 days, every status'), ...daily('woo', up.orders_to)],
    [tx('Site behaviour export'), tx('once a week'), !gap('behavior', /behaviour/i) && !!up.behavior_to, up.behavior_to ? tx('on file to {date}', { date: day(up.behavior_to) }) : tx('never uploaded')],
    [tx('New creatives'), tx('only when something new is launched'), !missing, missing ? txn('{n} ad without a file', '{n} ads without a file', missing) : tx('nothing missing')],
  ];
  return `<div class="cols">
    <div>
      <p class="notice ${D.ai && D.ai.vision_gate_enabled ? '' : 'warn'}" style="margin-bottom:12px">
        ${icon('check')}<span><strong>🛡️ 防炸 BM 双重安检门：</strong>本地跨站 <code>pHash &gt; 85%</code> 洗指纹查重 + 热更新敏感词拦截已开启；${
          D.ai && D.ai.vision_gate_enabled
            ? `<strong>OpenAI Vision (${esc(D.ai.model)}) 多模态实时看图安检已激活（全员共享）</strong>。`
            : (isBuyer() ? 'OpenAI Vision 多模态看图待超管配置 API Key 后自动激活。' : '尚未激活 OpenAI Vision 看图，可前往 <a href="#/ai">🤖 AI 引擎配置</a> 填入密钥一键开启。')
        }</span></p>
      <button class="drop" id="drop" type="button" data-act="pick">
        ${icon('upload')}<strong>${Tx("Drop today's files here, or choose them")}</strong>
        <span>${Tx('Exactly as downloaded. File names do not matter; each file is checked at once.')}</span></button>
      <input type="file" id="pick" name="files" multiple hidden>
      <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin:18px 0 8px">
        <h2 style="margin:0">${Tx('Result')}</h2>
        ${(results.length || up.ads_to || up.orders_to) ? `<button class="btn primary" type="button" data-act="run-analyze" ${ui.aiBusy === 'analyze' ? 'disabled' : ''}>${ui.aiBusy === 'analyze' ? '正在计算净利与贝叶斯模型…' : '⚡ 立即运行全站诊断并生成战报'}</button>` : ''}
      </div>
      ${results.length ? `<ul class="panel results" aria-live="polite">${results.map(x => `<li${x.fresh ? ' class="new"' : ''}>${resultState(x.status)}<div><p class="file" translate="no">${esc(x.name)}</p><p>${esc(resultText(x))}</p></div></li>`).join('')}</ul>`
        : `<div class="panel empty"><strong>${Tx('Nothing uploaded in this visit.')}</strong>${Tx('Each file gets one line here: loaded, loaded with something missing, or refused with the fix.')}</div>`}
      ${up.recent.length ? `<h2 style="margin:22px 0 8px">${Tx('Earlier uploads')}</h2>
        <div class="panel scroll-x"><table class="tbl"><thead><tr><th>${Tx('File')}</th><th>${Tx('What it was')}</th><th>${Tx('When')}</th><th>${Tx('Result')}</th></tr></thead>
        <tbody>${up.recent.map(f => `<tr><th scope="row"><span class="ad-name" translate="no">${esc(f.name)}</span></th><td>${esc(kindName(f.kind) || f.kind || '')}</td>
          <td class="nowrap">${day(f.at)}</td><td>${esc(f.message ? cap1(f.message) : statusName(f.status))}</td></tr>`).join('')}</tbody></table></div>` : ''}
    </div>
    <div class="side">
      <h2>${Tx('Expected from this site')}</h2>
      <ul class="panel checks">${items.map(([name, when, ok, status]) => `<li><div>${ok ? `<span class="state ok">${icon('check')}${Txc('state', 'Done')}</span>` : `<span class="state warn">${icon('alert')}${Tx('Due')}</span>`}</div>
        <div><h3>${esc(name)}</h3><p>${Tx('{label}: {text}', { label: when, text: status })}</p></div></li>`).join('')}</ul>
      <p class="hint muted" style="margin-top:10px">${Tx('Uploads are checked at once. The brief is rewritten by the daily run, not by the upload.')}</p>
      ${!isBuyer() ? `<h2 style="margin-top:22px">💰 单站每日预算硬上限 (site_cap)</h2>
      <form class="panel panel-pad" data-form="site-cap" data-id="${esc(s.buyer.id)}" novalidate>
        <label for="cap-val">老板设定的每日最高总预算上限（USD，未设上限前系统绝不建议扩量）</label>
        <input id="cap-val" name="cap" type="number" min="1" step="any" placeholder="例如：500" value="${isOk(s) && isNum(s.plan.totals.cap) ? s.plan.totals.cap : ''}" style="margin-top:6px;max-width:240px">
        <p class="field-error" role="alert" hidden>请输入大于 0 的金额。</p>
        <div class="row-end" style="margin-top:8px"><button class="btn primary" type="submit">保存预算上限</button></div>
      </form>` : ''}
      <h2 style="margin-top:22px">${Tx("Today's note")}</h2>
      <form class="panel panel-pad" data-form="note" data-id="${esc(s.buyer.id)}" novalidate>
        <label for="daynote">${Tx('What did you change in the account, and why?')}</label>
        <textarea id="daynote" name="note" autocomplete="off" rows="3" maxlength="800" style="margin-top:4px" placeholder="${Tx('Paused ad set X after 3 days without a sale. Added two videos to ad set Y…')}">${esc(ui.drafts[s.buyer.id] || '')}</textarea>
        <p class="field-error" role="alert" hidden>${Tx('Write the note first, or leave it for a day with no changes.')}</p>
        <div class="row-end"><button class="btn primary" type="submit">${Tx('Save note')}</button></div>
      </form>
      ${isOk(s) ? '' : `<h2 style="margin-top:22px">${Tx('Notes so far')}</h2>${notesList(s)}`}
    </div>
  </div>`;
}

/* ================= ADD A SITE ================= */
function newSitePage() {
  const d = ui.newSite || (ui.newSite = { name: '', site: '', experience: 'intermediate' }), e = ui.siteError || {};
  const levels = [['novice', Tx('New to Meta ads')], ['intermediate', Tx('Some experience')], ['senior', Tx('Experienced')]];
  /* A message of the pages themselves is kept as a function, so that it follows the language; the server's comes as text. */
  const said = () => (typeof e.message === 'function' ? e.message() : e.message);
  const err = (field, id) => `<p class="field-error" id="${id}" role="alert"${e.field === field ? '' : ' hidden'}>${e.field === field ? esc(said()) : ''}</p>`;
  const bad = field => e.field === field ? ' aria-invalid="true"' : '';
  return `<div class="page">
    <div class="page-head"><h1>${Tx('Add a site')}</h1>
      <p class="lede">${Tx('One store with its own buyer, ad account and pixel.')}</p></div>
    <div class="cols form-cols">
      <form class="panel panel-pad" data-form="site" novalidate>
        <div class="field"><label for="ns-name">${Tx("Buyer's name")}</label>
          <input id="ns-name" name="name" type="text" autocomplete="off" maxlength="40" value="${esc(d.name)}" data-fid="ns-name" data-draft="name" aria-describedby="ns-name-err"${bad('name')}>
          ${err('name', 'ns-name-err')}</div>
        <div class="field"><label for="ns-site">${Tx('Store address')}</label>
          <input id="ns-site" name="site" type="text" inputmode="url" autocapitalize="none" autocorrect="off" spellcheck="false" autocomplete="off" maxlength="253"
            placeholder="${Tx('store.example')}" value="${esc(d.site)}" data-fid="ns-site" data-draft="site" aria-describedby="ns-site-hint ns-site-err"${bad('site')}>
          <p class="field-hint" id="ns-site-hint">${Tx('The domain is enough. A full address pasted from the browser is shortened to it.')}</p>
          ${err('site', 'ns-site-err')}</div>
        <div class="field"><label for="ns-exp">${Tx('Experience with Meta ads')}</label>
          <select id="ns-exp" name="experience" data-draft="experience" aria-describedby="ns-exp-hint">${levels.map(([v, label]) =>
            `<option value="${v}"${d.experience === v ? ' selected' : ''}>${label}</option>`).join('')}</select>
          <p class="field-hint" id="ns-exp-hint">${Tx('For someone new, every action in the brief comes with its lesson.')}</p></div>
        ${err('', 'ns-form-err')}
        <div class="row-end"><a class="btn" href="#/team">${Tx('Cancel')}</a><button class="btn primary" type="submit" data-fid="ns-submit">${Tx('Add site')}</button></div>
      </form>
      <div class="side">
        <h2>${Tx('What happens next')}</h2>
        <ol class="panel steps">
          <li><h3>${Tx('The site joins the list')}</h3><p>${Tx('It opens on its Upload tab until it has been analysed.')}</p></li>
          <li><h3>${Tx('The buyer uploads the first exports')}</h3><p>${Tx('Meta ads and WooCommerce orders, last 7 days, exactly as downloaded.')}</p></li>
          <li><h3>${Tx('The next daily run places it on the road')}</h3><p>${Tx('It gets a stage, tracking checks and its first actions.')}</p></li>
        </ol>
        <p class="hint muted" style="margin-top:10px">${Tx("The daily cap and the margin stay with the owner. Until a cap is set, the plan never raises this site's total budget; until the margin is set, the brief marks it as assumed.")}</p>
      </div>
    </div>
  </div>`;
}
async function addSite(form) {
  const d = ui.newSite, name = d.name.trim(), site = d.site.trim();
  const fail = (field, message) => { ui.siteError = { field, message }; ui.focus = field ? `ns-${field}` : 'ns-submit'; render({ keep: true }); };
  if (name.length < 2) return fail('name', () => tx("Enter the buyer's name."));
  if (!/^[^\s.]+(\.[^\s.]+)+$/.test(site.replace(/^[a-z][a-z0-9+.-]*:\/\//i, '').split(/[/?#]/)[0])) return fail('site', () => tx("Enter the store's address as a domain, for example store.example."));
  const btn = form.querySelector('[type=submit]');
  btn.disabled = true; btn.textContent = tx('Adding…');
  let res;
  try { res = await api('api/site', { name, site, experience: d.experience }); } catch (e) { return fail(['name', 'site'].includes(e.field) ? e.field : '', sentence(cap1(e.message))); }
  try { await load(); } catch (e) { /* the list catches up on the next refresh */ }
  ui.newSite = null; ui.siteError = null;
  toast(tx('Added {name}. The site waits for its first upload.', { name }));
  location.hash = `#/site/${res.id}/upload`;
}
async function removeSite(id) {
  const s = siteById(id); if (!s) return;
  const again = { name: s.buyer.name, site: s.buyer.site, experience: s.buyer.experience };
  try { await api('api/site/delete', { id }); } catch (e) { toast(tx('Not removed: {reason}', { reason: e.message })); return; }
  try { await load(); } catch (e) { /* the list catches up on the next refresh */ }
  toast(tx('Removed {name}', { name: again.name }), async () => {
    try { await api('api/site', again); await load(); render({ keep: true }); toast(tx('{name} is back in the list', { name: again.name })); } catch (e) { toast(tx('Not added: {reason}', { reason: e.message })); }
  });
  if (parseRoute().page === 'team') render({ keep: true }); else location.hash = '#/team';
}

/* ================= TRAINEE ================= */
const metricNames = () => ({ cpa: tx('Cost per purchase'), roas: tx('ROAS'), purchases: tx('Purchases in the period'), spend: tx('Spend in the period') });
const metricValue = (m, v) => m === 'cpa' || m === 'spend' ? money(v) : num(v, m === 'roas' ? 2 : 0);
/* A forecast in words. `op` is a code, below or above; a measure the pages have no name for is shown by its code. */
function forecastText(f, names) {
  const p = { metric: names[f.metric] || f.metric, value: metricValue(f.metric, f.threshold) };
  return f.op === 'below' ? Txn('{metric} below {value}, over {n} day', '{metric} below {value}, over {n} days', f.window_days, p)
    : Txn('{metric} above {value}, over {n} day', '{metric} above {value}, over {n} days', f.window_days, p);
}
function traineePage() {
  const c = D.case, shown = local.caseRevealed, cal = D.calibration || { n: 0 }, names = metricNames();
  const forecasts = D.forecasts.map(f => `<tr><th scope="row">${esc((siteById(f.buyer_id) || { buyer: { name: f.buyer_id } }).buyer.name)}</th>
    <td>${esc(f.who)}</td><td>${forecastText(f, names)}</td>
    <td class="n">${Math.round(f.confidence * 100)}%</td><td>${day(f.due)}</td>
    <td>${f.resolved ? `<span class="chip ${f.came_true ? 'brand' : 'warn'}">${icon(f.came_true ? 'check' : 'fail')}${f.came_true ? Tx('came true') : Tx('did not')}</span> <span class="muted">${Tx('it was {value}', { value: metricValue(f.metric, f.actual) })}</span>`
      : `<span class="chip">${icon('clock')}${Txc('forecast', 'open')}</span>`}</td>
    <td>${f.resolved ? '' : `<button class="link-btn" type="button" data-act="forecast-del" data-id="${f.id}">${Tx('Remove')}</button>`}</td></tr>`).join('');
  return `<div class="page">
    <div class="page-head"><h1>${Tx('Trainee')}</h1><p class="lede">${Tx('One real situation a day, taken from the sites. Decide first, then compare with the reasoning.')}</p></div>
    <section class="section first" aria-labelledby="h-case">
      <h2 id="h-case" style="margin-bottom:8px">${Tx('Case of the day')}</h2>
      ${c ? `<div class="panel panel-pad case" data-note="${Tx('Case of the day')}">
        <p class="case-meta"><span class="chip">${esc(c.buyer)}</span><span class="chip">${esc(areaRule(c.rule))}</span><span class="chip">${esc(c.entity)}</span></p>
        <p>${esc(c.situation)}</p>
        <p class="q">${esc(c.question)}</p>
        ${shown ? `<div class="answer-cols">
            <div><h3>${Tx('Your answer')}</h3><p class="box">${local.caseAnswer ? esc(local.caseAnswer) : Tx('You opened the reasoning without answering.')}</p></div>
            <div><h3>${Tx('What the system recommends')}</h3><p class="box">${esc(c.answer)}</p></div>
            <div><h3>${Tx('The principle: {topic}', { topic: c.topic })}</h3><p class="box">${esc(c.principle)}</p></div></div>
            <p style="margin-top:12px"><button class="link-btn" type="button" data-act="case-reset" data-fid="case-reset">${Tx('Hide the reasoning and answer again')}</button></p>`
        : `<form data-form="case" novalidate style="margin-top:14px;max-width:720px">
            <label for="case-answer">${Tx('Your call, in your own words')}</label>
            <textarea id="case-answer" name="answer" autocomplete="off" rows="4" maxlength="1500" style="margin-top:4px" data-fid="case-answer">${esc(local.caseAnswer)}</textarea>
            <p class="field-error" role="alert" hidden>${Tx('Write your answer first. A sentence or two is enough to compare against.')}</p>
            <div class="row-end"><button class="link-btn" type="button" data-act="case-skip">${Tx('Show the reasoning without answering')}</button>
              <button class="btn primary" type="submit">${Tx('Compare with the reasoning')}</button></div>
            <p class="hint muted" style="margin-top:8px">${Tx('Your answer stays in this browser; it is for you to compare, not to be marked.')}</p></form>`}
      </div>` : `<div class="panel empty"><strong>${Tx('No case today.')}</strong>${Tx('A case appears when one of the sites has a decision worth discussing.')}</div>`}
    </section>
    <section class="section" aria-labelledby="h-fc">
      <h2 id="h-fc">${Tx('Forecasts')}</h2>
      <p class="hint">${Tx('Say what you expect and how sure you are. When the days are up the system scores it. Being right 7 times in 10 when you say 70% is the skill.')}</p>
      <form class="panel panel-pad" data-form="forecast" novalidate>
        <div class="form-grid">
          <div class="field"><label for="fc-who">${Tx('Your name')}</label><input id="fc-who" name="who" autocomplete="off" type="text" maxlength="40" value="${esc(local.who)}" data-fid="fc-who"></div>
          <div class="field"><label for="fc-site">${Tx('Site')}</label><select id="fc-site" name="site">${sites.map(s => `<option value="${esc(s.buyer.id)}"${c && c.buyer_id === s.buyer.id ? ' selected' : ''}>${esc(s.buyer.name)}</option>`).join('')}</select></div>
          <div class="field"><label for="fc-metric">${Tx('Over the next 7 days')}</label><select id="fc-metric" name="metric">${Object.entries(names).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></div>
          <div class="field"><label for="fc-dir">${Tx('will be')}</label><select id="fc-dir" name="direction"><option value="below">${Tx('below')}</option><option value="above">${Tx('above')}</option></select></div>
          <div class="field"><label for="fc-value">${Tx('this number')}</label><input id="fc-value" name="value" autocomplete="off" type="number" inputmode="decimal" step="any" min="0" data-fid="fc-value"></div>
          <div class="field"><label for="fc-conf">${Tx('How sure')}</label><select id="fc-conf" name="confidence">${[55, 60, 70, 80, 90, 95].map(v => `<option value="${v}"${v === 70 ? ' selected' : ''}>${v}%</option>`).join('')}</select></div>
        </div>
        <p class="field-error" role="alert" hidden></p>
        <div class="row-end"><button class="btn primary" type="submit">${Tx('Log forecast')}</button></div>
      </form>
      ${cal.n ? `<p class="panel summary-line" style="margin:14px 0 0"><span>${Hx('{scored_forecasts}, right {share} of the time.',
          { scored_forecasts: `<strong>${Txn('{n} scored forecast', '{n} scored forecasts', cal.n)}</strong>`, share: pct(cal.hit_rate, 0) })}</span>
        <span>${Tx('Brier score {score} (0 is perfect, 0.25 is a coin flip)', { score: fmt(cal.brier, 3) })}</span>
        <span class="muted">${cal.table.map(row => Tx('said {confidence}: happened {share} ({forecasts})', { confidence: row.said, share: pct(row.happened, 0), forecasts: row.n })).join(Tx('; '))}</span></p>` : ''}
      <div class="panel" style="margin-top:14px">${D.forecasts.length ? `<div class="scroll-x"><table class="tbl">
          <thead><tr><th>${Tx('Site')}</th><th>${Tx('Who')}</th><th>${Tx('Forecast')}</th><th class="n">${Tx('How sure')}</th><th>${Tx('Scored on')}</th><th>${Tx('Result')}</th><th><span class="vh">${Tx('Remove')}</span></th></tr></thead><tbody>${forecasts}</tbody></table></div>`
        : `<div class="empty"><strong>${Tx('No forecasts yet.')}</strong>${Tx("Log one for today's case. Ten scored forecasts are enough to see whether your 70% really means 70%.")}</div>`}</div>
    </section>
  </div>`;
}

/* ================= FEEDBACK on the pages themselves ================= */
function feedbackPage() {
  const reqs = D.choices.map(q => {
    const v = D.verdicts[q.id] || {};
    return `<li class="req" data-note="${Tx('Open choice {id}', { id: q.id })}">
      <h3>${esc(q.title)}</h3><p>${esc(q.choice)}</p><p class="alt">${Tx('Alternative: {text}', { text: q.alternative })}</p>
      <div class="radios" role="radiogroup" aria-label="${esc(q.title)}">${[['keep', Tx('Keep as it is')], ['alternative', Tx('Use the alternative')], ['other', Tx('Something else')]].map(([val, label]) =>
        `<label><input type="radio" name="req-${esc(q.id)}" value="${val}" data-req="${esc(q.id)}"${v.verdict === val ? ' checked' : ''}>${label}</label>`).join('')}</div>
      <label class="vh" for="reqc-${esc(q.id)}">${Tx('Comment on {title}', { title: q.title })}</label>
      <input type="text" id="reqc-${esc(q.id)}" data-reqc="${esc(q.id)}" name="comment-${esc(q.id)}" autocomplete="off" maxlength="400" placeholder="${Tx('Comment, if you have one…')}" value="${esc(v.comment || '')}" style="max-width:640px">
    </li>`;
  }).join('');
  const notes = D.feedback.map(n => {
    const where = { date: day(n.at), screen: `<a href="${esc(n.screen || '#/team')}">${esc(n.screen || '')}</a>` };
    return `<li class="note-item"><div><p>${esc(n.text)}</p>
      <p class="where">${n.target ? Hx('{date}, on {screen}, {target}', { ...where, target: esc(n.target) }) : Hx('{date}, on {screen}', where)}</p></div>
    <button class="link-btn" type="button" data-act="note-del" data-id="${esc(n.id)}">${Tx('Delete')}</button></li>`;
  }).join('');
  return `<div class="page">
    <div class="page-head"><h1>${Tx('Feedback')}</h1>
      <p class="lede">${Tx('Say what should change in these pages. Notes and choices are kept with the workspace, where Claude reads them before the next change.')}</p></div>
    <section class="section first" aria-labelledby="h-notes">
      <h2 id="h-notes">${Tx('Notes')}</h2>
      <p class="hint">${Tx('Hold Alt and click any part of any screen to attach a note to it. Without a keyboard, use the button.')}</p>
      <p style="margin-bottom:12px"><button class="btn" type="button" data-act="note-open">${icon('note')}${Tx('Write a note about this screen')}</button></p>
      ${D.feedback.length ? `<ul class="panel">${notes}</ul>` : `<div class="panel empty"><strong>${Tx('No notes yet.')}</strong>${Tx('Notes appear here with the screen and the element they were attached to.')}</div>`}
    </section>
    ${D.choices.length ? `<section class="section" aria-labelledby="h-req">
      <h2 id="h-req">${Tx('Open choices')}</h2>
      <p class="hint">${Tx('These were decided provisionally when the pages were designed. Each stays as it is until you say otherwise.')}</p>
      <ul class="panel">${reqs}</ul>
    </section>` : ''}
  </div>`;
}

/* ================= AI ENGINE (Super Admin Config -> Shared Across All Roles) ================= */
function aiCopilotBox(targetId, heading) {
  const ai = D.ai || {};
  const busy = ui.aiBusy === targetId || ui.aiBusy === `brief:${targetId}`;
  const history = ui.aiChats[targetId] || [];
  const quickPrompts = targetId === 'team'
    ? [
        '对比各站点7日真实POAS与大单效率，给出预算向高净利SKU倾斜的调拨方案',
        '针对当前卡Pending订单与熔断站点，给出通道切换与WhatsApp催付SOP',
        '总结全盘爆款切入点，给新手站点制定下周不炸户测款清单',
      ]
    : [
        '诊断本站点今日最核心漏斗卡点，并给出唯一优先动作',
        '结合本站主力多肽Kit，写3条严守防炸BM红线的盲标英文广告正文+标题',
        '评估本站当前各广告组该扩量、维持观察T+3回溯还是止损，说明依据',
      ];
  return `<div class="panel panel-pad" style="margin-top:16px">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px">
      <h3 style="margin:0">${esc(heading)}</h3>
      <span class="chips">
        <span class="chip ${ai.active ? '' : 'warn'}">${ai.active ? `全员共享已就绪 · ${esc(ai.model)}` : '待超管配置 API Key'}</span>
        ${targetId !== 'team' && ai.active ? `<button class="btn" type="button" data-act="ai-brief" data-id="${esc(targetId)}" ${busy ? 'disabled' : ''}>${ui.aiBusy === `brief:${targetId}` ? '正在生成复盘…' : '✨ 一键生成今日 AI 深度复盘'}</button>` : ''}
      </span>
    </div>
    ${ai.active
      ? `<p class="hint" style="margin:0 0 10px">${targetId === 'team' ? '基于全盘所有站点的真实净利 POAS、大单与漏斗快照实时推演。' : '基于本站点真实 POAS、预算求解与漏斗快照实时解答（严格本站点数据隔离）。'}</p>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
          ${quickPrompts.map(q => `<button class="btn" type="button" data-act="ai-quick" data-id="${esc(targetId)}" data-q="${esc(q)}" style="font-size:12px;padding:4px 9px" ${busy ? 'disabled' : ''}>${esc(q)}</button>`).join('')}
        </div>
        ${history.length ? `<div style="max-height:340px;overflow-y:auto;border-top:1px solid var(--line);padding-top:10px;margin-bottom:10px">
          ${history.map(m => `<div style="margin-bottom:10px"><p style="margin:0 0 4px"><strong>🙋 提问：</strong>${esc(m.q)}</p>
            <div class="box" style="white-space:pre-wrap;margin:0">${esc(m.a)}</div></div>`).join('')}
        </div>` : ''}
        <form data-form="ai-chat" data-id="${esc(targetId)}" novalidate>
          <label class="vh" for="ai-q-${esc(targetId)}">向 AI 参谋提问</label>
          <textarea id="ai-q-${esc(targetId)}" name="question" rows="2" maxlength="1200" placeholder="输入操盘问题（如：某条广告该如何改前3秒钩子？如何给诊所客户发WhatsApp催付话术？）…" ${busy ? 'disabled' : ''}></textarea>
          <p class="field-error" role="alert" hidden>请先输入要咨询的问题。</p>
          <div class="row-end" style="margin-top:8px"><button class="btn primary" type="submit" ${busy ? 'disabled' : ''}>${ui.aiBusy === targetId ? 'AI 思考中…' : '发送给 AI 参谋'}</button></div>
        </form>`
      : `<p class="muted" style="margin:0">${isBuyer() ? '请联系超级管理员（admin）在后台配置 OpenAI API Key，配置一次后所有投手工作台与素材 Vision 审图即刻自动共享启用。' : '你尚未填入 OpenAI API Key，请前往左侧 <a href="#/ai">🤖 AI 引擎配置</a> 填写或上传配置文件，保存后全员自动共享生效。'}</p>`}
  </div>`;
}

function aiConfigPage() {
  const ai = D.ai || {};
  const busy = ui.aiBusy === 'config';
  const tr = ui.aiTestResult;
  return `<div class="page">
    <div class="page-head">
      <h1>🤖 AI 引擎全局配置（超管配置 · 全员共享）</h1>
      <p class="lede">在此填入或导入一次 OpenAI（或兼容中转）API Key，全团队（老板总控 + 所有独立站投手 <code>b1..bN</code>）自动共享三大 AI 能力：上传素材 Vision 看图防炸户安检、一键生成每日深度复盘、站内实时操盘参谋。密钥仅保存在服务器本地 <code>config/ai.local.json</code>（已加入 <code>.gitignore</code>），投手端绝不可见。</p>
    </div>

    <div class="panel summary-line" style="margin-bottom:18px">
      <span>当前状态：${ai.active ? `<strong style="color:#1b6e44">✅ 已激活并全员共享</strong>` : `<strong style="color:#9a5b00">⚠️ 待配置或已暂停</strong>`}</span>
      <span>已存密钥：<code>${esc(ai.masked_key || '未设置')}</code></span>
      <span>推理模型：<code>${esc(ai.model || 'gpt-4o')}</code></span>
      <span>Vision 审图门：<strong>${ai.vision_gate_enabled ? '开启' : '关闭'}</strong></span>
      ${ai.updated_at ? `<span class="muted">更新于 ${esc(ai.updated_at)}</span>` : ''}
    </div>

    ${tr ? `<p class="notice ${tr.ok ? '' : 'fail'}" style="margin-bottom:16px">${icon(tr.ok ? 'check' : 'fail')}<span>${esc(tr.text)}</span></p>` : ''}

    <div class="cols">
      <div>
        <section class="section first">
          <h2>方式一：直接填写 OpenAI 参数</h2>
          <form class="panel panel-pad" data-form="ai-config" novalidate>
            <div class="field" style="margin-bottom:12px">
              <label for="ai-key">OpenAI API Key ${ai.configured ? `<span class="muted">（当前已存 ${esc(ai.masked_key)}，留空则保持原密钥不变）</span>` : ''}</label>
              <input id="ai-key" name="api_key" type="password" autocomplete="off" placeholder="sk-proj-..." style="max-width:560px">
            </div>
            <div class="field" style="margin-bottom:12px">
              <label for="ai-base">API Base URL（官方默认或 OpenAI 兼容接口地址）</label>
              <input id="ai-base" name="base_url" type="text" autocomplete="off" value="${esc(ai.base_url || 'https://api.openai.com/v1')}" style="max-width:560px">
            </div>
            <div class="form-grid" style="margin-bottom:14px">
              <div class="field">
                <label for="ai-model">操盘复盘与参谋模型</label>
                <input id="ai-model" name="model" type="text" autocomplete="off" value="${esc(ai.model || 'gpt-4o')}" placeholder="gpt-4o / gpt-4.1 / gpt-4o-mini">
              </div>
              <div class="field">
                <label for="ai-vmodel">素材多模态 Vision 审图模型</label>
                <input id="ai-vmodel" name="vision_model" type="text" autocomplete="off" value="${esc(ai.vision_model || 'gpt-4o')}" placeholder="gpt-4o / gpt-4o-mini">
              </div>
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;margin-bottom:16px">
              <label style="display:flex;align-items:center;gap:8px;font-weight:500"><input id="ai-enabled" type="checkbox" name="enabled" ${ai.enabled !== false ? 'checked' : ''} style="width:auto"> 启用全员共享 AI 引擎（老板与所有投手共享调用）</label>
              <label style="display:flex;align-items:center;gap:8px;font-weight:500"><input id="ai-vgate" type="checkbox" name="vision_gate_enabled" ${ai.vision_gate_enabled !== false ? 'checked' : ''} style="width:auto"> 启用素材上传 OpenAI Vision 实时看图防炸户安检门（识别瓶贴未打码药名/针管/身材对比）</label>
            </div>
            <p class="field-error" role="alert" hidden></p>
            <div class="row-end" style="gap:10px">
              <button class="btn" type="button" data-act="ai-test" ${busy ? 'disabled' : ''}>🔌 仅测试连通性</button>
              <button class="btn primary" type="submit" ${busy ? 'disabled' : ''}>${busy ? '保存并验证中…' : '💾 保存配置并全员生效'}</button>
            </div>
          </form>
        </section>
      </div>

      <div class="side">
        <section class="section first">
          <h2>方式二：一键上传配置文件导入</h2>
          <div class="panel panel-pad">
            <p class="hint" style="margin-top:0">支持直接上传 <code>.json</code>、<code>.env</code> 或纯密钥 <code>.txt</code> 文件，上传后自动解析保存并同步给全员：</p>
            <button class="drop" type="button" data-act="ai-cfg-pick" style="width:100%;padding:22px 12px">
              ${icon('upload')}<strong>点击选择配置文件导入（JSON / .env / TXT）</strong>
              <span>例如包含 <code>OPENAI_API_KEY=sk-...</code> 或 <code>{"api_key":"sk-..."}</code></span>
            </button>
            <input type="file" id="ai-cfg-file" accept=".json,.env,.txt,.toml,.ini" hidden>
            <pre style="margin:14px 0 0;padding:10px;border-radius:6px;background:var(--bg);font-size:12px;overflow-x:auto">{
  "api_key": "sk-proj-xxxxxxxx",
  "base_url": "https://api.openai.com/v1",
  "model": "gpt-4o",
  "vision_model": "gpt-4o"
}</pre>
          </div>
        </section>
      </div>
    </div>
  </div>`;
}

/* ================= routing and rendering ================= */
function parseRoute() {
  const p = location.hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  const s = p[0] === 'site' && siteById(p[1]);
  if (s) return { page: 'site', site: p[1], tab: !isOk(s) ? 'upload' : tabs().some(t => t[0] === p[2]) ? p[2] : 'today' };
  if (p[0] === 'trainee') return { page: 'trainee' };
  if (p[0] === 'ai' && !isBuyer()) return { page: 'ai' };
  if (p[0] === 'sites' && p[1] === 'new' && !isBuyer()) return { page: 'newsite' };
  if ((p[0] === 'feedback' || p[0] === 'review') && !isBuyer()) return { page: 'feedback' };
  if (sites.length && (isBuyer() || p[0] === 'site')) { const first = sites[0]; return { page: 'site', site: first.buyer.id, tab: isOk(first) ? 'today' : 'upload' }; }
  return { page: 'team' };
}
let lastRoute = '', screenName = '';   // screenName: what the screen is called, as the browser tab and the note composer say it
function render(opt = {}) {
  if (!D) return;
  const r = parseRoute(), key = JSON.stringify(r), moved = key !== lastRoute;
  const fid = ui.focus || (!moved && document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.fid : null);
  const y = window.scrollY;
  railEl.innerHTML = rail(r);
  main.innerHTML = r.page === 'site' ? sitePage(r) : r.page === 'trainee' ? traineePage() : r.page === 'ai' ? aiConfigPage() : r.page === 'feedback' ? feedbackPage() : r.page === 'newsite' ? newSitePage() : teamPage();
  const s = r.page === 'site' ? siteById(r.site) : null;
  screenName = s ? tx('{site}, {tab}', { site: s.buyer.name, tab: tabs().find(t => t[0] === r.tab)[1] })
    : { team: tx('Team'), trainee: tx('Trainee'), ai: 'AI 引擎配置', feedback: tx('Feedback'), newsite: tx('Add a site') }[r.page];
  document.title = tx('{page} · {product}', { page: screenName, product: D.brand || 'Peptides Ad Brain V2.1' });
  if (moved) {
    lastRoute = key; closeNav();
    if (!opt.first) { window.scrollTo(0, 0); main.focus({ preventScroll: true }); }
  } else if (opt.keep || fid) window.scrollTo(0, y);
  if (fid) { const el = document.querySelector(`[data-fid="${CSS.escape(fid)}"]`); if (el) el.focus({ preventScroll: true }); }
  ui.focus = null;
}
async function start() {
  main.innerHTML = `<div class="page"><p class="loading" role="status">${Tx('Loading…')}</p></div>`;
  try { await load(); } catch (e) {
    main.innerHTML = `<div class="page"><div class="panel empty"><strong>${Tx('The pages could not load their data.')}</strong>${flow(esc(cap1(e.message)) + Tx('.'),
      `<button class="link-btn" type="button" data-act="retry">${Tx('Try again')}</button>`)}</div></div>`;
    return;
  }
  render({ first: true });
}

/* ---------- toast ---------- */
let toastTimer;
function toast(msg, undo) {
  const el = document.getElementById('toast');
  el.innerHTML = `<span>${esc(msg)}</span>${undo ? `<button class="link-btn" type="button" data-act="toast-undo">${Tx('Undo')}</button>` : ''}`;
  el.classList.add('show'); toast.undo = undo || null;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove('show'), undo ? 6000 : 3200);
}

/* ---------- navigation drawer (narrow screens) ---------- */
const navBtn = document.getElementById('nav-toggle'), scrim = document.getElementById('scrim');
navBtn.innerHTML = icon('menu');
function closeNav() { document.body.classList.remove('nav-open'); scrim.hidden = true; navBtn.setAttribute('aria-expanded', 'false'); }
navBtn.addEventListener('click', () => {
  const open = !document.body.classList.contains('nav-open');
  document.body.classList.toggle('nav-open', open); scrim.hidden = !open; navBtn.setAttribute('aria-expanded', String(open));
  if (open) { const first = railEl.querySelector('a'); if (first) first.focus(); }
});
scrim.addEventListener('click', closeNav);

/* ---------- notes about the pages: composer ---------- */
const composer = document.getElementById('composer'), composerText = document.getElementById('composer-text');
function describe(target) {
  const marked = target.closest('[data-note]');
  if (marked) return marked.dataset.note;
  const el = target.closest('tr, li, button, a, h1, h2, h3, figure, dl, p, section') || target;
  return (el.getAttribute('aria-label') || el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 90);
}
function openComposer(target) {
  document.querySelectorAll('.picked').forEach(e => e.classList.remove('picked'));
  ui.pickTarget = target ? describe(target) : '';
  if (target) (target.closest('[data-note], tr, li, button, a, figure, section') || target).classList.add('picked');
  document.getElementById('composer-target').textContent = ui.pickTarget ? tx('On: {target}', { target: ui.pickTarget }) : tx('On this screen: {screen}', { screen: screenName });
  document.getElementById('composer-error').hidden = true;
  composer.hidden = false; composerText.value = ''; composerText.focus();
}
function closeComposer() { composer.hidden = true; document.querySelectorAll('.picked').forEach(e => e.classList.remove('picked')); }
document.getElementById('composer-form').addEventListener('submit', async e => {
  e.preventDefault();
  const text = composerText.value.trim();
  if (!text) { document.getElementById('composer-error').hidden = false; composerText.focus(); return; }
  const note = { kind: 'note', id: 'n' + Date.now().toString(36), screen: location.hash || '#/team', target: ui.pickTarget, text };
  if (await change('api/feedback', note, { ok: () => toast(tx('Note saved')) })) closeComposer();
});

/* ---------- actions ---------- */
const recChange = (k, status, note, opts) => change('api/rec', { id: +k.split(':')[1], status, note: note || '' }, opts);
const act = {
  retry() { start(); },
  toggle(el) { const k = el.dataset.id; ui.expanded.has(k) ? ui.expanded.delete(k) : ui.expanded.add(k); render({ keep: true }); },
  done(el) {
    const k = el.dataset.id, r = findRec(k);
    ui.rejecting = null; ui.expanded.delete(k);
    recChange(k, 'done', '', { focus: `undo-${k}`, ok: () => toast(tx('Marked done: {title}', { title: r.title }), () => recChange(k, 'proposed', '', { focus: `tog-${k}` })) });
  },
  undo(el) { const k = el.dataset.id; recChange(k, 'proposed', '', { focus: `tog-${k}`, ok: () => toast(tx('Reopened')) }); },
  'reject-open'(el) { const k = el.dataset.id; ui.rejecting = ui.rejecting === k ? null : k; render({ keep: true }); const t = document.getElementById(`why-${k}`); if (t) t.focus(); },
  'reject-cancel'(el) { ui.rejecting = null; ui.focus = `rej-${el.dataset.id}`; render({ keep: true }); },
  'owner-edit'(el) { ui.ownerEditing = el.dataset.id; ui.focus = `ownertext-${el.dataset.id}`; render({ keep: true }); },
  'owner-cancel'() { const k = ui.ownerEditing; ui.ownerEditing = null; ui.focus = `ownerbtn-${k}`; render({ keep: true }); },
  'tag-type'(el) { ui.tagType = el.dataset.id; ui.focus = `tag-${el.dataset.id}`; render({ keep: true }); },
  verdict(el) { ui.verdict = el.dataset.id; ui.focus = `v-${el.dataset.id}`; render({ keep: true }); },
  jump(el) { const t = document.getElementById(el.dataset.target); if (t) { t.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' }); t.focus({ preventScroll: true }); } },
  pick() { document.getElementById('pick').click(); },
  'case-skip'() { local.caseRevealed = true; saveLocal(); ui.focus = 'case-reset'; render({ keep: true }); },
  'case-reset'() { local.caseRevealed = false; saveLocal(); ui.focus = 'case-answer'; render({ keep: true }); },
  'forecast-del'(el) {
    const f = D.forecasts.find(x => String(x.id) === el.dataset.id); if (!f) return;
    const again = { who: f.who, buyer: f.buyer_id, metric: f.metric, op: f.op, threshold: f.threshold, days: f.window_days, confidence: Math.round(f.confidence * 100) };
    change('api/forecast/delete', { id: f.id }, { ok: () => toast(tx('Forecast removed'), () => change('api/forecast', again)) });
  },
  'site-remove'(el) { removeSite(el.dataset.id); },
  'note-open'() { if (!isBuyer()) openComposer(null); },
  'note-cancel'() { closeComposer(); },
  'note-del'(el) {
    const n = D.feedback.find(x => x.id === el.dataset.id); if (!n) return;
    change('api/feedback', { kind: 'delete', id: n.id }, { ok: () => toast(tx('Note deleted'), () => change('api/feedback', { kind: 'note', ...n })) });
  },
  'toast-undo'() { if (toast.undo) toast.undo(); document.getElementById('toast').classList.remove('show'); },
  async logout() { try { await fetch('api/logout', { method: 'POST' }); } catch (e) {} location.href = '/login'; },
  async 'run-analyze'() {
    const curSite = parseRoute().site;
    ui.aiBusy = 'analyze'; render({ keep: true });
    try {
      const r = await api('api/analyze', {});
      await load();
      toast(`分析完成（数据截至 ${r.date}），战报已生成！`);
      if (curSite && siteById(curSite) && isOk(siteById(curSite))) location.hash = `#/site/${curSite}/today`;
    } catch (err) {
      toast(`运行分析失败：${err.message}`);
    } finally {
      ui.aiBusy = ''; render({ keep: true });
    }
  },
  'ai-cfg-pick'() { const f = document.getElementById('ai-cfg-file'); if (f) f.click(); },
  async 'ai-test'() {
    ui.aiBusy = 'config'; render({ keep: true });
    try {
      const keyEl = document.getElementById('ai-key'), baseEl = document.getElementById('ai-base'), mEl = document.getElementById('ai-model');
      const r = await api('api/ai/test', {
        api_key: keyEl ? keyEl.value.trim() : '',
        base_url: baseEl ? baseEl.value.trim() : '',
        model: mEl ? mEl.value.trim() : '',
      });
      ui.aiTestResult = { ok: true, text: `连通成功！模型 ${r.model} · 延迟 ${r.latency_ms}ms · 回复：“${r.reply}”` };
      toast('OpenAI 接口连通正常');
    } catch (err) {
      ui.aiTestResult = { ok: false, text: `连通测试未通过：${err.message}` };
    } finally {
      ui.aiBusy = ''; render({ keep: true });
    }
  },
  async 'ai-brief'(el) {
    const bid = el.dataset.id;
    ui.aiBusy = `brief:${bid}`; render({ keep: true });
    try {
      await api('api/ai/brief', { buyer: bid });
      await load();
      toast('已生成今日 AI 首席操盘复盘并写入分析师备注');
    } catch (err) {
      toast(`AI 生成失败：${err.message}`);
    } finally {
      ui.aiBusy = ''; render({ keep: true });
    }
  },
  async 'ai-quick'(el) {
    const tid = el.dataset.id, q = el.dataset.q;
    if (!q) return;
    ui.aiBusy = tid; render({ keep: true });
    try {
      const r = await api('api/ai/chat', { target: tid, question: q });
      (ui.aiChats[tid] = ui.aiChats[tid] || []).push({ q, a: r.answer });
    } catch (err) {
      toast(`AI 提问失败：${err.message}`);
    } finally {
      ui.aiBusy = ''; render({ keep: true });
    }
  },
};

document.addEventListener('click', e => {
  if (!D) { const b = e.target.closest('[data-act=retry]'); if (b) start(); return; }
  if (e.altKey && !isBuyer() && !e.target.closest('.composer')) { e.preventDefault(); e.stopPropagation(); openComposer(e.target); return; }
  const el = e.target.closest('[data-act]');
  if (el && act[el.dataset.act]) act[el.dataset.act](el, e);
}, true);

document.addEventListener('submit', e => {
  const form = e.target.closest('[data-form]');
  if (!form) return;
  e.preventDefault();
  const err = form.querySelector('.field-error');
  const fail = (input, msg) => { if (msg) err.textContent = msg; err.hidden = false; input.setAttribute('aria-invalid', 'true'); input.focus(); };
  const kind = form.dataset.form, k = form.dataset.id;
  if (kind === 'site') return void addSite(form);
  if (kind === 'site-cap') {
    const inp = form.querySelector('input[name="cap"]'), val = parseFloat(inp.value);
    if (!(val > 0)) return fail(inp, '请输入大于 0 的金额。');
    return void change('api/cap', { buyer: k, cap: val }, { ok: () => toast(`已将 ${k} 的每日总预算上限设为 $${val}`) });
  }
  if (kind === 'ai-config') {
    const keyVal = (document.getElementById('ai-key') || {}).value || '';
    const baseVal = (document.getElementById('ai-base') || {}).value || '';
    const modelVal = (document.getElementById('ai-model') || {}).value || '';
    const vModelVal = (document.getElementById('ai-vmodel') || {}).value || '';
    const enVal = !!(document.getElementById('ai-enabled') || {}).checked;
    const vgVal = !!(document.getElementById('ai-vgate') || {}).checked;
    return void (async () => {
      ui.aiBusy = 'config'; render({ keep: true });
      try {
        const r = await api('api/ai/config', {
          api_key: keyVal.trim(),
          base_url: baseVal.trim(),
          model: modelVal.trim(),
          vision_model: vModelVal.trim(),
          enabled: enVal,
          vision_gate_enabled: vgVal,
        });
        await load();
        ui.aiTestResult = { ok: true, text: r.ai.configured ? `配置已保存并向全员开放共享（密钥 ${r.ai.masked_key}，模型 ${r.ai.model}）` : '配置已保存（尚未填入 API Key）' };
        toast('AI 引擎配置已保存并全员生效');
      } catch (ex) {
        ui.aiTestResult = { ok: false, text: `保存失败：${ex.message}` };
      } finally {
        ui.aiBusy = ''; render({ keep: true });
      }
    })();
  }
  if (kind === 'ai-chat') {
    const t = form.querySelector('textarea'), q = t.value.trim();
    if (!q) return fail(t, '请先输入要咨询的问题。');
    return void (async () => {
      ui.aiBusy = k; render({ keep: true });
      try {
        const r = await api('api/ai/chat', { target: k, question: q });
        (ui.aiChats[k] = ui.aiChats[k] || []).push({ q, a: r.answer });
      } catch (ex) {
        toast(`AI 提问失败：${ex.message}`);
      } finally {
        ui.aiBusy = ''; render({ keep: true });
      }
    })();
  }
  if (kind === 'reject') {
    const t = form.querySelector('textarea'), reason = t.value.trim();
    if (reason.length < 3) return fail(t);
    ui.rejecting = null; ui.expanded.delete(k);
    recChange(k, 'rejected', reason, { focus: `undo-${k}`, ok: () => toast(tx('Recorded. It is looked at again in 7 days.')) });
  } else if (kind === 'owner') {
    const t = form.querySelector('textarea'), text = t.value.trim();
    if (text.length < 3) return fail(t);
    ui.ownerEditing = null;
    recChange(k, 'accepted', text, { focus: `ownerbtn-${k}`, ok: () => toast(tx('Decision recorded')) });
  } else if (kind === 'note') {
    const t = form.querySelector('textarea'), text = t.value.trim();
    if (!text) return fail(t);
    change('api/note', { buyer: k, text }, { ok: () => { delete ui.drafts[k]; toast(tx('Note saved. It appears under Coaching.')); } });
  } else if (kind === 'case') {
    const t = form.querySelector('textarea'), text = t.value.trim();
    if (text.length < 10) return fail(t);
    local.caseAnswer = text; local.caseRevealed = true; saveLocal(); ui.focus = 'case-reset'; render({ keep: true });
  } else if (kind === 'forecast') {
    const who = document.getElementById('fc-who'), v = document.getElementById('fc-value'), value = parseFloat(v.value);
    if (!who.value.trim()) return fail(who, tx('Enter your name, so the forecast can be scored for you.'));
    if (!(value > 0)) return fail(v, tx('Enter the number you expect, larger than zero.'));
    local.who = who.value.trim(); saveLocal();
    change('api/forecast', { who: local.who, buyer: document.getElementById('fc-site').value, metric: document.getElementById('fc-metric').value,
      op: document.getElementById('fc-dir').value, threshold: value, days: 7, confidence: +document.getElementById('fc-conf').value },
      { focus: 'fc-value', ok: () => toast(tx('Forecast logged. It is scored when its 7 days are up.')) });
  }
});

document.addEventListener('input', e => {
  const t = e.target;
  if (t.matches('[aria-invalid]')) {
    t.removeAttribute('aria-invalid');
    const box = t.closest('.field'), form = t.closest('form');
    const err = (box && box.querySelector('.field-error')) || (form && form.querySelector('.field-error'));
    if (err) err.hidden = true;
  }
  if (t.dataset.draft && ui.newSite) { ui.newSite[t.dataset.draft] = t.value; ui.siteError = null; const all = document.getElementById('ns-form-err'); if (all) all.hidden = true; }
  if (t.id === 'case-answer') { local.caseAnswer = t.value; saveLocal(); }
  if (t.id === 'daynote') ui.drafts[parseRoute().site] = t.value;
  if (t.id === 'composer-text') document.getElementById('composer-error').hidden = true;
});
document.addEventListener('change', async e => {
  const t = e.target;
  if (t.id === 'pick' && t.files.length) { takeFiles(parseRoute().site, [...t.files]); return; }
  if (t.id === 'ai-cfg-file' && t.files.length) {
    const file = t.files[0];
    ui.aiBusy = 'config'; render({ keep: true });
    try {
      const text = await file.text();
      const r = await api('api/ai/config', { raw_config: text });
      await load();
      ui.aiTestResult = { ok: true, text: `成功从文件「${file.name}」导入配置并全员生效（密钥 ${r.ai.masked_key}，模型 ${r.ai.model}）` };
      toast('AI 配置文件已成功导入并向全员开放');
    } catch (err) {
      ui.aiTestResult = { ok: false, text: `配置文件导入失败：${err.message}` };
    } finally {
      ui.aiBusy = ''; render({ keep: true });
    }
    return;
  }
  if (t.id === 'lang') {
    local.lang = t.value; saveLocal(); ui.focus = 'lang';
    try { await load(); } catch (err) { toast(`${err.message}`); }
    render({ keep: true }); return;
  }
  if (t.dataset.draft && ui.newSite) { ui.newSite[t.dataset.draft] = t.value; return; }
  const id = t.dataset.req || t.dataset.reqc;
  if (!id) return;
  const cur = D.verdicts[id] = D.verdicts[id] || {};
  if (t.dataset.req) cur.verdict = t.value; else cur.comment = t.value.trim();
  try { await api('api/feedback', { kind: 'requirement', id, verdict: cur.verdict || '', comment: cur.comment || '' }); toast(tx('Choice saved')); }
  catch (err) { toast(tx('Not saved: {reason}', { reason: err.message })); }
});

['dragenter', 'dragover', 'dragleave', 'drop'].forEach(type => document.addEventListener(type, e => {
  const drop = e.target.closest && e.target.closest('#drop');
  if (!drop) return;
  e.preventDefault();
  drop.classList.toggle('over', type === 'dragenter' || type === 'dragover');
  if (type === 'drop' && e.dataTransfer && e.dataTransfer.files.length) takeFiles(parseRoute().site, [...e.dataTransfer.files]);
}));

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    if (!composer.hidden) { closeComposer(); return; }
    if (document.body.classList.contains('nav-open')) { closeNav(); navBtn.focus(); return; }
    if (ui.rejecting) { const k = ui.rejecting; ui.rejecting = null; ui.focus = `rej-${k}`; render({ keep: true }); }
    return;
  }
  const tab = e.target.closest && e.target.closest('.tabs .tab');
  if (tab && ['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) {
    const all = [...tab.parentElement.querySelectorAll('.tab')], i = all.indexOf(tab);
    const next = e.key === 'Home' ? 0 : e.key === 'End' ? all.length - 1 : (i + (e.key === 'ArrowRight' ? 1 : -1) + all.length) % all.length;
    e.preventDefault(); all[next].focus();
  }
});

/* Someone else may have uploaded or decided something: refresh when the tab is looked at again, unless a form is in use. */
document.addEventListener('visibilitychange', async () => {
  if (document.hidden || !D || Date.now() - ui.loadedAt < 60000 || !composer.hidden) return;
  if ([...document.querySelectorAll('main textarea, main input[type=text], main input[type=number]')].some(f => f.value && f.id !== 'fc-who' && !f.dataset.reqc)) return;
  try { await load(); render({ keep: true }); } catch (e) { /* keep what is on screen */ }
});

window.addEventListener('hashchange', () => render());
start();
})();
