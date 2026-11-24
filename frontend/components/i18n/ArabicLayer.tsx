'use client';

/* The Arabic layer: in Arabic mode every text the app shows reads in Arabic.

   It walks the page (and every change to it) and replaces each English text node and the
   placeholder, title and aria-label attributes with Arabic:
   - figures, dates and times become placeholders ({0}, {1} …), so one stored translation serves
     every value, and are written back in Arabic: ١٦٥٫٧ مليون $, ٩٫٣٪, ٣٠ يونيو ٢٠٢٦, ٢٣:٣٥;
   - the template is looked up in the stored dictionary (curated words first, then earlier
     translations); unknown ones are translated by the server (Claude, IFRS 9 glossary) and stored;
   - ids (SGB-00143), code and SQL blocks, inputs, tables and anything under [data-no-translate] stay as they
     are. Content (chat answers, tile bodies, tables, analysis text) is marked data-no-translate, so only
     interface words are sent to the server, which refuses anything longer than 120 characters or with a run of
     four or more digits (roadmap spec 0.1).
   The page stays hidden for a moment on first paint so English does not flash. */

import { useEffect } from 'react';
import type { Money } from '@/lib/money';
import { loadPersonal } from '@/lib/personal/usePersonal';

const AR_DIGITS = '٠١٢٣٤٥٦٧٨٩';
// the reader's display currency (Personalization); amounts in the data are USD
let MONEY: Money | null = null;
const AR_CCY: Record<string, string> = {
	EUR: 'يورو', AED: 'درهم', SAR: 'ريال', QAR: 'ريال قطري', KWD: 'دينار كويتي', BHD: 'دينار بحريني',
	OMR: 'ريال عماني', EGP: 'جنيه', MAD: 'درهم مغربي', JOD: 'دينار أردني',
};
const MONTHS: Record<string, string> = {
	jan: 'يناير', feb: 'فبراير', mar: 'مارس', apr: 'أبريل', may: 'مايو', jun: 'يونيو',
	jul: 'يوليو', aug: 'أغسطس', sep: 'سبتمبر', oct: 'أكتوبر', nov: 'نوفمبر', dec: 'ديسمبر',
};
const MON = '(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\\.?';
const SKIP = new Set(['SCRIPT', 'STYLE', 'CODE', 'PRE', 'TEXTAREA', 'NOSCRIPT', 'INPUT', 'KBD', 'SAMP']);
const ATTRS = ['placeholder', 'data-placeholder', 'title', 'aria-label'] as const;

const arDigits = (s: string) => s.replace(/[0-9]/g, (d) => AR_DIGITS[Number(d)]);
const arNumber = (s: string) => arDigits(s.replace(/,/g, '٬').replace(/\.(?=\d)/g, '٫'));

/** One token at a time: ISO dates, day-month-year, month-year, times, ids, then figures. */
const TOKEN = new RegExp(
	[
		'(\\d{4})-(\\d{2})-(\\d{2})(?:T[\\d:.]+Z?)?', // 1-3 ISO date
		`(\\d{1,2}) ${MON} (\\d{4})`, // 4-6 day month year
		`${MON} (\\d{2,4})(?![\\d,.])`, // 7-8 month year
		'(\\d{1,2}):(\\d{2})(?![\\d:])', // 9-10 time
		'([A-Z]{2,}-\\d+)', // 11 id
		'([−-])?(\\$)?(\\d[\\d,]*(?:\\.\\d+)?)([KMB%])?(?![\\w])', // 12-15 figure
	].join('|'),
	'g',
);

