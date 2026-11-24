/* The sandboxed document an Open Intelligent UI widget runs in.

   Adapted from Open Intelligent UI (github.com/CopilotKit/OpenIntelligentUI, MIT):
   apps/app/src/components/generative-ui/open-generative-ui/frame-content.ts (CSP meta, import map,
   design-system styles, continuous autosize) and process-partial-html.ts (safe streaming preview).
   Changes for ECL Narrator: the ECL house style, a small runtime (window.ECL) with formatters, the
   difference colours, a pointer-following hover label and the follow-up bridge, and the answer's rows
   injected as window.ECL_DATA so the widget itself holds no figures. The bridge is plain postMessage:
   the frame runs with sandbox="allow-scripts" only (an opaque origin), and the host accepts messages
   only from this frame's window. */

export type OIUWidget = {
	initialHeight: number;
	placeholderMessages: string[];
	css: string;
	html: string;
	jsFunctions: string;
	jsExpressions: string[];
};

export type OIUData = {
	rows: Record<string, unknown>[];
	columns: string[];
	lang: 'en' | 'ar';
	/** the app's theme (profile menu), so the widget matches it */
	theme?: 'dark' | 'light';
	/** the organisation's colour palette (Admin → Brand) */
	palette?: string;
	question: string;
	/** the reader's display currency (Personalization); amounts in the rows are USD */
	money?: { currency: string; rate: number; symbol: string };
};

/** Library versions are pinned; the frame may load scripts from this host only. */
export const OIU_IMPORTMAP = {
	imports: {
		'chart.js': 'https://cdn.jsdelivr.net/npm/chart.js@4.4.1/+esm',
		'chart.js/auto': 'https://cdn.jsdelivr.net/npm/chart.js@4.4.1/auto/+esm',
		d3: 'https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm',
	},
};

export const MSG = {
	height: 'oiu:height',
	prompt: 'oiu:prompt',
	ready: 'oiu:ready',
	error: 'oiu:error',
	preview: 'oiu:preview',
	/** the host page is ready for its document (SandboxFrame) */
	host: 'oiu:host',
	/** the host page's document (SandboxFrame) */
	doc: 'oiu:doc',
} as const;

/** The widget's own policy. Sent as a header by the frame's host page (app/oiu-frame/route.ts), which gives the
    frame a policy of its own instead of inheriting the app's strict one, and repeated as a meta tag in the document. */
export const FRAME_POLICY =
	"default-src 'none'; script-src 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src https://cdn.jsdelivr.net;";

const CSP = `<meta http-equiv="Content-Security-Policy" content="${FRAME_POLICY}">`;

const IMPORTMAP_TAG = `<script type="importmap">${JSON.stringify(OIU_IMPORTMAP)}</script>`;

