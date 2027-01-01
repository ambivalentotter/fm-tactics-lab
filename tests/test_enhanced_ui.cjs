const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ui = path.join(__dirname, '../src/tactics_ui');

function loadContext() {
 const listeners = {};
 const storage = new Map();
 const headerBar = {
  children: [],
  firstChild: null,
  insertBefore(el) { this.children.unshift(el); this.firstChild = this.children[0]; },
 };
 const elementsById = new Map();
 const ctx = {
  window: {
   addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
  },
  localStorage: {
   getItem: k => (storage.has(k) ? storage.get(k) : null),
   setItem: (k, v) => storage.set(k, String(v)),
  },
  document: {
   addEventListener() {},
   querySelector: sel => (sel === '.header-actions' ? headerBar : null),
   getElementById: id => elementsById.get(id) || null,
   createElement: tag => {
    const el = {
     tagName: tag.toUpperCase(),
     className: '',
     dataset: {},
     set id(v) { this._id = v; elementsById.set(v, this); },
     get id() { return this._id; },
     setAttribute() {},
     querySelectorAll: () => [],
    };
    return el;
   },
  },
  $: () => null,
  $$: () => [],
  esc: s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])),
  clone: o => structuredClone(o),
  toast: () => {},
  api: async () => ({}),
  desktopPositionNames: { ST: '中锋', AMC: '前腰', GK: '门将' },
  view: 'results',
  FM27I18n: { language: 'zh-CN', translate: text => text, instruction: (kind, group, option) => option ?? group },
  labConditionsSummary: () => '',
  selectedJob: null,
  renderCalls: 0,
  render() { ctx.renderCalls += 1; },
  resultsView: () => '<div class="base-results">BASE</div>',
  bind: () => {},
  variantLabel: () => '',
  scenarioLabel: () => '',
  matchTactics: () => [],
  experimentOverview: () => '',
 };
 vm.createContext(ctx);
 for (const f of ['tactical-analysis.js', 'season-panel.js']) {
  vm.runInContext(fs.readFileSync(path.join(ui, f), 'utf8'), ctx, { filename: f });
 }
 return { ctx, headerBar, listeners };
}

(async () => {
 const { ctx, headerBar, listeners } = loadContext();

 // 1. Season button injection on DOMContentLoaded / bind
 (listeners.DOMContentLoaded || []).forEach(fn => fn());
 assert.equal(headerBar.children.length, 1);
 assert.equal(headerBar.children[0].id, 'open-season-suite');

 console.log('Enhanced UI tests passed: season button');
})().catch(err => { console.error(err); process.exitCode = 1; });