/** Split a text into a template ({0} …) and the values, each already written in Arabic. */
function templatize(text: string, inSvg: boolean): { key: string; values: string[] } {
	const values: string[] = [];
	const key = text.replace(TOKEN, (m, ...g: (string | undefined)[]) => {
		let out: string | null = null;
		if (g[0]) out = `${arDigits(String(Number(g[2])))} ${MONTHS[MONTH_IDX[Number(g[1]) - 1]]} ${arDigits(g[0])}`;
		else if (g[3]) out = `${arDigits(g[3])} ${MONTHS[g[4]!.slice(0, 3).toLowerCase()]} ${arDigits(g[5]!)}`;
		else if (g[6]) out = `${MONTHS[g[6].slice(0, 3).toLowerCase()]} ${arDigits(g[7]!)}`;
		else if (g[8]) out = `${arDigits(g[8])}:${arDigits(g[9]!)}`;
		else if (g[10]) out = g[10];
		else if (g[13]) {
			const [sign, dollar, n, unit] = [g[11], g[12], g[13], g[14]];
			// a lone single digit is part of a name ("Stage 3"), not a figure
			if (!sign && !dollar && !unit && /^\d$/.test(n)) return m;
			let [num, u] = [n, unit];
			const ccy = dollar && MONEY && MONEY.currency !== 'USD' ? MONEY : null;
			if (ccy) {
				// the same amount in the reader's currency, same precision, unit rescaled
				const v = Number(n.replace(/,/g, '')) * (u === 'B' ? 1e9 : u === 'M' ? 1e6 : u === 'K' ? 1e3 : 1) * ccy.rate;
				const dec = Math.max((n.split('.')[1] ?? '').length, u ? 1 : 0);
				[num, u] = v >= 1e9 ? [(v / 1e9).toFixed(dec), 'B'] : v >= 1e6 ? [(v / 1e6).toFixed(dec), 'M'] : v >= 1e3 && u ? [(v / 1e3).toFixed(dec), 'K'] : [v.toFixed(dec), undefined];
			}
			const word = u === 'K' ? 'ألف' : u === 'M' ? (inSvg ? 'م' : 'مليون') : u === 'B' ? 'مليار' : '';
			const cur = ccy ? ` ${AR_CCY[ccy.currency] ?? ccy.currency}` : dollar ? ' $' : '';
			out = `${sign ? '−' : ''}${arNumber(num)}${u === '%' ? '٪' : ''}${word ? ` ${word}` : ''}${cur}`;
		}
		if (out == null) return m;
		values.push(out);
		return `{${values.length - 1}}`;
	});
	return { key: key.replace(/\s+/g, ' ').trim(), values };
}
const MONTH_IDX = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

// digits in the translation become Arabic; the values are already written as they should read (ids stay Latin)
const fill = (ar: string, values: string[]) => arDigits(ar).replace(/\{([٠-٩\d]+)\}/g, (_, i) => values[Number(String(i).replace(/[٠-٩]/g, (d: string) => String(AR_DIGITS.indexOf(d))))] ?? '');
const hasLatin = (s: string) => /[A-Za-z]/.test(s);