/** The house design system, already loaded before the widget's own css. */
export const BASE_CSS = `
:root {
	--ink: #f7f8f8; --muted: #8a8f98; --violet: #5e6ad2; --violet-text: #8b95f5; --lime: #4cb782; --card: #16171a; --surface: #111214; --line: rgba(255, 255, 255, 0.08);
	--red: #eb5757; --green: #4cb782; --radius: 16px;
	--font: 'Inter Tight', 'Inter', system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif;
	--font-ar: 'IBM Plex Sans Arabic', 'Noto Sans Arabic', 'Geeza Pro', Tahoma, Arial, sans-serif;
	color-scheme: dark;
}
html[data-palette='classic'] { --violet: #5a00db; --violet-text: #a98bff; --lime: #b6f23a; }
html[data-palette='classic'][data-theme='light'] { --violet-text: #5a00db; }
html[data-theme='light'] {
	--ink: #1f2023; --muted: #6b6f76; --violet-text: #4f5ac0; --card: #ffffff; --surface: #f7f7f8; --line: rgba(0, 0, 0, 0.09);
	--red: #c53b3b; --green: #2a8a5c;
	color-scheme: light;
}
*, *::before, *::after { box-sizing: border-box; }
html, body { margin: 0; background: transparent; }
body { padding: 2px 1px; color: var(--ink); font: 14px/1.45 var(--font); -webkit-font-smoothing: antialiased; overflow: hidden; }
html[dir='rtl'] body { font-family: var(--font-ar); }
h1, h2, h3, h4 { margin: 0 0 8px; font-weight: 600; letter-spacing: -0.01em; line-height: 1.2; }
h3 { font-size: 16px; } h4 { font-size: 14px; }
p { margin: 0 0 8px; }
.muted { color: var(--muted); }
.card { background: var(--surface); border-radius: var(--radius); padding: 14px 16px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 9.5rem), 1fr)); gap: 10px; margin-bottom: 10px; }
.kpi { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 10px 14px; }
.kpi-label { display: block; font-size: 11px; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; color: var(--muted); }
html[dir='rtl'] .kpi-label { letter-spacing: 0; text-transform: none; }
.kpi-value { display: block; font-size: 24px; font-weight: 600; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
.tone-red { color: var(--red); } .tone-green { color: var(--green); } .tone-black { color: var(--ink); }
.chart-box { position: relative; width: 100%; height: 260px; }
table.ecl { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
table.ecl th { text-align: start; font-weight: 600; color: var(--muted); font-size: 12px; padding: 6px 8px; border-bottom: 1px solid var(--line); }
table.ecl td { padding: 6px 8px; border-bottom: 1px solid var(--line); }
table.ecl td.num, table.ecl th.num { text-align: end; }
table.ecl th button { all: unset; cursor: pointer; }
.table-wrap { overflow-x: auto; }
button, .pill { font: inherit; font-size: 12px; font-weight: 600; border-radius: 999px; padding: 6px 12px; border: 1px solid var(--line); background: var(--card); color: var(--ink); cursor: pointer; }
button[aria-pressed='true'], .pill.on { background: var(--violet); border-color: var(--violet); color: #fff; }
button:focus-visible { outline: 2px solid var(--violet); outline-offset: 2px; }
#status { font-size: 12px; color: var(--muted); margin: 6px 0 0; min-height: 0; }
#status:empty { display: none; }
.ecl-tip { position: fixed; z-index: 10; display: none; flex-direction: column; gap: 3px; pointer-events: none; min-width: 140px; max-width: 260px;
	padding: 8px 11px; border-radius: 12px; background: var(--card); color: var(--ink); border: 1px solid var(--line); font-size: 12px; line-height: 1.35; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.4); }
.ecl-tip::after { content: ''; position: absolute; inset-inline-start: var(--ax, 50%); bottom: -5px; width: 10px; height: 10px; background: #1c1d21; transform: translateX(-50%) rotate(45deg); }
.ecl-tip.below::after { bottom: auto; top: -5px; }
.ecl-tip b { color: var(--lime); font-weight: 600; }
.ecl-tip-row { display: flex; align-items: center; gap: 8px; }
.ecl-tip-row i { width: 8px; height: 8px; border-radius: 50%; flex: none; }
.ecl-tip-row span { color: #d4d4dc; flex: 1; }
.ecl-tip-row em { font-style: normal; font-weight: 600; font-variant-numeric: tabular-nums; }
/* ECL.ui: ready-made visuals (labels in their own column, values beside the bar, never on top of each other) */
.chart-box:has(.ui-bars), .chart-box:has(.ui-donut), .chart-box:has(.ui-line), .chart-box:has(.table-wrap) { height: auto; }
.ui-bars { display: grid; gap: 6px; }
.ui-bar { display: grid; grid-template-columns: minmax(84px, 34%) minmax(0, 1fr) var(--ui-vw, minmax(64px, auto)); align-items: center; gap: 10px; min-height: 26px; border-radius: 8px; padding: 1px 4px; }
.ui-bar:hover { background: color-mix(in srgb, var(--violet) 14%, transparent); }
.ui-click { cursor: pointer; }
.ui-bar-label { font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ui-bar-track { position: relative; height: 14px; border-radius: 7px; background: #1c1d21; overflow: hidden; }
.ui-bar-fill { position: absolute; top: 0; bottom: 0; inset-inline-start: 0; border-radius: 7px; background: var(--violet); }
.ui-div .ui-bar-track::after { content: ''; position: absolute; top: -2px; bottom: -2px; inset-inline-start: 50%; width: 1px; background: #4a4b52; }
.ui-div .ui-pos { inset-inline-start: 50%; border-radius: 0 7px 7px 0; }
.ui-div .ui-neg { inset-inline-start: auto; inset-inline-end: 50%; border-radius: 7px 0 0 7px; }
html[dir='rtl'] .ui-div .ui-pos { border-radius: 7px 0 0 7px; }
html[dir='rtl'] .ui-div .ui-neg { border-radius: 0 7px 7px 0; }
.ui-bar-value { font-size: 13px; font-weight: 600; font-variant-numeric: tabular-nums; text-align: end; white-space: nowrap; }
.ui-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px 12px; margin-bottom: 10px; }
.ui-legend { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 12px; color: var(--muted); }
.ui-legend i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-inline-end: 5px; }
.ui-donut { display: grid; grid-template-columns: minmax(130px, 180px) minmax(0, 1fr); gap: 16px; align-items: center; }
@media (max-width: 420px) { .ui-donut { grid-template-columns: 1fr; justify-items: center; } .ui-bar { grid-template-columns: minmax(70px, 38%) minmax(0, 1fr) var(--ui-vw, auto); } }
.ui-donut ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; width: 100%; }
.ui-donut li { display: grid; grid-template-columns: auto 1fr auto auto; gap: 8px; align-items: center; font-size: 13px; }
.ui-donut li i { width: 9px; height: 9px; border-radius: 50%; }
.ui-donut li em { font-style: normal; color: var(--muted); font-variant-numeric: tabular-nums; }
.ui-donut li b { font-weight: 600; font-variant-numeric: tabular-nums; }
.ui-line svg { display: block; width: 100%; overflow: visible; }
.ui-line text { font-size: 11px; fill: var(--muted); }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }
`;

/** window.ECL: formatters, difference colours, Chart.js theme, hover label, follow-up bridge, autosize. */
const RUNTIME = `
(function () {
	'use strict';
	var D = window.ECL_DATA || { rows: [], columns: [], lang: 'en', question: '' };
	var AR = D.lang === 'ar';
	var LOC = AR ? 'ar-u-nu-arab' : 'en-US'; // Arabic-Indic digits, as in the rest of the app
	// colours follow the app's theme (html[data-theme]), read from the CSS variables
	function cssVar(n, f) { var v = getComputedStyle(document.documentElement).getPropertyValue(n).trim(); return v || f; }
	var VIOLET = cssVar('--violet', '#5e6ad2'), LIME = cssVar('--lime', '#4cb782');
	var INK = cssVar('--ink', '#F7F8F8'), RED = cssVar('--red', '#EB5757'), GREEN = cssVar('--green', '#4CB782');
	var RISK = /ecl|allowance|loss|provision|stage[ _]?[23]|(^|[^a-z])(pd|lgd|dpd)([^a-z]|$)|days[ _]past[ _]due|coverage|impair|default|npl/i;
	var RATIO = /share|ratio|rate|pct|percent|coverage|(^|_)(pd|lgd)(_|$|[0-9])/i;
	var MONEY = /ecl|exposure|ead|balance|outstanding|amount|limit|movement|allowance|provision|loss|value|change|delta|diff/i;
	var COUNT = /count|accounts|number|customers|loans|rank/i;
	function num(v) {
		if (typeof v === 'number') return isFinite(v) ? v : null;
		if (typeof v === 'string' && v.trim() !== '' && !isNaN(Number(v))) return Number(v);
		return null;
	}
	function nf(x, d) { return new Intl.NumberFormat(LOC, { minimumFractionDigits: d, maximumFractionDigits: d }).format(x); }
	var CUR = D.money && D.money.rate > 0 ? D.money : { currency: 'USD', rate: 1, symbol: '$' };
	var AR_CUR = { USD: '$', EUR: 'يورو', AED: 'درهم', SAR: 'ريال', QAR: 'ريال قطري', KWD: 'دينار كويتي', BHD: 'دينار بحريني', OMR: 'ريال عماني', EGP: 'جنيه', MAD: 'درهم مغربي', JOD: 'دينار أردني' };
	function money(v) {
		var x = num(v); if (x == null) return '—';
		x = x * CUR.rate; // the rows are USD; shown in the reader's currency
		var a = Math.abs(x), u = '', s = 1;
		if (a >= 1e9) { u = AR ? 'مليار' : 'B'; s = 1e9; } else if (a >= 1e6) { u = AR ? 'مليون' : 'M'; s = 1e6; } else if (a >= 1e3) { u = AR ? 'ألف' : 'K'; s = 1e3; }
		var body = nf(a / s, u ? 2 : 0), sign = x < 0 ? '−' : '';
		return AR ? sign + body + (u ? ' ' + u : '') + ' ' + (AR_CUR[CUR.currency] || CUR.currency) : sign + CUR.symbol + body + u;
	}
	function pct(v, isRatio) {
		var x = num(v); if (x == null) return '—';
		var ratio = typeof isRatio === 'boolean' ? isRatio : Math.abs(x) <= 1;
		var y = ratio ? x * 100 : x;
		return nf(y, Math.abs(y) < 10 ? 2 : 1) + (AR ? '٪' : '%');
	}
	function plain(v) { var x = num(v); return x == null ? '—' : new Intl.NumberFormat(LOC, { maximumFractionDigits: 2 }).format(x); }
	function date(s) {
		if (typeof s !== 'string' || !/^\\d{4}-\\d{2}-\\d{2}/.test(s)) return s == null ? '—' : String(s);
		var d = new Date(s.slice(0, 10) + 'T00:00:00Z');
		return d.toLocaleDateString(LOC, { day: 'numeric', month: AR ? 'long' : 'short', year: 'numeric', timeZone: 'UTC' });
	}
	function label(col) {
		var t = String(col == null ? '' : col).replace(/_/g, ' ').replace(/\\b(ecl|ead|pd|lgd|dpd|ifrs)\\b/gi, function (w) { return w.toUpperCase(); });
		return t.charAt(0).toUpperCase() + t.slice(1);
	}
	function kindOf(col) {
		var c = String(col || '');
		if (RATIO.test(c) && !/amount|value/i.test(c)) return 'pct';
		if (MONEY.test(c) && !COUNT.test(c)) return 'money';
		return 'num';
	}
	function fmt(v, col) {
		if (typeof v === 'string' && /^\\d{4}-\\d{2}-\\d{2}/.test(v)) return date(v);
		if (num(v) == null) return v == null || v === '' ? '—' : String(v);
		var k = kindOf(col);
		return k === 'money' ? money(v) : k === 'pct' ? pct(v) : plain(v);
	}
	function isRisk(measure) { return RISK.test(String(measure || '')); }
	function tone(v, measure) {
		var x = num(v); if (x == null || x === 0) return INK;
		var bad = isRisk(measure) ? x > 0 : x < 0;
		return bad ? RED : GREEN;
	}
	function delta(v, measure, kind) {
		var x = num(v); if (x == null) return { text: '—', color: INK, cls: 'tone-black' };
		var k = kind || kindOf(measure);
		var abs = k === 'money' ? money(Math.abs(x)) : k === 'pct' ? pct(Math.abs(x)) : plain(Math.abs(x));
		var color = tone(x, measure);
		return { text: (x > 0 ? '+' : x < 0 ? '−' : '') + abs, color: color, cls: color === RED ? 'tone-red' : color === GREEN ? 'tone-green' : 'tone-black' };
	}
	function status(text) { var el = document.getElementById('status'); if (el) el.textContent = text; }
	function post(msg) { try { parent.postMessage(msg, '*'); } catch (e) { /* the host is gone */ } }
	function fail(err) {
		status(AR ? 'تعذّر تحميل العرض المرئي.' : 'The visual could not load.');
		post({ type: '${MSG.error}', message: String((err && err.message) || err || 'error').slice(0, 200) });
	}
	var lastAsk = 0;
	function ask(text) {
		var t = String(text == null ? '' : text).replace(/[\\u0000-\\u001f\\u007f]/g, ' ').trim().slice(0, 300);
		var now = Date.now();
		if (!t || now - lastAsk < 1000) return Promise.resolve(false);
		lastAsk = now;
		post({ type: '${MSG.prompt}', text: t });
		return Promise.resolve(true);
	}
	function chart(Chart) {
		if (!Chart || Chart.__ecl) return Chart;
		Chart.__ecl = true;
		var d = Chart.defaults;
		d.font.family = getComputedStyle(document.body).fontFamily;
		d.font.size = 12;
		d.color = cssVar('--muted', '#8A8F98');
		d.borderColor = cssVar('--line', 'rgba(255, 255, 255, 0.08)');
		d.maintainAspectRatio = false;
		d.responsive = true;
		d.interaction.mode = 'nearest';
		d.interaction.intersect = false;
		d.plugins.legend.labels.usePointStyle = true;
		d.plugins.legend.labels.boxWidth = 8;
		var tt = d.plugins.tooltip;
		tt.backgroundColor = cssVar('--card', '#1C1D21'); tt.borderColor = cssVar('--line', 'rgba(255, 255, 255, 0.08)'); tt.borderWidth = 1; tt.titleColor = cssVar('--muted', '#8A8F98'); tt.bodyColor = INK;
		tt.padding = 10; tt.cornerRadius = 10; tt.boxPadding = 4; tt.caretSize = 6;
		if (Chart.Tooltip && Chart.Tooltip.positioners) {
			// the hover label follows the pointer, not the bar's centre
			Chart.Tooltip.positioners.pointer = function (items, pos) { return pos ? { x: pos.x, y: pos.y } : false; };
			tt.position = 'pointer';
		}
		if (AR) { tt.rtl = true; d.plugins.legend.rtl = true; }
		if (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) d.animation = false;
		return Chart;
	}
	var tipEl = null;
	function tipNode() {
		if (!tipEl) { tipEl = document.createElement('div'); tipEl.className = 'ecl-tip'; tipEl.setAttribute('role', 'tooltip'); document.body.appendChild(tipEl); }
		return tipEl;
	}
	function tipMove(evt) {
		if (!tipEl || tipEl.style.display !== 'flex' || !evt) return;
		var w = tipEl.offsetWidth, h = tipEl.offsetHeight, vw = document.documentElement.clientWidth;
		var x = evt.clientX, y = evt.clientY;
		var left = Math.min(Math.max(x - w / 2, 4), Math.max(4, vw - w - 4));
		var top = y - h - 12, below = top < 4;
		if (below) top = y + 16;
		tipEl.classList.toggle('below', below);
		tipEl.style.left = left + 'px';
		tipEl.style.top = top + 'px';
		tipEl.style.setProperty('--ax', (AR ? left + w - x : x - left) + 'px');
	}
	function tipShow(evt, title, rows) {
		var t = tipNode(); t.textContent = '';
		var b = document.createElement('b'); b.textContent = title == null ? '' : String(title); t.appendChild(b);
		(rows || []).forEach(function (r) {
			var line = document.createElement('span'); line.className = 'ecl-tip-row';
			if (r[2]) { var i = document.createElement('i'); i.style.background = String(r[2]); line.appendChild(i); }
			var l = document.createElement('span'); l.textContent = String(r[0]);
			var v = document.createElement('em'); v.textContent = String(r[1]);
			line.appendChild(l); line.appendChild(v); t.appendChild(line);
		});
		t.style.display = 'flex';
		tipMove(evt);
	}
	function tipHide() { if (tipEl) tipEl.style.display = 'none'; }
	function height() {
		var b = document.body; if (!b) return;
		post({ type: '${MSG.height}', height: Math.ceil(b.getBoundingClientRect().height) });
	}

	function mk(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
	function hostOf(t) { return typeof t === 'string' ? document.querySelector(t) : t; }
	function catName(v, col) {
		var s = v == null ? '' : String(v).trim();
		if (/^[123]$/.test(s) && (!col || /stage/i.test(String(col)))) return AR ? 'المرحلة ' + nf(Number(s), 0) : 'Stage ' + s;
		if (/^\\d{4}-\\d{2}-\\d{2}/.test(s)) return date(s);
		// a code such as crude_oil reads Crude oil, Kestrel_Refining_Partners reads Kestrel Refining Partners
		if (/^[A-Za-z0-9&.]+(_[A-Za-z0-9&.]*)+$/.test(s)) { s = s.replace(/_+/g, ' ').trim(); return s.charAt(0).toUpperCase() + s.slice(1); }
		return s;
	}
	function rowsOf(o) { return (o && o.rows) || D.rows || []; }
	function sorted(rows, val, how) {
		var r = rows.slice();
		if (how !== 'none') r.sort(function (a, b) { return how === 'asc' ? (num(a[val]) || 0) - (num(b[val]) || 0) : (num(b[val]) || 0) - (num(a[val]) || 0); });
		return r;
	}
	function rankRow(i, n) { return [AR ? 'الترتيب' : 'Rank', '#' + nf(i + 1, 0) + (AR ? ' من ' : ' of ') + nf(n, 0)]; }
	/** Horizontal bars: o = { label, value, group, sort: 'desc'|'asc'|'none', limit, ask: 'Why is {label} high?', color };
	    group: a second category column, one block of bars per value of it */
	function uiBars(target, o) {
		var h = hostOf(target); if (!h) return;
		if (o.group) {
			// one block of bars per group (e.g. per product), groups ordered by their total, largest first
			var all = rowsOf(o), keys = [], tot = {};
			all.forEach(function (r) { var k = String(r[o.group]); if (keys.indexOf(k) < 0) { keys.push(k); tot[k] = 0; } tot[k] += num(r[o.value]) || 0; });
			keys.sort(function (a, b) { return tot[b] - tot[a]; });
			keys.forEach(function (k) {
				var sec = mk('div', 'ui-group'), head = mk('div', 'ui-group-title');
				head.appendChild(mk('span', null, catName(k, o.group)));
				head.appendChild(mk('span', 'muted', fmt(tot[k], o.format || o.value)));
				head.style.cssText = 'display:flex;justify-content:space-between;gap:8px;font-weight:600;font-size:13px;margin:12px 0 6px';
				sec.appendChild(head); h.appendChild(sec);
				uiBars(sec, Object.assign({}, o, { group: null, rows: all.filter(function (r) { return String(r[o.group]) === k; }) }));
			});
			return;
		}
		var lab = o.label, val = o.value, rows = sorted(rowsOf(o), val, o.sort).slice(0, o.limit || 15);
		var max = Math.max.apply(null, rows.map(function (r) { return Math.abs(num(r[val]) || 0); }).concat([0])) || 1;
		var total = rows.reduce(function (s, r) { return s + (num(r[val]) || 0); }, 0);
		var wrap = mk('div', 'ui-bars'); wrap.setAttribute('role', 'list');
		rows.forEach(function (r, i) {
			var v = num(r[val]) || 0, name = catName(r[lab], lab);
			var line = mk('div', 'ui-bar' + (o.ask ? ' ui-click' : '')); line.setAttribute('role', 'listitem');
			var l = mk('span', 'ui-bar-label', name); l.title = name;
			var track = mk('span', 'ui-bar-track'), fill = mk('span', 'ui-bar-fill');
			fill.style.width = Math.max(1, Math.abs(v) / max * 100) + '%'; if (o.color) fill.style.background = o.color;
			track.appendChild(fill);
			line.appendChild(l); line.appendChild(track); line.appendChild(mk('span', 'ui-bar-value', fmt(v, o.format || val)));
			line.addEventListener('mousemove', function (e) { tipShow(e, name, [[label(val), fmt(v, o.format || val), VIOLET], [AR ? 'الحصة' : 'Share', pct(total ? v / total : 0, true)], rankRow(i, rows.length)]); });
			line.addEventListener('mouseleave', tipHide);
			if (o.ask) line.addEventListener('click', function () { ask(String(o.ask).replace('{label}', name)); });
			wrap.appendChild(line);
		});
		var vw = 0; Array.prototype.forEach.call(wrap.querySelectorAll('.ui-bar-value'), function (e) { vw = Math.max(vw, e.textContent.length); }); wrap.style.setProperty('--ui-vw', (vw + 1) + 'ch');
		h.appendChild(wrap); height();
	}
	/** Differences around zero: o = { label, value, measure, sort, limit, ask }. Up/down coloured by meaning. */
	function uiDiverging(target, o) {
		var h = hostOf(target); if (!h) return;
		var lab = o.label, val = o.value, rows = sorted(rowsOf(o), val, o.sort).slice(0, o.limit || 15);
		var max = Math.max.apply(null, rows.map(function (r) { return Math.abs(num(r[val]) || 0); }).concat([0])) || 1;
		var wrap = mk('div', 'ui-bars ui-div'); wrap.setAttribute('role', 'list');
		rows.forEach(function (r, i) {
			var v = num(r[val]) || 0, name = catName(r[lab], lab), dl = delta(v, o.measure || val);
			var line = mk('div', 'ui-bar' + (o.ask ? ' ui-click' : '')); line.setAttribute('role', 'listitem');
			var l = mk('span', 'ui-bar-label', name); l.title = name;
			var track = mk('span', 'ui-bar-track'), fill = mk('span', 'ui-bar-fill ' + (v >= 0 ? 'ui-pos' : 'ui-neg'));
			fill.style.width = (v === 0 ? 0 : Math.max(0.6, Math.abs(v) / max * 50)) + '%'; fill.style.background = dl.color;
			track.appendChild(fill);
			var t = mk('span', 'ui-bar-value', dl.text); t.style.color = dl.color;
			line.appendChild(l); line.appendChild(track); line.appendChild(t);
			line.addEventListener('mousemove', function (e) { tipShow(e, name, [[label(val), dl.text, dl.color], rankRow(i, rows.length)]); });
			line.addEventListener('mouseleave', tipHide);
			if (o.ask) line.addEventListener('click', function () { ask(String(o.ask).replace('{label}', name)); });
			wrap.appendChild(line);
		});
		var vw = 0; Array.prototype.forEach.call(wrap.querySelectorAll('.ui-bar-value'), function (e) { vw = Math.max(vw, e.textContent.length); }); wrap.style.setProperty('--ui-vw', (vw + 1) + 'ch');
		h.appendChild(wrap); height();
	}
	/** Part-to-whole: o = { label, value, caption } — a doughnut with its total and a legend of value and share. */
	function uiDonut(target, o) {
		var h = hostOf(target); if (!h) return;
		var lab = o.label, val = o.value, rows = sorted(rowsOf(o), val, o.sort).slice(0, 8);
		var total = rows.reduce(function (s, r) { return s + Math.max(num(r[val]) || 0, 0); }, 0) || 1;
		var NS = 'http://www.w3.org/2000/svg', R = 70, C = 2 * Math.PI * R, off = 0, pal = window.ECL.palette;
		var box = mk('div', 'ui-donut'), svg = document.createElementNS(NS, 'svg');
		svg.setAttribute('viewBox', '0 0 200 200'); svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', o.caption || label(val));
		var list = mk('ul');
		rows.forEach(function (r, i) {
			var v = Math.max(num(r[val]) || 0, 0), len = v / total * C, name = catName(r[lab], lab), color = pal[i % pal.length];
			var c = document.createElementNS(NS, 'circle');
			c.setAttribute('cx', '100'); c.setAttribute('cy', '100'); c.setAttribute('r', String(R)); c.setAttribute('fill', 'none');
			c.setAttribute('stroke', color); c.setAttribute('stroke-width', '26');
			c.setAttribute('stroke-dasharray', Math.max(len - 1.5, 0) + ' ' + C); c.setAttribute('stroke-dashoffset', String(-off));
			c.setAttribute('transform', 'rotate(-90 100 100)'); off += len;
			c.addEventListener('mousemove', function (e) { tipShow(e, name, [[label(val), fmt(v, val), color], [AR ? 'الحصة' : 'Share', pct(v / total, true)]]); });
			c.addEventListener('mouseleave', tipHide);
			svg.appendChild(c);
			var li = mk('li'), dot = mk('i'); dot.style.background = color;
			li.appendChild(dot); li.appendChild(mk('span', null, name)); li.appendChild(mk('b', null, fmt(v, val))); li.appendChild(mk('em', null, pct(v / total, true)));
			list.appendChild(li);
		});
		var t1 = document.createElementNS(NS, 'text'); t1.setAttribute('x', '100'); t1.setAttribute('y', '100'); t1.setAttribute('text-anchor', 'middle');
		t1.setAttribute('style', 'font-size:19px;font-weight:600;fill:#F7F8F8'); t1.textContent = fmt(total, val);
		var t2 = document.createElementNS(NS, 'text'); t2.setAttribute('x', '100'); t2.setAttribute('y', '120'); t2.setAttribute('text-anchor', 'middle');
		t2.setAttribute('style', 'font-size:11px;fill:#8A8F98'); t2.textContent = o.caption || (AR ? 'المجموع' : 'Total');
		svg.appendChild(t1); svg.appendChild(t2);
		box.appendChild(svg); box.appendChild(list); h.appendChild(box); height();
	}
	/** Over time: o = { x, y: [columns], area: true|false, height } — lines (or areas) with a hover guide. */
	function uiLine(target, o) {
		var h = hostOf(target); if (!h) return;
		var rows = rowsOf(o).slice().sort(function (a, b) { return String(a[o.x]).localeCompare(String(b[o.x])); });
		var ys = [].concat(o.y), W = Math.max(h.clientWidth || 600, 280), H = o.height || 220, m = { l: 56, r: 12, t: 10, b: 26 };
		var all = []; rows.forEach(function (r) { ys.forEach(function (c) { var v = num(r[c]); if (v != null) all.push(v); }); });
		var lo = Math.min.apply(null, all.concat([0])), hi = Math.max.apply(null, all.concat([0])) || 1;
		var px = function (i) { return m.l + (rows.length < 2 ? 0 : i / (rows.length - 1)) * (W - m.l - m.r); };
		var py = function (v) { return m.t + (1 - (v - lo) / (hi - lo || 1)) * (H - m.t - m.b); };
		var NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg'), pal = window.ECL.palette;
		svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H); svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', ys.map(label).join(', '));
		for (var k = 0; k <= 3; k++) {
			var v = lo + (hi - lo) * k / 3, y = py(v), g = document.createElementNS(NS, 'line');
			g.setAttribute('x1', String(m.l)); g.setAttribute('x2', String(W - m.r)); g.setAttribute('y1', String(y)); g.setAttribute('y2', String(y)); g.setAttribute('stroke', cssVar('--line', 'rgba(255, 255, 255, 0.07)'));
			var tx = document.createElementNS(NS, 'text'); tx.setAttribute('x', String(m.l - 6)); tx.setAttribute('y', String(y + 4)); tx.setAttribute('text-anchor', 'end'); tx.textContent = fmt(v, ys[0]);
			svg.appendChild(g); svg.appendChild(tx);
		}
		var step = Math.max(1, Math.ceil(rows.length / 6));
		rows.forEach(function (r, i) { if (i % step && i !== rows.length - 1) return; var tx = document.createElementNS(NS, 'text'); tx.setAttribute('x', String(px(i))); tx.setAttribute('y', String(H - 6)); tx.setAttribute('text-anchor', i === 0 ? 'start' : i === rows.length - 1 ? 'end' : 'middle'); tx.textContent = catName(r[o.x], o.x); svg.appendChild(tx); });
		ys.forEach(function (c, si) {
			var pts = rows.map(function (r, i) { return px(i) + ',' + py(num(r[c]) || 0); }).join(' ');
			if (o.area) { var a = document.createElementNS(NS, 'polygon'); a.setAttribute('points', px(0) + ',' + py(lo) + ' ' + pts + ' ' + px(rows.length - 1) + ',' + py(lo)); a.setAttribute('fill', pal[si % pal.length]); a.setAttribute('opacity', '0.12'); svg.appendChild(a); }
			var pl = document.createElementNS(NS, 'polyline'); pl.setAttribute('points', pts); pl.setAttribute('fill', 'none'); pl.setAttribute('stroke', pal[si % pal.length]); pl.setAttribute('stroke-width', '2.5'); pl.setAttribute('stroke-linejoin', 'round');
			svg.appendChild(pl);
		});
		var guide = document.createElementNS(NS, 'line'); guide.setAttribute('y1', String(m.t)); guide.setAttribute('y2', String(H - m.b)); guide.setAttribute('stroke', '#4A4B52'); guide.setAttribute('stroke-dasharray', '3 3'); guide.style.display = 'none'; svg.appendChild(guide);
		svg.addEventListener('mousemove', function (e) {
			var b = svg.getBoundingClientRect(), x = (e.clientX - b.left) / b.width * W, i = Math.round((x - m.l) / ((W - m.l - m.r) / Math.max(rows.length - 1, 1)));
			i = Math.max(0, Math.min(rows.length - 1, i)); var r = rows[i];
			guide.setAttribute('x1', String(px(i))); guide.setAttribute('x2', String(px(i))); guide.style.display = '';
			tipShow(e, catName(r[o.x], o.x), ys.map(function (c, si) { return [label(c), fmt(r[c], c), pal[si % pal.length]]; }));
		});
		svg.addEventListener('mouseleave', function () { guide.style.display = 'none'; tipHide(); });
		var box = mk('div', 'ui-line'); box.appendChild(svg);
		if (ys.length > 1) { var lg = mk('div', 'ui-legend'); ys.forEach(function (c, si) { var s = mk('span', null, label(c)), d = mk('i'); d.style.background = pal[si % pal.length]; s.insertBefore(d, s.firstChild); lg.appendChild(s); }); box.appendChild(lg); }
		h.appendChild(box); height();
	}
	/** A sortable table: o = { columns } — values formatted by meaning, differences signed and coloured. */
	function uiTable(target, o) {
		var h = hostOf(target); if (!h) return;
		var cols = (o && o.columns) || D.columns || [], rows = rowsOf(o).slice(), dir = 1, key = null;
		var CH = /change|movement|delta|diff|variance|increase|decrease/i;
		var wrap = mk('div', 'table-wrap'), t = mk('table', 'ecl'), thead = mk('thead'), tb = mk('tbody'), hr = mk('tr');
		function draw() {
			tb.textContent = '';
			var rs = key ? rows.slice().sort(function (a, b) { var x = num(a[key]), y = num(b[key]); return (x != null && y != null ? x - y : String(a[key]).localeCompare(String(b[key]))) * dir; }) : rows;
			rs.slice(0, 200).forEach(function (r) {
				var tr = mk('tr');
				cols.forEach(function (c) {
					var v = r[c], n = num(v), td;
					if (n != null && CH.test(c)) { var dl = delta(n, c); td = mk('td', 'num', dl.text); td.style.color = dl.color; td.style.fontWeight = '600'; }
					else td = mk('td', n != null ? 'num' : null, n != null ? fmt(v, c) : catName(v, c));
					tr.appendChild(td);
				});
				tb.appendChild(tr);
			});
			height();
		}
		cols.forEach(function (c) {
			var th = mk('th', num((rows[0] || {})[c]) != null ? 'num' : null), b = mk('button', null, label(c));
			b.type = 'button'; b.addEventListener('click', function () { dir = key === c ? -dir : -1; key = c; draw(); });
			th.appendChild(b); hr.appendChild(th);
		});
		thead.appendChild(hr); t.appendChild(thead); t.appendChild(tb); wrap.appendChild(t); h.appendChild(wrap); draw();
	}
	/** Headline figures: items = [{ label, column, agg: 'sum'|'avg'|'max'|'min'|'first', row (index), delta: column }]
	    Over several rows a figure needs agg (a label saying "Total" sums by itself); one row reads that row. */
	function aggOf(rows, col, how) {
		var xs = rows.map(function (r) { return num(r[col]); }).filter(function (x) { return x != null; });
		if (!xs.length) return null;
		if (how === 'avg') return xs.reduce(function (a, b) { return a + b; }, 0) / xs.length;
		if (how === 'max') return Math.max.apply(null, xs);
		if (how === 'min') return Math.min.apply(null, xs);
		return xs.reduce(function (a, b) { return a + b; }, 0);
	}
	function uiKpis(target, items) {
		var h = hostOf(target); if (!h) return;
		var box = mk('div', 'kpis'), all = D.rows || [];
		(items || []).forEach(function (it) {
			var how = it.agg || (it.row == null && all.length > 1 && /total|sum|overall|all |net/i.test(String(it.label || '')) ? 'sum' : 'first');
			var r = how === 'first' ? (all[it.row || 0] || {}) : {}, k = mk('div', 'kpi');
			if (how !== 'first') { r[it.column] = aggOf(all, it.column, how); if (it.delta) r[it.delta] = aggOf(all, it.delta, how); }
			k.appendChild(mk('span', 'kpi-label', it.label || label(it.column)));
			var v = r[it.column], val;
			if (/change|movement|delta|diff|variance/i.test(it.column) && num(v) != null) { var dl = delta(v, it.column); val = mk('span', 'kpi-value', dl.text); val.style.color = dl.color; }
			else val = mk('span', 'kpi-value', fmt(v, it.column));
			k.appendChild(val);
			if (it.delta && num(r[it.delta]) != null) { var d2 = delta(r[it.delta], it.delta), s = mk('span', 'muted', d2.text); s.style.color = d2.color; s.style.fontSize = '12px'; k.appendChild(s); }
			box.appendChild(k);
		});
		h.appendChild(box); height();
	}

	window.ECL = {
		data: D, rows: D.rows || [], columns: D.columns || [], lang: AR ? 'ar' : 'en', rtl: AR,
		palette: [VIOLET, LIME, '#8B5CF6', '#D0D5DD', '#C4B5FD', '#8A8F98', '#2F8A00', '#C4113A'],
		colors: { ink: INK, red: RED, green: GREEN, violet: VIOLET, lime: LIME, muted: cssVar('--muted', '#8A8F98'), line: cssVar('--line', 'rgba(255, 255, 255, 0.08)') },
		num: plain, money: money, pct: pct, date: date, label: label, fmt: fmt, kindOf: kindOf,
		isRisk: isRisk, tone: tone, delta: delta, chart: chart, ask: ask, fail: fail, status: status,
		tip: { show: tipShow, move: tipMove, hide: tipHide },
		ui: { bars: uiBars, diverging: uiDiverging, donut: uiDonut, line: uiLine, table: uiTable, kpis: uiKpis },
		currency: CUR,
		__ready: function () { height(); setTimeout(function () { height(); post({ type: '${MSG.ready}' }); }, 60); }
	};
	// "ResizeObserver loop completed with undelivered notifications" is a browser notice, not a failure: the frame
	// observes its own height and the chat resizes it, so a layout change (a new message) can raise it once
	window.addEventListener('error', function (e) {
		if (/ResizeObserver loop/i.test(String((e && e.message) || ''))) return;
		fail(e.error || e.message);
	});
	window.addEventListener('unhandledrejection', function (e) { fail(e.reason); });
	window.addEventListener('message', function (e) {
		if (e.source !== window.parent || !e.data || e.data.type !== '${MSG.preview}' || typeof e.data.body !== 'string') return;
		document.body.innerHTML = e.data.body;
	});
	document.addEventListener('DOMContentLoaded', function () {
		if (window.ResizeObserver) new ResizeObserver(height).observe(document.body);
		window.addEventListener('resize', height);
		height();
	});
})();
`;