export function ArabicLayer() {
	useEffect(() => {
		const html = document.documentElement;
		const dict = new Map<string, string>();
		const done = new WeakMap<Node, string>(); // what this layer last wrote into a text node
		const pending = new Map<string, Set<() => void>>(); // template -> re-apply callbacks
		const inflight = new Set<string>();
		let flushTimer: ReturnType<typeof setTimeout> | null = null;
		let disposed = false;
		let titleObserver: MutationObserver | null = null;

		const skipEl = (el: Element | null) =>
			!el || SKIP.has(el.tagName) || !!el.closest('[data-no-translate], [contenteditable="true"], pre, code, textarea, table');

		/** Arabic for a text, or null while its template is being translated (then retried). */
		const arabicOf = (text: string, inSvg: boolean, retry: () => void): string | null => {
			if (!text.trim()) return text;
			if (!hasLatin(text)) return arDigits(text.replace(TOKEN, (m) => templatize(m, inSvg).values[0] ?? m));
			const lead = text.match(/^\s*/)![0];
			const tail = text.match(/\s*$/)![0];
			const { key, values } = templatize(text, inSvg);
			if (!hasLatin(key)) return lead + fill(key, values) + tail;
			const ar = dict.get(key);
			if (ar != null) return lead + fill(ar, values) + tail;
			if (!pending.has(key)) pending.set(key, new Set());
			pending.get(key)!.add(retry);
			schedule();
			return null;
		};

		/** React often renders one phrase as several text nodes ("Stage " + "3"): translate the run as one. */
		const runOf = (node: Text): Text[] => {
			let first: Node = node;
			while (first.previousSibling?.nodeType === Node.TEXT_NODE) first = first.previousSibling;
			const run: Text[] = [];
			for (let n: Node | null = first; n && n.nodeType === Node.TEXT_NODE; n = n.nextSibling) run.push(n as Text);
			return run;
		};

		const doText = (node: Text) => {
			const parent = node.parentElement;
			if (skipEl(parent)) return;
			const run = runOf(node);
			const values = run.map((n) => n.nodeValue ?? '');
			if (run.every((n, i) => done.get(n) === values[i])) return;
			const v = values.join('');
			// small print (chart labels, deltas, ticks) uses the short unit: ١٦٫٢ م $ rather than ١٦٫٢ مليون $
			const small = !!parent?.closest('svg') || (parent ? parseFloat(getComputedStyle(parent).fontSize) < 12.5 : false);
			const out = arabicOf(v, small, () => doText(node));
			if (out == null) return;
			run.forEach((n, i) => {
				const next = i === 0 ? out : '';
				done.set(n, next);
				if (n.nodeValue !== next) n.nodeValue = next;
			});
		};

		const doAttrs = (el: Element) => {
			if (skipEl(el) && el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA') return;
			for (const a of ATTRS) {
				const v = el.getAttribute(a);
				if (!v || !hasLatin(v) || el.getAttribute(`data-ar-${a}`) === v) continue;
				const out = arabicOf(v, false, () => doAttrs(el));
				if (out != null && out !== v) {
					el.setAttribute(`data-ar-${a}`, out);
					el.setAttribute(a, out);
				}
			}
		};

		const walk = (root: Node) => {
			if (root.nodeType === Node.TEXT_NODE) return doText(root as Text);
			if (root.nodeType !== Node.ELEMENT_NODE) return;
			const el = root as Element;
			if (skipEl(el) && el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA') return;
			doAttrs(el);
			const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
			for (let n = tw.nextNode(); n; n = tw.nextNode()) {
				if (n.nodeType === Node.TEXT_NODE) doText(n as Text);
				else doAttrs(n as Element);
			}
		};

		const schedule = () => {
			if (flushTimer) return;
			flushTimer = setTimeout(flush, 60);
		};

		/** Ask the server for the templates nobody has translated yet, then re-apply them. */
		const flush = async () => {
			flushTimer = null;
			const keys = [...pending.keys()].filter((k) => !inflight.has(k)).slice(0, 120);
			if (!keys.length) return;
			keys.forEach((k) => inflight.add(k));
			const chunks: string[][] = [];
			for (let i = 0; i < keys.length; i += 40) chunks.push(keys.slice(i, i + 40));
			await Promise.all(
				chunks.map(async (chunk) => {
					try {
						const res = await fetch('/api/i18n/translate', {
							method: 'POST',
							headers: { 'Content-Type': 'application/json' },
							body: JSON.stringify({ texts: chunk }),
						});
						const data = res.ok ? ((await res.json()) as { entries: Record<string, string> }) : { entries: {} };
						for (const [k, v] of Object.entries(data.entries)) dict.set(k, v);
					} catch {
						/* try again on the next change */
					}
					for (const k of chunk) {
						inflight.delete(k);
						const cbs = pending.get(k);
						pending.delete(k);
						if (dict.has(k)) cbs?.forEach((cb) => cb());
					}
				}),
			);
			if (!disposed && pending.size) schedule();
		};

		const reveal = () => html.classList.remove('i18n-pending');
		const revealTimer = setTimeout(reveal, 2500);

		const observer = new MutationObserver((muts) => {
			for (const m of muts) {
				if (m.type === 'characterData') doText(m.target as Text);
				else if (m.type === 'attributes') doAttrs(m.target as Element);
				else m.addedNodes.forEach((n) => walk(n));
			}
		});

		(async () => {
			try {
				// the stored words and the reader's display currency, before the first pass
				const [res, p] = await Promise.all([fetch('/api/i18n/dict', { cache: 'no-store' }), loadPersonal().catch(() => null)]);
				MONEY = p?.money ?? null;
				if (res.ok) {
					const { entries } = (await res.json()) as { entries: Record<string, string> };
					for (const [k, v] of Object.entries(entries)) dict.set(k, v);
				}
			} catch {
				/* translate on demand */
			}
			if (disposed) return;
			walk(document.body);
			// the tab title changes on every navigation (Next swaps the <title> element): keep it Arabic too
			const arabicTitle = () => {
				const cur = document.title;
				if (!hasLatin(cur) || /[\u0600-\u06FF]/.test(cur)) return; // already Arabic
				const ar = arabicOf(cur, false, arabicTitle);
				if (ar && ar !== cur) document.title = ar;
			};
			titleObserver = new MutationObserver(arabicTitle);
			titleObserver.observe(document.head, { childList: true, characterData: true, subtree: true });
			arabicTitle();
			observer.observe(document.body, {
				subtree: true,
				childList: true,
				characterData: true,
				attributes: true,
				attributeFilter: [...ATTRS],
			});
			// show the page once the stored words are in, and the first new ones had a moment to arrive
			setTimeout(() => {
				clearTimeout(revealTimer);
				reveal();
			}, pending.size ? 1200 : 0);
		})();

		return () => {
			disposed = true;
			observer.disconnect();
			titleObserver?.disconnect();
			clearTimeout(revealTimer);
			if (flushTimer) clearTimeout(flushTimer);
		};
	}, []);

	return null;
}