/** A script or style body cannot close its own tag. */
const inScript = (s: string) => s.replace(/<\/(script)/gi, '<\\/$1');
const inStyle = (s: string) => s.replace(/<\/(style)/gi, '<\\/$1');
const json = (v: unknown) => JSON.stringify(v).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');

/** Code fences sometimes slip into a streamed part. */
export const unfence = (s: string) => s.replace(/^\s*```[a-zA-Z]*\s*$/gm, '');

/** The body of a widget's html (it may or may not wrap itself in <body>). */
function bodyOf(html: string): string {
	const m = /<body[^>]*>([\s\S]*?)(<\/body>|$)/i.exec(html);
	return m ? m[1] : html.replace(/<\/?(html|head)[^>]*>/gi, '');
}

function head(data: OIUData, css: string): string {
	return (
		`<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">${CSP}${IMPORTMAP_TAG}` +
		`<style>${BASE_CSS}</style>${css ? `<style>${inStyle(css)}</style>` : ''}` +
		`<script>window.ECL_DATA=${json(data)};</script><script>${RUNTIME}</script>`
	);
}

/** The finished widget: styles, markup, then its functions and each expression on its own. */
export function buildFinalDocument(widget: OIUWidget, data: OIUData): string {
	const dir = data.lang === 'ar' ? 'rtl' : 'ltr';
	const scripts =
		(widget.jsFunctions.trim() ? `<script>${inScript(widget.jsFunctions)}\n</script>` : '') +
		widget.jsExpressions
			.map((e) => `<script>try {\n${inScript(e)}\n} catch (err) { ECL.fail(err); }</script>`)
			.join('') +
		`<script>ECL.__ready();</script>`;
	return `<!doctype html><html lang="${data.lang}" dir="${dir}" data-theme="${data.theme === 'light' ? 'light' : 'dark'}" data-palette="${(data.palette ?? 'linear').replace(/[^a-z0-9-]/gi, '')}"><head>${head(data, unfence(widget.css))}</head><body>${bodyOf(widget.html)}${scripts}</body></html>`;
}

/** The streaming preview: the finished css, and the markup as it arrives (sent in by postMessage). */
export function buildPreviewDocument(css: string, data: OIUData): string {
	const dir = data.lang === 'ar' ? 'rtl' : 'ltr';
	return `<!doctype html><html lang="${data.lang}" dir="${dir}" data-theme="${data.theme === 'light' ? 'light' : 'dark'}" data-palette="${(data.palette ?? 'linear').replace(/[^a-z0-9-]/gi, '')}"><head>${head(data, unfence(css))}</head><body></body></html>`;
}

/** Partial html made safe to show while it streams: no half tag, no style/script/head blocks. */
export function processPartialHtml(html: string): string {
	let r = html.replace(/<[^>]*$/, '');
	r = r.replace(/<(style|script|head)\b[^>]*>[\s\S]*?<\/\1>/gi, '');
	r = r.replace(/<(style|script|head)\b[^>]*>[\s\S]*$/gi, '');
	r = r.replace(/&[a-zA-Z0-9#]*$/, '');
	return bodyOf(r);
}

/** Heights the frame may report. */
export const clampHeight = (h: unknown): number | null =>
	typeof h === 'number' && Number.isFinite(h) ? Math.max(60, Math.min(Math.ceil(h), 2400)) : null;
